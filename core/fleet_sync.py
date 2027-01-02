#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Antigravity Hub Multi-Device LAN / Virtual-LAN Account Exclusion & Badge Sync Engine.

Design guarantees:
1. Strict LAN / Virtual-LAN only (zero public internet traffic, enforced both inbound and outbound):
   - Loopback (127.0.0.0/8, ::1)
   - RFC-1918 private LAN (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16)
   - RFC-6598 CGNAT / Virtual LAN (100.64.0.0/10, e.g. Tailscale / ZeroTier / WireGuard)
   - Link-Local (169.254.0.0/16, fe80::/10) and IPv6 ULA (fc00::/7)
2. Zero plaintext email transmission on the wire:
   - Only one-way SHA-256 email fingerprints leave the host.
   - Implicit account-pool trust: peers whose active fingerprint does not exist in this
     machine's local account pool are silently ignored, preventing cross-interference
     on shared office or dorm Wi-Fi without requiring manual pairing keys.
3. Zero-config LAN discovery + star-relay gossip:
   - Python stdlib UDP broadcast + direct unicast reply + HTTP /peer-lease & /peer-heartbeat
     gossip on port 18089 (works across asymmetric firewalls and Wi-Fi AP isolation).
   - Optional power-user static peer list (~/.antigravity_hub/fleet_peers.json, with
     backward-compatible fallback to local_fleet_peers.json) for VLAN / Tailscale setups.
4. Quiet single-machine UI:
   - Disabled by default (zero ports bound, zero LAN packets).
   - Even when enabled, corner badges remain hidden while only 1 machine is online, and
     automatically appear once >= 2 machines sharing the account pool are detected.
"""

import base64
import copy
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import secrets
import socket
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

from core.credential_contract import direct_urlopen, get_hub_base_dir
from core.quota_merge import (
    QUOTA_MERGE_PROTOCOL_VERSION,
    REFILL_TS_FIELDS,
    SOURCE_PEER_SYNC,
    clamp_refill_timestamps_recursive,
    merge_quota_bucket as _ssot_merge_quota_bucket,
)
from core.fs_atomic import atomic_write_json, read_json_quarantine

logger = logging.getLogger("HubImport")

FLEET_PORT = int(os.environ.get("ANTIGRAVITY_FLEET_PORT", "18089"))
UDP_MAGIC = b"AGHUB_FLEET_V1:"
LEASE_TTL_SEC = 90.0
CLAIM_TTL_SEC = 45.0
MAX_PEER_HTTP_BODY_BYTES = 2 * 1024 * 1024
VALID_SLOTS = ("auto", "1", "2", "3", "4")

_ALLOWED_VLAN_NETS = (
    ipaddress.ip_network("100.64.0.0/10"),   # RFC-6598 Tailscale / ZeroTier / CGNAT VLAN
    ipaddress.ip_network("10.0.0.0/8"),      # RFC-1918
    ipaddress.ip_network("172.16.0.0/12"),   # RFC-1918
    ipaddress.ip_network("192.168.0.0/16"),  # RFC-1918
    ipaddress.ip_network("127.0.0.0/8"),     # IPv4 loopback
    ipaddress.ip_network("169.254.0.0/16"),  # IPv4 link-local
    ipaddress.ip_network("::1/128"),         # IPv6 loopback
    ipaddress.ip_network("fc00::/7"),        # IPv6 ULA
    ipaddress.ip_network("fe80::/10"),       # IPv6 link-local
)


def is_allowed_lan_or_vlan_ip(ip: str) -> bool:
    """Strictly allow only loopback, LAN (RFC-1918/ULA/link-local), or Virtual LAN (100.64.0.0/10)."""
    s = str(ip or "").strip()
    if s.startswith("[") and s.endswith("]"):
        s = s[1:-1]
    if s.startswith("::ffff:"):
        s = s[7:]
    if "%" in s:
        s = s.split("%", 1)[0]
    try:
        addr = ipaddress.ip_address(s)
    except ValueError:
        return False
    return any(addr in net for net in _ALLOWED_VLAN_NETS)


def resolve_allowed_lan_ip(host: str) -> Optional[str]:
    """Resolve host to an IP only if it belongs strictly to LAN / Virtual-LAN; reject all public IPs."""
    raw = str(host or "").strip()
    if not raw:
        return None
    if raw.startswith("[") and raw.endswith("]"):
        raw = raw[1:-1]
    if is_allowed_lan_or_vlan_ip(raw):
        return raw
    try:
        infos = socket.getaddrinfo(raw, None, type=socket.SOCK_STREAM)
        for info in infos:
            cand = info[4][0]
            if is_allowed_lan_or_vlan_ip(cand):
                return cand
    except Exception:
        return None
    return None


def email_fingerprint(email: Any) -> str:
    """One-way 24-hex SHA-256 fingerprint so plaintext emails never traverse LAN/VLAN."""
    em = str(email or "").strip().lower()
    if not em:
        return ""
    return hashlib.sha256(f"aghub:v1:{em}".encode("utf-8")).hexdigest()[:24]


FLEET_CLOCK_ROLLBACK_MAX_SEC = 60.0

_CREDENTIAL_AND_CHANNEL_STRIP_FIELDS = frozenset(
    {
        "access_token",
        "refresh_token",
        "id_token",
        "expires_at",
        "expiry_timestamp",
        "oauth_channel",
        "aicode_scope_missing",
        "credentials_updated_ts",
    }
)
_V1_INBOUND_BLOCK_STRIP_FIELDS = frozenset(
    {
        "validation_blocked",
        "validation_url",
        "validation_blocked_reason",
        "validation_cooldown_until",
        "validation_updated_ts",
        *REFILL_TS_FIELDS,
    }
)


def load_fleet_shared_secret(base_dir: Optional[str] = None) -> Optional[bytes]:
    """Load optional fleet shared secret from env ANTIGRAVITY_FLEET_SECRET or data/fleet_secret.key."""
    env_secret = str(os.environ.get("ANTIGRAVITY_FLEET_SECRET") or "").strip()
    if env_secret:
        return env_secret.encode("utf-8")
    bdir = base_dir if base_dir else get_hub_base_dir()
    key_path = os.path.join(bdir, "data", "fleet_secret.key")
    try:
        if os.path.isfile(key_path):
            with open(key_path, "r", encoding="utf-8") as f:
                raw = f.read().strip()
            if raw:
                return raw.encode("utf-8")
    except Exception:
        pass
    return None


def _strip_fields_recursive(obj: Any, forbidden_keys: Iterable[str]) -> Any:
    forbidden = forbidden_keys if isinstance(forbidden_keys, (set, frozenset)) else set(forbidden_keys)
    if isinstance(obj, dict):
        return {
            k: _strip_fields_recursive(v, forbidden)
            for k, v in obj.items()
            if k not in forbidden
        }
    if isinstance(obj, list):
        return [_strip_fields_recursive(item, forbidden) for item in obj]
    return copy.deepcopy(obj)


def strip_credential_fields_for_v1(state: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively strip all credential and channel fields for unauthenticated v1 rolling upgrade."""
    if not isinstance(state, dict):
        return {}
    cleaned = _strip_fields_recursive(state, _CREDENTIAL_AND_CHANNEL_STRIP_FIELDS)
    return cleaned if isinstance(cleaned, dict) else {}


def sanitize_v1_inbound_state(
    state: Dict[str, Any],
    *,
    strip_refill_ts: bool = True,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """Strip credentials, channel metadata, and validation block fields from inbound v1 records."""
    if not isinstance(state, dict):
        return {}
    if strip_refill_ts:
        forbidden = _CREDENTIAL_AND_CHANNEL_STRIP_FIELDS | _V1_INBOUND_BLOCK_STRIP_FIELDS | {"_peer_legacy"}
    else:
        forbidden = (
            _CREDENTIAL_AND_CHANNEL_STRIP_FIELDS
            | (_V1_INBOUND_BLOCK_STRIP_FIELDS - set(REFILL_TS_FIELDS))
            | {"_peer_legacy"}
        )
    cleaned = _strip_fields_recursive(state, forbidden)
    if not isinstance(cleaned, dict):
        return {}
    clamped = clamp_refill_timestamps_recursive(cleaned, now_ts)
    return clamped if isinstance(clamped, dict) else {}


def _account_sync_keys(email: str) -> Tuple[bytes, bytes]:
    """Derive per-account symmetric encryption and HMAC keys from canonical lowercased email (v1)."""
    em = str(email or "").strip().lower()
    enc_key = hashlib.sha256(f"aghub:acct-sync-enc:v1:{em}".encode("utf-8")).digest()
    mac_key = hashlib.sha256(f"aghub:acct-sync-mac:v1:{em}".encode("utf-8")).digest()
    return enc_key, mac_key


def _account_sync_keys_v2(shared_secret: bytes, email: str) -> Tuple[bytes, bytes]:
    """Derive per-account v2 encryption and HMAC keys from the fleet shared secret."""
    em = str(email or "").strip().lower()
    enc_key = hmac.new(shared_secret, f"aghub:acct-sync-enc:v2:{em}".encode("utf-8"), hashlib.sha256).digest()
    mac_key = hmac.new(shared_secret, f"aghub:acct-sync-mac:v2:{em}".encode("utf-8"), hashlib.sha256).digest()
    return enc_key, mac_key


def _xor_keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "little")).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_account_sync_record(email: str, state: Dict[str, Any]) -> str:
    """Encrypt and authenticate a single v1 account state snapshot (backward-compatible signature)."""
    em = str(email or "").strip().lower()
    if not em or not isinstance(state, dict):
        return ""
    fp_bytes = email_fingerprint(em).encode("ascii")
    enc_key, mac_key = _account_sync_keys(em)
    nonce = secrets.token_bytes(16)
    plaintext = json.dumps(state, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    stream = _xor_keystream(enc_key, nonce, len(plaintext))
    ciphertext = bytes(a ^ b for a, b in zip(plaintext, stream))
    tag = hmac.new(mac_key, b"v1:" + fp_bytes + b":" + nonce + ciphertext, hashlib.sha256).digest()
    return base64.b64encode(nonce + tag + ciphertext).decode("ascii")


def decrypt_account_sync_record(email: str, blob_b64: str) -> Optional[Dict[str, Any]]:
    """Verify HMAC and decrypt an incoming v1 per-account LAN sync record (accepts optional v1: prefix)."""
    em = str(email or "").strip().lower()
    if not em or not blob_b64:
        return None
    raw_b64 = str(blob_b64).strip()
    if raw_b64.startswith("v1:"):
        raw_b64 = raw_b64[3:]
    try:
        raw = base64.b64decode(raw_b64.encode("ascii"), validate=True)
    except Exception:
        return None
    if len(raw) < 48:
        return None
    nonce = raw[:16]
    tag = raw[16:48]
    ciphertext = raw[48:]
    fp_bytes = email_fingerprint(em).encode("ascii")
    enc_key, mac_key = _account_sync_keys(em)
    expected_tag = hmac.new(mac_key, b"v1:" + fp_bytes + b":" + nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        return None
    stream = _xor_keystream(enc_key, nonce, len(ciphertext))
    plaintext = bytes(a ^ b for a, b in zip(ciphertext, stream))
    try:
        obj = json.loads(plaintext.decode("utf-8"))
    except Exception:
        return None
    return obj if isinstance(obj, dict) else None


def encrypt_account_sync_record_v2(
    email: str,
    state: Dict[str, Any],
    shared_secret: bytes,
    node_uid: str,
    state_epoch: int,
) -> str:
    """Encrypt and authenticate a v2 account sync record with HMAC over node_uid, state_epoch, nonce, ciphertext."""
    em = str(email or "").strip().lower()
    uid = str(node_uid or "").strip()
    if not em or not uid or not shared_secret or not isinstance(state, dict):
        return ""
    fp_bytes = email_fingerprint(em).encode("ascii")
    uid_bytes = uid.encode("utf-8")
    epoch_bytes = str(int(state_epoch)).encode("ascii")
    enc_key, mac_key = _account_sync_keys_v2(shared_secret, em)
    nonce = secrets.token_bytes(16)
    plaintext = json.dumps(state, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    stream = _xor_keystream(enc_key, nonce, len(plaintext))
    ciphertext = bytes(a ^ b for a, b in zip(plaintext, stream))
    mac_input = b"v2:" + fp_bytes + b":" + uid_bytes + b":" + epoch_bytes + b":" + nonce + ciphertext
    tag = hmac.new(mac_key, mac_input, hashlib.sha256).digest()
    return "v2:" + base64.b64encode(nonce + tag + ciphertext).decode("ascii")


def decrypt_account_sync_record_v2(
    email: str,
    blob: str,
    shared_secret: bytes,
    node_uid: str,
    state_epoch: int,
) -> Optional[Dict[str, Any]]:
    """Verify v2 HMAC (covering node_uid, state_epoch, nonce, ciphertext) and decrypt account state."""
    em = str(email or "").strip().lower()
    uid = str(node_uid or "").strip()
    if not em or not uid or not shared_secret or not blob:
        return None
    raw_blob = str(blob).strip()
    if not raw_blob.startswith("v2:"):
        return None
    try:
        raw = base64.b64decode(raw_blob[3:].encode("ascii"), validate=True)
    except Exception:
        return None
    if len(raw) < 48:
        return None
    nonce = raw[:16]
    tag = raw[16:48]
    ciphertext = raw[48:]
    fp_bytes = email_fingerprint(em).encode("ascii")
    uid_bytes = uid.encode("utf-8")
    epoch_bytes = str(int(state_epoch)).encode("ascii")
    enc_key, mac_key = _account_sync_keys_v2(shared_secret, em)
    mac_input = b"v2:" + fp_bytes + b":" + uid_bytes + b":" + epoch_bytes + b":" + nonce + ciphertext
    expected_tag = hmac.new(mac_key, mac_input, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        return None
    stream = _xor_keystream(enc_key, nonce, len(ciphertext))
    plaintext = bytes(a ^ b for a, b in zip(ciphertext, stream))
    try:
        obj = json.loads(plaintext.decode("utf-8"))
    except Exception:
        return None
    if not isinstance(obj, dict):
        return None
    clamped = clamp_refill_timestamps_recursive(obj, time.time())
    return clamped if isinstance(clamped, dict) else None


_SYNCABLE_CREDENTIAL_FIELDS = (
    "refresh_token",
    "access_token",
    "expires_at",
    "expiry_timestamp",
    "aicode_scope_missing",
    "oauth_channel",
)
_SYNCABLE_QUOTA_FIELDS = (
    "gemini",
    "claude",
    "gemini4",
    "tier",
    "tier_display",
    "is_ultra",
    "pro",
    "paid_tier_id",
    "paid_tier_name",
    "has_5h",
    "has_neon",
    "hdy_only",
    "claude_disabled",
    "claude_models",
    "claude_version",
    "region_restricted",
    "region_code",
    "region_reason",
    "region_change_url",
    "_region_checked_ts",
    "_paid_tier_checked_ts",
    "banned",
    "ban_reason",
    "disabled",
    "disabled_reason",
    "weekly_estimated",
)


def extract_syncable_account_state(acc: Dict[str, Any]) -> Dict[str, Any]:
    """Extract wire-syncable verification, OAuth credential, quota, and tier state (never device_profile)."""
    if not isinstance(acc, dict):
        return {}
    out: Dict[str, Any] = {
        "validation_blocked": bool(acc.get("validation_blocked", False)),
        "validation_url": acc.get("validation_url") if acc.get("validation_blocked") else None,
        "validation_blocked_reason": acc.get("validation_blocked_reason") if acc.get("validation_blocked") else None,
        "validation_cooldown_until": int(acc.get("validation_cooldown_until") or 0),
        "validation_updated_ts": int(acc.get("validation_updated_ts") or 0),
        "credentials_updated_ts": int(acc.get("credentials_updated_ts") or 0),
        "last_refreshed_ts": int(acc.get("last_refreshed_ts") or 0),
        "last_quota_source": str(acc.get("last_quota_source") or ""),
        "last_warmup_ts": int(acc.get("last_warmup_ts") or 0),
        "next_warmup_ts": int(acc.get("next_warmup_ts") or 0),
    }
    for key in _SYNCABLE_CREDENTIAL_FIELDS:
        if key in acc:
            out[key] = copy.deepcopy(acc.get(key))
    for key in _SYNCABLE_QUOTA_FIELDS:
        if key in acc:
            out[key] = copy.deepcopy(acc.get(key))
    return out


def _merge_quota_bucket(
    local_bkt: Any,
    remote_bkt: Any,
    *,
    now_ts: float,
    include_5h: bool,
    peer_legacy: bool = False,
    remote_source: str = "",
) -> Tuple[Any, bool]:
    """Merge a peer quota bucket via core.quota_merge SSOT while blocking stale same-window bounces."""
    return _ssot_merge_quota_bucket(
        local_bkt,
        remote_bkt,
        source=SOURCE_PEER_SYNC,
        now_ts=now_ts,
        include_5h=include_5h,
        peer_legacy=peer_legacy,
        remote_source=remote_source,
    )


def merge_synced_account_state(
    local_acc: Dict[str, Any],
    remote_state: Dict[str, Any],
) -> Tuple[bool, List[str]]:
    """
    Deterministically merge a newer peer account state into local_acc.
    Returns (changed, change_tags) with tags in {'validation', 'credentials', 'quota', 'warmup'}.
    """
    if not isinstance(local_acc, dict) or not isinstance(remote_state, dict):
        return False, []

    tags: List[str] = []
    loc_ref_ts = int(local_acc.get("last_refreshed_ts") or 0)
    rem_ref_ts = int(remote_state.get("last_refreshed_ts") or 0)

    # 1. Validation / unblock state merge (monotonically resolved by validation_updated_ts / last_refreshed_ts)
    loc_val_ts = max(int(local_acc.get("validation_updated_ts") or 0), loc_ref_ts)
    rem_val_ts = max(int(remote_state.get("validation_updated_ts") or 0), rem_ref_ts)
    if rem_val_ts > loc_val_ts:
        rem_blocked = bool(remote_state.get("validation_blocked", False))
        rem_url = remote_state.get("validation_url") if rem_blocked else None
        rem_reason = remote_state.get("validation_blocked_reason") if rem_blocked else None
        rem_cd = int(remote_state.get("validation_cooldown_until") or 0) if rem_blocked else 0
        if (
            bool(local_acc.get("validation_blocked", False)) != rem_blocked
            or local_acc.get("validation_url") != rem_url
            or int(local_acc.get("validation_cooldown_until") or 0) != rem_cd
        ):
            tags.append("validation")
        local_acc["validation_blocked"] = rem_blocked
        local_acc["validation_url"] = rem_url
        local_acc["validation_blocked_reason"] = rem_reason
        local_acc["validation_cooldown_until"] = rem_cd
        local_acc["validation_updated_ts"] = rem_val_ts

    # 2. OAuth credential merge (newer refresh/access tokens & aicode_scope_missing healing)
    loc_cred_ts = max(int(local_acc.get("credentials_updated_ts") or 0), loc_ref_ts)
    rem_cred_ts = max(int(remote_state.get("credentials_updated_ts") or 0), rem_ref_ts)
    rem_rt = str(remote_state.get("refresh_token") or "").strip()
    if rem_cred_ts > loc_cred_ts and rem_rt:
        cred_changed = False
        for key in _SYNCABLE_CREDENTIAL_FIELDS:
            if key in remote_state and local_acc.get(key) != remote_state.get(key):
                local_acc[key] = copy.deepcopy(remote_state.get(key))
                cred_changed = True
        local_acc["credentials_updated_ts"] = rem_cred_ts
        if isinstance(local_acc.get("token"), dict):
            tok = local_acc["token"]
            if remote_state.get("access_token"):
                tok["access_token"] = remote_state["access_token"]
            tok["refresh_token"] = rem_rt
            if remote_state.get("expiry_timestamp"):
                tok["expiry_timestamp"] = remote_state["expiry_timestamp"]
        if cred_changed:
            tags.append("credentials")

    # 3. Fresher quotas, tier, region, banned/disabled state (preserve local device_profile)
    if rem_ref_ts > loc_ref_ts:
        now_val = time.time()
        peer_legacy = bool(remote_state.get("_peer_legacy", False))
        rem_source_raw = str(remote_state.get("last_quota_source") or "").strip()
        rem_source = rem_source_raw or ("lan_sync" if peer_legacy else "")
        quota_changed = False
        any_blocked = False
        for key in _SYNCABLE_QUOTA_FIELDS:
            if key in remote_state:
                rem_val = remote_state.get(key)
                if key in ("gemini", "claude"):
                    new_v, bkt_blocked = _merge_quota_bucket(
                        local_acc.get(key),
                        rem_val,
                        now_ts=now_val,
                        include_5h=True,
                        peer_legacy=peer_legacy,
                        remote_source=rem_source,
                    )
                    any_blocked = any_blocked or bkt_blocked
                elif key == "gemini4":
                    new_v, bkt_blocked = _merge_quota_bucket(
                        local_acc.get(key),
                        rem_val,
                        now_ts=now_val,
                        include_5h=False,
                        peer_legacy=peer_legacy,
                        remote_source=rem_source,
                    )
                    any_blocked = any_blocked or bkt_blocked
                else:
                    new_v = copy.deepcopy(rem_val)
                if local_acc.get(key) != new_v:
                    local_acc[key] = new_v
                    quota_changed = True
        local_acc.pop("_peer_legacy", None)
        if not any_blocked and (quota_changed or (loc_ref_ts <= 0 and rem_ref_ts > 0)):
            local_acc["last_refreshed_ts"] = max(loc_ref_ts, rem_ref_ts)
        if quota_changed or (loc_ref_ts <= 0 and not any_blocked and rem_ref_ts > 0):
            if rem_source_raw:
                local_acc["last_quota_source"] = (
                    rem_source_raw if rem_source_raw.lower().startswith("lan_sync") else "lan_sync"
                )
            tags.append("quota")

    # 4. Warmup schedule deduplication across LAN hosts
    rem_wu = int(remote_state.get("last_warmup_ts") or 0)
    loc_wu = int(local_acc.get("last_warmup_ts") or 0)
    if rem_wu > loc_wu:
        local_acc["last_warmup_ts"] = rem_wu
        if int(remote_state.get("next_warmup_ts") or 0) > int(local_acc.get("next_warmup_ts") or 0):
            local_acc["next_warmup_ts"] = int(remote_state.get("next_warmup_ts") or 0)
        tags.append("warmup")

    return (len(tags) > 0), tags


def normalize_slot(raw_slot: Any) -> str:
    """Normalize user node slot choice to 'auto' or '1'..'4' (also accepts legacy '01'..'04')."""
    s = str(raw_slot or "").strip().lower()
    if not s or s == "auto":
        return "auto"
    if s.isdigit():
        num = int(s)
        if 1 <= num <= 9:
            return str(num)
    return "auto"


def _hub_base_dir(base_dir: Optional[str] = None) -> str:
    if base_dir:
        return base_dir
    return os.environ.get("ANTIGRAVITY_HUB_DIR") or os.path.expanduser("~/.antigravity_hub")


def _default_state_file_path(base_dir: Optional[str] = None) -> str:
    return os.path.join(_hub_base_dir(base_dir), "data", "fleet_sync_state.json")


def _default_epoch_file_path(base_dir: Optional[str] = None) -> str:
    return os.path.join(_hub_base_dir(base_dir), "data", "fleet_epoch.json")


def _load_or_create_node_uid(base_dir: Optional[str] = None, ephemeral: bool = False) -> str:
    if ephemeral:
        return secrets.token_hex(6)
    uid_path = os.path.join(_hub_base_dir(base_dir), "data", "fleet_node_uid")
    try:
        if os.path.isfile(uid_path):
            with open(uid_path, "r", encoding="utf-8") as f:
                existing = f.read().strip()
            if existing and len(existing) >= 6:
                return existing[:24]
    except Exception:
        pass
    new_uid = secrets.token_hex(6)
    try:
        os.makedirs(os.path.dirname(uid_path), exist_ok=True)
        with open(uid_path, "w", encoding="utf-8") as f:
            f.write(new_uid + "\n")
    except Exception:
        pass
    return new_uid


def load_static_peers_config(
    config_path: Optional[str] = None,
    base_dir: Optional[str] = None,
) -> Tuple[str, Dict[str, str], int]:
    """
    Optional power-user static LAN/VLAN peer list for Tailscale or strict firewalls.
    Reads ~/.antigravity_hub/fleet_peers.json (falling back silently to local_fleet_peers.json).
    Any non-LAN/VLAN peer addresses are filtered out strictly.
    """
    env_peers = str(os.environ.get("ANTIGRAVITY_FLEET_PEERS") or "").strip()
    env_slot = normalize_slot(os.environ.get("ANTIGRAVITY_FLEET_SLOT") or os.environ.get("ANTIGRAVITY_FLEET_HOST_ID") or "")
    env_port = int(os.environ.get("ANTIGRAVITY_FLEET_PORT", str(FLEET_PORT)))
    if env_peers:
        try:
            parsed = json.loads(env_peers)
            if isinstance(parsed, dict):
                return env_slot, {str(k): str(v) for k, v in parsed.items() if v}, env_port
        except Exception:
            pass

    candidates = []
    if config_path:
        candidates.append(config_path)
    else:
        bdir = _hub_base_dir(base_dir)
        candidates.append(os.path.join(bdir, "fleet_peers.json"))
        candidates.append(os.path.join(bdir, "local_fleet_peers.json"))

    for cfg_path in candidates:
        if os.path.isfile(cfg_path):
            try:
                with open(cfg_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    raw_slot = data.get("node_slot") or data.get("host_id") or ""
                    slot = env_slot if env_slot != "auto" else normalize_slot(raw_slot)
                    raw_peers = data.get("peers")
                    peers = {str(k): str(v) for k, v in raw_peers.items() if v} if isinstance(raw_peers, dict) else {}
                    port = int(data.get("port") or env_port)
                    return slot, peers, port
            except Exception as e:
                logger.debug(f"Skip reading optional fleet peers file ({cfg_path}): {e}")
    return env_slot, {}, env_port


def _parse_host_port(addr: str, default_port: int) -> Tuple[str, int]:
    s = str(addr or "").strip()
    if not s:
        return "", default_port
    if s.startswith("["):
        end = s.find("]")
        if end != -1:
            host = s[1:end]
            rest = s[end + 1:]
            if rest.startswith(":") and rest[1:].isdigit():
                return host, int(rest[1:])
            return host, default_port
    if ":" in s and s.count(":") == 1:
        h, p = s.rsplit(":", 1)
        if p.isdigit():
            return h, int(p)
    return s, default_port


def _get_local_lan_ips() -> Set[str]:
    ips: Set[str] = {"127.0.0.1", "::1"}
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("10.255.255.255", 1))
            ips.add(s.getsockname()[0])
        finally:
            s.close()
    except Exception:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            ip = info[4][0]
            if is_allowed_lan_or_vlan_ip(ip):
                ips.add(ip)
    except Exception:
        pass
    return ips


class FleetSyncGuard:
    """Zero-config LAN / Virtual-LAN multi-device account exclusion & corner badge sync guard."""

    def __init__(
        self,
        node_uid: Optional[str] = None,
        preferred_slot: Optional[str] = None,
        static_peers: Optional[Dict[str, str]] = None,
        port: Optional[int] = None,
        config_path: Optional[str] = None,
        state_file_path: Optional[str] = None,
        base_dir: Optional[str] = None,
        enable_udp_broadcast: bool = True,
        require_v2: bool = False,
        legacy_v1_allowlist: Optional[Iterable[str]] = None,
        show_badges_enabled: bool = True,
        anti_collision_enabled: bool = True,
    ):
        cfg_slot, cfg_peers, cfg_port = load_static_peers_config(config_path=config_path, base_dir=base_dir)
        ephemeral = (port == 0)
        self._base_dir: Optional[str] = base_dir
        self.node_uid: str = str(node_uid or _load_or_create_node_uid(base_dir=base_dir, ephemeral=ephemeral))
        self.preferred_slot: str = normalize_slot(preferred_slot if preferred_slot is not None else cfg_slot)
        self.static_peers: Dict[str, str] = dict(static_peers if static_peers is not None else cfg_peers)
        self.port: int = int(port if port is not None else cfg_port)
        self.enable_udp_broadcast: bool = bool(enable_udp_broadcast)
        self.require_v2: bool = bool(require_v2)
        if legacy_v1_allowlist is not None:
            self._legacy_v1_allowlist: Set[str] = {
                str(x).strip() for x in legacy_v1_allowlist if str(x).strip()
            }
        else:
            env_allow = str(os.environ.get("ANTIGRAVITY_FLEET_LEGACY_V1_ALLOWLIST") or "").strip()
            self._legacy_v1_allowlist = {
                x.strip() for x in env_allow.split(",") if x.strip()
            }

        self._lock = threading.RLock()
        self._epoch_io_lock = threading.Lock()
        self._enabled: bool = False
        self._show_badges_enabled: bool = bool(show_badges_enabled)
        self._anti_collision_enabled: bool = bool(anti_collision_enabled)
        self._active_email: str = ""
        self._claiming_email: str = ""
        self._claiming_ts: float = 0.0
        self._peers_cache: Dict[str, Dict[str, Any]] = {}
        self._discovered_addrs: Dict[str, Tuple[str, int]] = {}
        self._pool_emails: Set[str] = set()
        self._epoch_file_path: str = "" if ephemeral else _default_epoch_file_path(base_dir=base_dir)
        self._verified_v2_peers: Set[str] = set()
        self._state_epoch: int = self._load_initial_state_epoch()
        self._peer_state_epochs: Dict[str, Tuple[int, float]] = {}

        self._http_server: Optional[ThreadingHTTPServer] = None
        self._udp_sock: Optional[socket.socket] = None
        self._http_thread: Optional[threading.Thread] = None
        self._udp_thread: Optional[threading.Thread] = None
        self._hb_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._started: bool = False

        self._active_email_fn: Optional[Callable[[], str]] = None
        self._pool_emails_fn: Optional[Callable[[], Iterable[str]]] = None
        self._state_sync_enabled: bool = True
        self._export_account_states_fn: Optional[Callable[[], Dict[str, Dict[str, Any]]]] = None
        self._apply_account_states_fn: Optional[Callable[[Dict[str, Dict[str, Any]]], int]] = None
        self._peer_synced_pairs: Dict[Tuple[str, int], Tuple[str, str]] = {}

        if state_file_path is not None:
            self._state_file_path = state_file_path
        elif ephemeral:
            self._state_file_path = ""
        else:
            self._state_file_path = _default_state_file_path(base_dir=base_dir)
        self._last_persisted_sig: Optional[str] = None

    def _load_initial_state_epoch(self) -> int:
        """Load persisted monotonic epoch for self.node_uid from sidecar fleet_epoch.json."""
        if not self._epoch_file_path:
            return 0
        persisted_for_self = 0
        with self._epoch_io_lock:
            try:
                if os.path.isfile(self._epoch_file_path):
                    data = read_json_quarantine(self._epoch_file_path, default={}, expect_type=dict)
                    if isinstance(data, dict):
                        raw_val = data.get(self.node_uid, 0)
                        persisted_for_self = max(0, int(raw_val or 0))
            except Exception:
                persisted_for_self = 0
        init_epoch = max(persisted_for_self, 0) + 1
        self._persist_state_epoch(init_epoch)
        return init_epoch

    def _persist_state_epoch(self, epoch: int) -> None:
        """Persist monotonic epoch per node_uid into sidecar fleet_epoch.json (cleaning legacy keys)."""
        if not self._epoch_file_path:
            return
        with self._epoch_io_lock:
            try:
                data: Dict[str, Any] = {}
                if os.path.isfile(self._epoch_file_path):
                    loaded = read_json_quarantine(self._epoch_file_path, default={}, expect_type=dict)
                    if isinstance(loaded, dict):
                        data = dict(loaded)
                data.pop("_verified_v2_peers", None)
                prev = 0
                try:
                    prev = max(0, int(data.get(self.node_uid) or 0))
                except Exception:
                    prev = 0
                data[self.node_uid] = max(prev, int(epoch))
                atomic_write_json(self._epoch_file_path, data, mode=0o600, fsync=True)
            except Exception as e:
                logger.debug(f"Persist fleet epoch skipped ({self._epoch_file_path}): {e}")

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._started and self._enabled

    @property
    def show_badges_enabled(self) -> bool:
        with self._lock:
            return self._show_badges_enabled

    def set_show_badges_enabled(self, enabled: bool) -> None:
        changed = False
        with self._lock:
            val = bool(enabled)
            if self._show_badges_enabled != val:
                self._show_badges_enabled = val
                changed = True
        if changed:
            self.persist_fleet_state()

    @property
    def anti_collision_enabled(self) -> bool:
        with self._lock:
            return self._anti_collision_enabled

    def set_anti_collision_enabled(self, enabled: bool) -> None:
        changed = False
        with self._lock:
            val = bool(enabled)
            if self._anti_collision_enabled != val:
                self._anti_collision_enabled = val
                changed = True
        if changed:
            self.persist_fleet_state()

    def set_preferred_slot(self, slot: str) -> None:
        norm = normalize_slot(slot)
        changed = False
        with self._lock:
            if self.preferred_slot != norm:
                self.preferred_slot = norm
                changed = True
        if changed:
            self.persist_fleet_state()

    def set_pool_emails(self, emails: Iterable[str]) -> None:
        cleaned = {str(e or "").strip().lower() for e in emails if str(e or "").strip()}
        with self._lock:
            self._pool_emails = cleaned

    def _get_fp_to_email_map(self) -> Dict[str, str]:
        emails: Set[str] = set()
        if self._pool_emails_fn is not None:
            try:
                for em in self._pool_emails_fn():
                    c = str(em or "").strip().lower()
                    if c:
                        emails.add(c)
            except Exception:
                pass
        with self._lock:
            emails.update(self._pool_emails)
            if self._active_email:
                emails.add(self._active_email)
            if self._claiming_email:
                emails.add(self._claiming_email)
        return {email_fingerprint(em): em for em in emails if em}

    def set_local_active(self, active_email: str) -> None:
        em = str(active_email or "").strip().lower()
        changed = False
        with self._lock:
            if self._active_email != em:
                self._active_email = em
                if em:
                    self._pool_emails.add(em)
                changed = True
        if changed and self._enabled:
            self.persist_fleet_state()

    def begin_claim(self, target_email: str) -> None:
        em = str(target_email or "").strip().lower()
        if not em or not self._enabled:
            return
        with self._lock:
            self._claiming_email = em
            self._claiming_ts = time.time()
            self._pool_emails.add(em)
        self.push_heartbeat_to_peers(timeout_sec=0.5)
        self._send_udp_announce()

    def finish_claim(self, new_active_email: Optional[str] = None, async_broadcast: bool = True) -> None:
        with self._lock:
            if new_active_email is not None:
                em = str(new_active_email or "").strip().lower()
                self._active_email = em
                if em:
                    self._pool_emails.add(em)
            self._claiming_email = ""
            self._claiming_ts = 0.0
        if self._enabled:
            self.persist_fleet_state()
            if async_broadcast:
                def _bg_notify() -> None:
                    try:
                        self.push_heartbeat_to_peers(timeout_sec=0.5)
                        self._send_udp_announce()
                    except Exception:
                        pass
                threading.Thread(target=_bg_notify, daemon=True, name="fleet-finish-claim").start()
            else:
                self.push_heartbeat_to_peers(timeout_sec=0.5)
                self._send_udp_announce()

    def get_self_payload(self, now_ts: Optional[float] = None) -> Dict[str, Any]:
        """Build wire-safe payload containing ONLY SHA-256 email fingerprints (never plaintext emails)."""
        now = time.time() if now_ts is None else float(now_ts)
        if self._active_email_fn is not None:
            try:
                cur = str(self._active_email_fn() or "").strip().lower()
                with self._lock:
                    self._active_email = cur
                    if cur:
                        self._pool_emails.add(cur)
            except Exception:
                pass
        with self._lock:
            claiming_em = (
                self._claiming_email
                if (self._claiming_email and (now - self._claiming_ts) <= CLAIM_TTL_SEC)
                else ""
            )
            fresh_peers: Dict[str, Dict[str, Any]] = {}
            for puid, rec in self._peers_cache.items():
                if puid == self.node_uid or not isinstance(rec, dict):
                    continue
                if (now - float(rec.get("ts") or 0.0)) <= LEASE_TTL_SEC:
                    fresh_peers[puid] = {
                        "node_uid": puid,
                        "slot": rec.get("slot", "auto"),
                        "active_fp": rec.get("active_fp", ""),
                        "claiming_fp": rec.get("claiming_fp", ""),
                        "claiming_ts": rec.get("claiming_ts", 0.0),
                        "acct_digest": rec.get("acct_digest", ""),
                        "ts": rec.get("ts", now),
                    }
            return {
                "v": 1,
                "node_uid": self.node_uid,
                "slot": self.preferred_slot,
                "http_port": self.port,
                "active_fp": email_fingerprint(self._active_email),
                "claiming_fp": email_fingerprint(claiming_em),
                "claiming_ts": self._claiming_ts if claiming_em else 0.0,
                "acct_digest": self._compute_account_states_digest() if self._state_sync_enabled else "",
                "ts": now,
                "peers_cache": fresh_peers,
            }

    def ingest_peer_record(
        self,
        rec: Dict[str, Any],
        sender_ip: str = "",
        now_ts: Optional[float] = None,
    ) -> bool:
        """Ingest a peer lease record (fingerprint-only; strictly rejects public IPs)."""
        if not isinstance(rec, dict):
            return False
        if sender_ip and not is_allowed_lan_or_vlan_ip(sender_ip):
            return False

        now = time.time() if now_ts is None else float(now_ts)
        puid = str(rec.get("node_uid") or rec.get("host_id") or "").strip()
        if not puid or puid == self.node_uid:
            return False

        rec_ts = float(rec.get("ts") or now)
        if abs(now - rec_ts) > LEASE_TTL_SEC:
            return False

        # Support fingerprint-only wire payloads (and backward-compat active_email hashed immediately)
        active_fp = str(rec.get("active_fp") or "").strip().lower()
        if not active_fp and rec.get("active_email"):
            active_fp = email_fingerprint(rec.get("active_email"))

        claiming_fp = str(rec.get("claiming_fp") or "").strip().lower()
        if not claiming_fp and rec.get("claiming_email"):
            claiming_fp = email_fingerprint(rec.get("claiming_email"))

        claim_ts = float(rec.get("claiming_ts") or 0.0)
        if claiming_fp and claim_ts > 0 and (now - claim_ts) > CLAIM_TTL_SEC:
            claiming_fp = ""
            claim_ts = 0.0

        slot_val = normalize_slot(rec.get("slot") or rec.get("host_id") or "auto")
        clean_rec = {
            "node_uid": puid,
            "slot": slot_val,
            "active_fp": active_fp,
            "claiming_fp": claiming_fp,
            "claiming_ts": claim_ts,
            "acct_digest": str(rec.get("acct_digest") or "").strip(),
            "ts": min(now, rec_ts),
        }

        updated = False
        with self._lock:
            prev = self._peers_cache.get(puid)
            if not prev or float(prev.get("ts") or 0.0) <= clean_rec["ts"]:
                if (
                    not prev
                    or prev.get("active_fp") != clean_rec["active_fp"]
                    or prev.get("claiming_fp") != clean_rec["claiming_fp"]
                    or prev.get("slot") != clean_rec["slot"]
                ):
                    updated = True
                self._peers_cache[puid] = clean_rec
            if sender_ip and is_allowed_lan_or_vlan_ip(sender_ip):
                http_p = int(rec.get("http_port") or FLEET_PORT)
                if 1 <= http_p <= 65535:
                    self._discovered_addrs[puid] = (sender_ip, http_p)

        nested = rec.get("peers_cache")
        if isinstance(nested, dict):
            for npuid, nrec in nested.items():
                if npuid != self.node_uid and isinstance(nrec, dict):
                    nrec_copy = dict(nrec)
                    nrec_copy.pop("peers_cache", None)
                    if self.ingest_peer_record(nrec_copy, sender_ip="", now_ts=now):
                        updated = True

        if updated and self._enabled:
            self.persist_fleet_state(now_ts=now)
        return updated

    def _collect_http_targets(self) -> List[Tuple[str, int]]:
        """Collect all LAN/VLAN HTTP peer targets (discovered + optional static), strictly blocking public IPs."""
        local_ips = _get_local_lan_ips()
        targets: List[Tuple[str, int]] = []
        seen: Set[Tuple[str, int]] = set()

        with self._lock:
            static_items = list(self.static_peers.values())
            disc_items = list(self._discovered_addrs.values())

        for raw_addr in static_items:
            host, port = _parse_host_port(raw_addr, self.port or FLEET_PORT)
            resolved = resolve_allowed_lan_ip(host)
            if not resolved:
                continue
            if resolved in local_ips and port == self.port:
                continue
            key = (resolved, port)
            if key not in seen:
                seen.add(key)
                targets.append(key)

        for ip, port in disc_items:
            if not is_allowed_lan_or_vlan_ip(ip):
                continue
            if ip in local_ips and port == self.port:
                continue
            key = (ip, port)
            if key not in seen:
                seen.add(key)
                targets.append(key)

        return targets

    def _peer_url(self, ip: str, port: int, path: str) -> str:
        if ":" in ip and not ip.startswith("["):
            return f"http://[{ip}]:{port}{path}"
        return f"http://{ip}:{port}{path}"

    def push_heartbeat_to_peers(self, timeout_sec: float = 0.6) -> int:
        targets = self._collect_http_targets()
        if not targets:
            return 0
        payload = self.get_self_payload()
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

        def _send(target: Tuple[str, int]) -> bool:
            ip, port = target
            if not is_allowed_lan_or_vlan_ip(ip):
                return False
            try:
                req = urllib.request.Request(
                    self._peer_url(ip, port, "/peer-heartbeat"),
                    data=body,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with direct_urlopen(req, timeout=timeout_sec) as resp:
                    if resp.status == 200:
                        raw_bytes = resp.read(MAX_PEER_HTTP_BODY_BYTES + 1)
                        if len(raw_bytes) > MAX_PEER_HTTP_BODY_BYTES:
                            return False
                        raw = raw_bytes.decode("utf-8", errors="ignore")
                        if raw.strip().startswith("{"):
                            self.ingest_peer_record(json.loads(raw), sender_ip=ip)
                        return True
            except Exception:
                return False
            return False

        ok_cnt = 0
        with ThreadPoolExecutor(max_workers=max(1, min(8, len(targets)))) as ex:
            for ok in ex.map(_send, targets):
                if ok:
                    ok_cnt += 1
        return ok_cnt

    def pull_peers_now(self, timeout_sec: float = 0.7) -> None:
        targets = self._collect_http_targets()
        if not targets:
            return

        def _fetch(target: Tuple[str, int]) -> None:
            ip, port = target
            if not is_allowed_lan_or_vlan_ip(ip):
                return
            try:
                req = urllib.request.Request(self._peer_url(ip, port, "/peer-lease"), method="GET")
                with direct_urlopen(req, timeout=timeout_sec) as resp:
                    if resp.status == 200:
                        raw_bytes = resp.read(MAX_PEER_HTTP_BODY_BYTES + 1)
                        if len(raw_bytes) > MAX_PEER_HTTP_BODY_BYTES:
                            return
                        raw = raw_bytes.decode("utf-8", errors="ignore")
                        if raw.strip().startswith("{"):
                            self.ingest_peer_record(json.loads(raw), sender_ip=ip)
            except Exception:
                return

        with ThreadPoolExecutor(max_workers=max(1, min(8, len(targets)))) as ex:
            list(ex.map(_fetch, targets))

    def _send_udp_announce(self) -> None:
        """Broadcast compact fingerprint-only UDP discovery packet on LAN (strictly local subnet)."""
        if not self.enable_udp_broadcast or self.port <= 0:
            return
        try:
            payload = self.get_self_payload()
            compact = {
                "v": 1,
                "node_uid": payload["node_uid"],
                "slot": payload["slot"],
                "http_port": payload["http_port"],
                "active_fp": payload["active_fp"],
                "claiming_fp": payload["claiming_fp"],
                "claiming_ts": payload["claiming_ts"],
                "acct_digest": payload.get("acct_digest", ""),
                "ts": payload["ts"],
                "peers_cache": payload.get("peers_cache") or {},
            }
            packet = UDP_MAGIC + json.dumps(compact, separators=(",", ":")).encode("utf-8")
            if len(packet) > 1400:
                compact["peers_cache"] = {}
                packet = UDP_MAGIC + json.dumps(compact, separators=(",", ":")).encode("utf-8")

            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                sock.settimeout(0.25)
                sock.sendto(packet, ("255.255.255.255", self.port))
                # Collect quick unicast replies (passes stateful ufw RELATED,ESTABLISHED!)
                deadline = time.time() + 0.22
                while time.time() < deadline:
                    try:
                        rem = max(0.02, deadline - time.time())
                        sock.settimeout(rem)
                        data, addr = sock.recvfrom(4096)
                        if data.startswith(UDP_MAGIC) and is_allowed_lan_or_vlan_ip(addr[0]):
                            rec = json.loads(data[len(UDP_MAGIC):].decode("utf-8", errors="ignore"))
                            self.ingest_peer_record(rec, sender_ip=addr[0])
                    except socket.timeout:
                        break
                    except Exception:
                        break
            finally:
                sock.close()
        except Exception:
            pass

    def _matched_online_nodes(self, now_ts: Optional[float] = None) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
        """
        Return (fp_to_email, list_of_matched_online_nodes_including_self).
        Implicit account-pool trust: peers whose active_fp/claiming_fp do not match ANY account
        in this host's local pool are ignored (protects against strangers on shared Wi-Fi).
        """
        now = time.time() if now_ts is None else float(now_ts)
        fp_map = self._get_fp_to_email_map()
        self_p = self.get_self_payload(now_ts=now)

        nodes: List[Dict[str, Any]] = [
            {
                "node_uid": self.node_uid,
                "slot": self.preferred_slot,
                "active_email": fp_map.get(self_p["active_fp"], self._active_email),
                "claiming_email": fp_map.get(self_p["claiming_fp"], ""),
                "claiming_ts": self_p["claiming_ts"],
                "is_self": True,
                "age_sec": 0,
            }
        ]

        with self._lock:
            peers_items = list(self._peers_cache.items())

        for puid, rec in peers_items:
            if puid == self.node_uid or not isinstance(rec, dict):
                continue
            age = now - float(rec.get("ts") or 0.0)
            if age > LEASE_TTL_SEC:
                continue
            act_em = fp_map.get(str(rec.get("active_fp") or ""), "")
            clm_fp = str(rec.get("claiming_fp") or "")
            clm_ts = float(rec.get("claiming_ts") or 0.0)
            clm_em = ""
            if clm_fp and (clm_ts <= 0 or (now - clm_ts) <= CLAIM_TTL_SEC):
                clm_em = fp_map.get(clm_fp, "")
            # Implicit account-pool trust: ignore strangers on shared Wi-Fi who share zero accounts
            if not act_em and not clm_em:
                continue
            nodes.append(
                {
                    "node_uid": puid,
                    "slot": normalize_slot(rec.get("slot") or "auto"),
                    "active_email": act_em,
                    "claiming_email": clm_em,
                    "claiming_ts": clm_ts if clm_em else 0.0,
                    "is_self": False,
                    "age_sec": max(0, int(age)),
                }
            )
        return fp_map, nodes

    def _assign_deterministic_badges(self, nodes: List[Dict[str, Any]]) -> Dict[str, str]:
        """Deterministically assign '1'..'N' badges so every machine in the fleet agrees on identical labels."""
        assigned: Dict[str, str] = {}
        used_nums: Set[int] = set()

        # 1. Honor explicit numeric slots first (tie-broken by node_uid)
        explicit = [n for n in nodes if n.get("slot", "auto").isdigit()]
        explicit.sort(key=lambda n: (int(n["slot"]), str(n["node_uid"])))
        deferred_auto: List[Dict[str, Any]] = []
        for n in explicit:
            num = int(n["slot"])
            if num not in used_nums:
                assigned[n["node_uid"]] = str(num)
                used_nums.add(num)
            else:
                deferred_auto.append(n)

        # 2. Assign lowest available integer to 'auto' (and collided) nodes sorted by node_uid
        autos = [n for n in nodes if not n.get("slot", "auto").isdigit()] + deferred_auto
        autos.sort(key=lambda n: str(n["node_uid"]))
        next_num = 1
        for n in autos:
            while next_num in used_nums:
                next_num += 1
            assigned[n["node_uid"]] = str(next_num)
            used_nums.add(next_num)
        return assigned

    def get_peer_occupied_accounts(self, refresh: bool = True, timeout_sec: float = 0.7) -> Dict[str, str]:
        """Return {email_lower: badge_num} occupied or being claimed by matched online peers."""
        if not self._enabled or not self._anti_collision_enabled:
            return {}
        if refresh:
            self.pull_peers_now(timeout_sec=timeout_sec)
        _, nodes = self._matched_online_nodes()
        badges = self._assign_deterministic_badges(nodes)
        occupied: Dict[str, str] = {}
        for n in nodes:
            if n["is_self"]:
                continue
            b = badges.get(n["node_uid"], n["node_uid"])
            if n["active_email"]:
                occupied[n["active_email"]] = b
            if n["claiming_email"]:
                occupied[n["claiming_email"]] = b
        return occupied

    def has_higher_priority_claim_conflict(self, target_email: str) -> Optional[str]:
        """Millisecond concurrent switch tie-breaker: lower badge number wins deterministically."""
        if not self._enabled or not self._anti_collision_enabled:
            return None
        em = str(target_email or "").strip().lower()
        if not em:
            return None
        self.pull_peers_now(timeout_sec=0.5)
        _, nodes = self._matched_online_nodes()
        badges = self._assign_deterministic_badges(nodes)
        my_badge = badges.get(self.node_uid, "99")
        my_key = (0, int(my_badge)) if my_badge.isdigit() else (1, my_badge)
        for n in nodes:
            if n["is_self"]:
                continue
            pb = badges.get(n["node_uid"], "99")
            if n["active_email"] == em:
                return pb
            if n["claiming_email"] == em:
                p_key = (0, int(pb)) if pb.isdigit() else (1, pb)
                if p_key < my_key:
                    return pb
        return None

    def get_email_node_badges(
        self,
        refresh: bool = False,
        now_ts: Optional[float] = None,
    ) -> Tuple[str, Dict[str, List[str]]]:
        """
        Return (self_badge, {email_lower: sorted_badges}).
        Quiet single-machine rule: returns empty {} unless >= 2 matched machines are online.
        """
        if not self._enabled or not self._show_badges_enabled:
            return "", {}
        if refresh:
            self.pull_peers_now(timeout_sec=0.5)
        _, nodes = self._matched_online_nodes(now_ts=now_ts)
        badges = self._assign_deterministic_badges(nodes)
        self_badge = badges.get(self.node_uid, "")

        # Only show badges when >= 2 machines sharing the account pool are online
        if len(nodes) < 2:
            return self_badge, {}

        mapping: Dict[str, List[str]] = {}
        for n in nodes:
            em = n.get("active_email") or ""
            b = badges.get(n["node_uid"], "")
            if not em or not b:
                continue
            arr = mapping.setdefault(em, [])
            if b not in arr:
                arr.append(b)
        for em in mapping:
            mapping[em].sort(key=lambda x: (0, int(x)) if x.isdigit() else (1, x))
        return self_badge, mapping

    def persist_fleet_state(self, state_path: Optional[str] = None, now_ts: Optional[float] = None) -> bool:
        """Atomically persist fleet badge snapshot for 0-HTTP Qt6 inotify rendering."""
        target_path = state_path if state_path is not None else self._state_file_path
        if not target_path:
            return False
        self_badge, email_nodes = self.get_email_node_badges(refresh=False, now_ts=now_ts)
        sig_payload = {
            "enabled": bool(self._enabled and self._show_badges_enabled),
            "show_badges_enabled": bool(self._show_badges_enabled),
            "anti_collision_enabled": bool(self._anti_collision_enabled),
            "self_node": self_badge,
            "email_nodes": email_nodes,
        }
        sig = json.dumps(sig_payload, sort_keys=True, ensure_ascii=False)
        if state_path is None and sig == self._last_persisted_sig and os.path.isfile(target_path):
            return False
        try:
            out = {
                "enabled": bool(self._enabled and self._show_badges_enabled),
                "show_badges_enabled": bool(self._show_badges_enabled),
                "anti_collision_enabled": bool(self._anti_collision_enabled),
                "self_node": self_badge,
                "node_uid": self.node_uid,
                "email_nodes": email_nodes,
                "updated_at": int(time.time() if now_ts is None else now_ts),
            }
            atomic_write_json(target_path, out, mode=0o600, fsync=True)
            if state_path is None:
                self._last_persisted_sig = sig
            return True
        except Exception as e:
            logger.debug(f"Write fleet sync snapshot skipped ({target_path}): {e}")
            return False

    def get_cluster_summary(self, refresh: bool = False) -> Dict[str, Any]:
        if not self._enabled:
            return {
                "enabled": False,
                "show_badges_enabled": bool(self._show_badges_enabled),
                "anti_collision_enabled": bool(self._anti_collision_enabled),
                "self_node": "",
                "online_count": 0,
                "email_nodes": {},
                "peer_occupied": {},
            }
        if refresh:
            self.pull_peers_now(timeout_sec=0.5)
        _, nodes = self._matched_online_nodes()
        badges = self._assign_deterministic_badges(nodes)
        self_badge, email_nodes = self.get_email_node_badges(refresh=False)
        return {
            "enabled": True,
            "show_badges_enabled": bool(self._show_badges_enabled),
            "anti_collision_enabled": bool(self._anti_collision_enabled),
            "node_uid": self.node_uid,
            "slot": self.preferred_slot,
            "self_node": self_badge,
            "online_count": len(nodes),
            "email_nodes": email_nodes,
            "peer_occupied": self.get_peer_occupied_accounts(refresh=False),
            "nodes": [
                {
                    "badge": badges.get(n["node_uid"], ""),
                    "is_self": n["is_self"],
                    "age_sec": n["age_sec"],
                }
                for n in nodes
            ],
        }

    def set_state_sync_enabled(self, enabled: bool) -> None:
        with self._lock:
            val = bool(enabled)
            if self._state_sync_enabled != val:
                self._state_sync_enabled = val
                self._peer_synced_pairs.clear()

    def _compute_account_states_digest(self) -> str:
        with self._lock:
            exp_fn = self._export_account_states_fn
            enabled = self._state_sync_enabled
        if not enabled or exp_fn is None:
            return ""
        try:
            states = exp_fn() or {}
        except Exception:
            return ""
        if not isinstance(states, dict) or not states:
            return ""
        rows: List[str] = []
        for em, st in states.items():
            if not isinstance(st, dict):
                continue
            fp = email_fingerprint(em)
            v_ts = int(st.get("validation_updated_ts") or 0)
            c_ts = int(st.get("credentials_updated_ts") or 0)
            r_ts = int(st.get("last_refreshed_ts") or 0)
            blk = 1 if st.get("validation_blocked") else 0
            wu = int(st.get("last_warmup_ts") or 0)
            rows.append(f"{fp}:{v_ts}:{c_ts}:{r_ts}:{blk}:{wu}")
        rows.sort()
        return hashlib.sha256("|".join(rows).encode("utf-8")).hexdigest()[:16]

    def build_account_sync_bundle(self) -> Dict[str, Any]:
        """Build encrypted, per-account HMAC-authenticated LAN/VLAN state bundle (zero plaintext emails)."""
        shared_secret = load_fleet_shared_secret(base_dir=self._base_dir)
        bundle_v = 2 if shared_secret is not None else 1
        now_ts = int(time.time())
        with self._lock:
            exp_fn = self._export_account_states_fn
            state_enabled = self._state_sync_enabled and self._enabled
            uid = self.node_uid
            if not state_enabled or exp_fn is None:
                return {
                    "v": bundle_v,
                    "quota_merge_v": QUOTA_MERGE_PROTOCOL_VERSION,
                    "node_uid": uid,
                    "state_epoch": self._state_epoch,
                    "digest": "",
                    "items": [],
                    "ts": now_ts,
                }
            self._state_epoch += 1
            epoch = self._state_epoch
        self._persist_state_epoch(epoch)
        try:
            raw_states = exp_fn() or {}
        except Exception:
            raw_states = {}
        items: List[Dict[str, str]] = []
        digest_rows: List[str] = []
        for em, raw_acc in raw_states.items():
            em_l = str(em or "").strip().lower()
            if not em_l or not isinstance(raw_acc, dict):
                continue
            fp = email_fingerprint(em_l)
            sync_st = extract_syncable_account_state(raw_acc)
            if shared_secret is not None:
                blob = encrypt_account_sync_record_v2(em_l, sync_st, shared_secret, uid, epoch)
                wire_st = sync_st
            else:
                wire_st = strip_credential_fields_for_v1(sync_st)
                raw_blob = encrypt_account_sync_record(em_l, wire_st)
                blob = f"v1:{raw_blob}" if raw_blob else ""
            if blob:
                items.append({"fp": fp, "blob": blob})
                digest_rows.append(
                    f"{fp}:{int(wire_st.get('validation_updated_ts') or 0)}:"
                    f"{int(wire_st.get('credentials_updated_ts') or 0)}:"
                    f"{int(wire_st.get('last_refreshed_ts') or 0)}:"
                    f"{1 if wire_st.get('validation_blocked') else 0}:"
                    f"{int(wire_st.get('last_warmup_ts') or 0)}"
                )
        digest_rows.sort()
        digest = hashlib.sha256("|".join(digest_rows).encode("utf-8")).hexdigest()[:16] if digest_rows else ""
        return {
            "v": bundle_v,
            "quota_merge_v": QUOTA_MERGE_PROTOCOL_VERSION,
            "node_uid": uid,
            "state_epoch": epoch,
            "digest": digest,
            "items": items,
            "ts": now_ts,
        }

    def ingest_account_sync_bundle(
        self,
        bundle: Dict[str, Any],
        sender_ip: str = "",
    ) -> int:
        """Decrypt matching local accounts from an incoming LAN/VLAN bundle and apply fresher states."""
        if not isinstance(bundle, dict):
            return 0
        if sender_ip and not is_allowed_lan_or_vlan_ip(sender_ip):
            return 0
        puid = str(bundle.get("node_uid") or "").strip()
        with self._lock:
            if not (self._enabled and self._state_sync_enabled):
                return 0
            apply_fn = self._apply_account_states_fn
            self_uid = self.node_uid
            require_v2 = self.require_v2
            legacy_allowlist = set(self._legacy_v1_allowlist)
            is_latched_v2_peer = bool(puid and puid in self._verified_v2_peers)
        if not puid or puid == self_uid:
            return 0
        raw_items = bundle.get("items")
        if not isinstance(raw_items, list) or not raw_items or apply_fn is None:
            return 0

        shared_secret = load_fleet_shared_secret(base_dir=self._base_dir)
        try:
            bundle_epoch = int(bundle.get("state_epoch") or 0)
        except Exception:
            bundle_epoch = 0
        try:
            bundle_ts = float(bundle.get("ts") or 0.0)
        except Exception:
            bundle_ts = 0.0
        now_ts = time.time()

        v2_allowed = False
        if shared_secret is not None and puid and bundle_epoch > 0:
            with self._lock:
                prev_epoch, prev_ts = self._peer_state_epochs.get(puid, (0, 0.0))
            clock_ok = (
                bundle_ts > 0.0
                and abs(now_ts - bundle_ts) <= FLEET_CLOCK_ROLLBACK_MAX_SEC
                and (prev_ts <= 0.0 or (prev_ts - bundle_ts) <= FLEET_CLOCK_ROLLBACK_MAX_SEC)
            )
            if bundle_epoch > prev_epoch and clock_ok:
                v2_allowed = True

        v1_allowed = (not require_v2 or puid in legacy_allowlist) and (not is_latched_v2_peer or puid in legacy_allowlist)
        bundle_ver = bundle.get("v")
        try:
            peer_qm_v = int(bundle.get("quota_merge_v") or 1)
        except Exception:
            peer_qm_v = 1
        is_legacy_peer = peer_qm_v < QUOTA_MERGE_PROTOCOL_VERSION

        fp_map = self._get_fp_to_email_map()
        decrypted: Dict[str, Dict[str, Any]] = {}
        v2_verified = False
        v2_verified_emails: Set[str] = set()
        for entry in raw_items:
            if not isinstance(entry, dict):
                continue
            fp = str(entry.get("fp") or "").strip().lower()
            blob = str(entry.get("blob") or "").strip()
            em_l = fp_map.get(fp, "")
            if not em_l or not blob:
                continue
            if blob.startswith("v2:"):
                if not v2_allowed or shared_secret is None:
                    continue
                st = decrypt_account_sync_record_v2(em_l, blob, shared_secret, puid, bundle_epoch)
                if isinstance(st, dict):
                    st = _strip_fields_recursive(st, {"_peer_legacy"})
                    if is_legacy_peer:
                        st = _strip_fields_recursive(st, REFILL_TS_FIELDS)
                    if isinstance(st, dict):
                        if is_legacy_peer:
                            st["_peer_legacy"] = True
                        decrypted[em_l] = st
                        v2_verified = True
                        v2_verified_emails.add(em_l)
            else:
                if not v1_allowed or bundle_ver == 2 or v2_verified or em_l in v2_verified_emails:
                    continue
                st = decrypt_account_sync_record(em_l, blob)
                if isinstance(st, dict):
                    v1_strip_refill = is_legacy_peer or (shared_secret is not None) or is_latched_v2_peer
                    cleaned = sanitize_v1_inbound_state(
                        st, strip_refill_ts=v1_strip_refill, now_ts=now_ts
                    )
                    if is_legacy_peer:
                        cleaned["_peer_legacy"] = True
                    decrypted[em_l] = cleaned

        if v2_verified and puid:
            with self._lock:
                self._verified_v2_peers.add(puid)
                prev_epoch, _ = self._peer_state_epochs.get(puid, (0, 0.0))
                if bundle_epoch > prev_epoch:
                    self._peer_state_epochs[puid] = (bundle_epoch, bundle_ts)

        if not decrypted:
            return 0
        try:
            return int(apply_fn(decrypted) or 0)
        except Exception as e:
            logger.debug(f"Apply peer account sync states failed: {e}")
            return 0

    def sync_account_states_with_peers(self, force: bool = False, timeout_sec: float = 1.2) -> int:
        """Bidirectionally sync encrypted per-account states with matched online LAN/VLAN peers."""
        with self._lock:
            if not (self._enabled and self._state_sync_enabled) or self._export_account_states_fn is None:
                return 0
            peers_copy = dict(self._peers_cache)
            disc_copy = dict(self._discovered_addrs)
        targets = self._collect_http_targets()
        if not targets:
            return 0

        addr_to_digest: Dict[Tuple[str, int], str] = {}
        for puid, addr in disc_copy.items():
            rec = peers_copy.get(puid)
            if isinstance(rec, dict):
                addr_to_digest[addr] = str(rec.get("acct_digest") or "")

        bundle = self.build_account_sync_bundle()
        my_digest = str(bundle.get("digest") or "")
        body = json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

        pending_targets: List[Tuple[str, int]] = []
        with self._lock:
            for tgt in targets:
                p_dig = addr_to_digest.get(tgt, "")
                prev_pair = self._peer_synced_pairs.get(tgt)
                if force or prev_pair is None or prev_pair != (my_digest, p_dig):
                    pending_targets.append(tgt)
        if not pending_targets:
            return 0

        total_updated = 0

        def _exchange(target: Tuple[str, int]) -> int:
            ip, port = target
            if not is_allowed_lan_or_vlan_ip(ip):
                return 0
            try:
                req = urllib.request.Request(
                    self._peer_url(ip, port, "/peer-account-sync"),
                    data=body,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with direct_urlopen(req, timeout=timeout_sec) as resp:
                    if resp.status == 200:
                        raw_bytes = resp.read(MAX_PEER_HTTP_BODY_BYTES + 1)
                        if len(raw_bytes) > MAX_PEER_HTTP_BODY_BYTES:
                            return 0
                        raw = raw_bytes.decode("utf-8", errors="ignore")
                        if raw.strip().startswith("{"):
                            peer_bundle = json.loads(raw)
                            cnt = self.ingest_account_sync_bundle(peer_bundle, sender_ip=ip)
                            p_dig_resp = str(peer_bundle.get("digest") or addr_to_digest.get(target, ""))
                            new_my_dig = self._compute_account_states_digest() if cnt > 0 else my_digest
                            with self._lock:
                                self._peer_synced_pairs[target] = (new_my_dig, p_dig_resp)
                            return cnt
            except Exception:
                return 0
            return 0

        with ThreadPoolExecutor(max_workers=max(1, min(6, len(pending_targets)))) as ex:
            for c in ex.map(_exchange, pending_targets):
                total_updated += int(c or 0)
        return total_updated

    def notify_account_state_changed(self, async_broadcast: bool = True) -> None:
        """Notify LAN/VLAN peers promptly when verification, unblock, or quota state changes."""
        with self._lock:
            if not (self._enabled and self._state_sync_enabled):
                return
            self._peer_synced_pairs.clear()
        if async_broadcast:
            def _push():
                try:
                    self.sync_account_states_with_peers(force=True, timeout_sec=1.2)
                except Exception:
                    pass
            threading.Thread(target=_push, daemon=True, name="fleet-acct-sync").start()
        else:
            self.sync_account_states_with_peers(force=True, timeout_sec=1.2)

    def start_background_beacon(
        self,
        active_email_fn: Optional[Callable[[], str]] = None,
        pool_emails_fn: Optional[Callable[[], Iterable[str]]] = None,
        bind_host: str = "0.0.0.0",
        export_account_states_fn: Optional[Callable[[], Dict[str, Dict[str, Any]]]] = None,
        apply_account_states_fn: Optional[Callable[[Dict[str, Dict[str, Any]]], int]] = None,
        state_sync_enabled: Optional[bool] = None,
        show_badges_enabled: Optional[bool] = None,
        anti_collision_enabled: Optional[bool] = None,
    ) -> bool:
        """Start LAN/VLAN-only UDP discovery + HTTP star-relay beacon."""
        if active_email_fn is not None:
            self._active_email_fn = active_email_fn
        if pool_emails_fn is not None:
            self._pool_emails_fn = pool_emails_fn
        if export_account_states_fn is not None:
            self._export_account_states_fn = export_account_states_fn
        if apply_account_states_fn is not None:
            self._apply_account_states_fn = apply_account_states_fn
        if state_sync_enabled is not None:
            self._state_sync_enabled = bool(state_sync_enabled)
        if show_badges_enabled is not None:
            self._show_badges_enabled = bool(show_badges_enabled)
        if anti_collision_enabled is not None:
            self._anti_collision_enabled = bool(anti_collision_enabled)

        already_started = False
        with self._lock:
            self._enabled = True
            if self._started:
                already_started = True
            else:
                self._started = True
                self._stop_event.clear()

        if already_started:
            self.persist_fleet_state()
            return True

        guard = self

        class _FleetHandler(BaseHTTPRequestHandler):
            timeout = 10.0

            def log_message(self, format: str, *args: Any) -> None:
                return

            def _check_acl(self) -> bool:
                cip = self.client_address[0] if self.client_address else ""
                if not is_allowed_lan_or_vlan_ip(cip):
                    self.send_response(403)
                    self.end_headers()
                    return False
                return True

            def do_GET(self) -> None:
                if not self._check_acl():
                    return
                route = self.path.split("?", 1)[0]
                if route == "/peer-lease":
                    body = json.dumps(guard.get_self_payload(), ensure_ascii=False).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if route == "/peer-account-sync":
                    body = json.dumps(guard.build_account_sync_bundle(), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(404)
                self.end_headers()

            def do_POST(self) -> None:
                if not self._check_acl():
                    return
                route = self.path.split("?", 1)[0]
                if route == "/peer-heartbeat":
                    cip = self.client_address[0] if self.client_address else ""
                    try:
                        clen = min(16384, max(0, int(self.headers.get("Content-Length", "0"))))
                        raw = self.rfile.read(clen).decode("utf-8", errors="ignore")
                        if raw.strip().startswith("{"):
                            guard.ingest_peer_record(json.loads(raw), sender_ip=cip)
                    except Exception:
                        pass
                    body = json.dumps(guard.get_self_payload(), ensure_ascii=False).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if route == "/peer-account-sync":
                    cip = self.client_address[0] if self.client_address else ""
                    try:
                        clen = min(4 * 1024 * 1024, max(0, int(self.headers.get("Content-Length", "0"))))
                        raw = self.rfile.read(clen).decode("utf-8", errors="ignore")
                        if raw.strip().startswith("{"):
                            guard.ingest_account_sync_bundle(json.loads(raw), sender_ip=cip)
                    except Exception:
                        pass
                    body = json.dumps(guard.build_account_sync_bundle(), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(404)
                self.end_headers()

        class _ReusableHTTPServer(ThreadingHTTPServer):
            allow_reuse_address = True
            daemon_threads = True

        try:
            self._http_server = _ReusableHTTPServer((bind_host, self.port), _FleetHandler)
            self.port = int(self._http_server.server_address[1])
            self._http_thread = threading.Thread(
                target=self._http_server.serve_forever, daemon=True, name="FleetHttpBeacon"
            )
            self._http_thread.start()
        except Exception as e:
            logger.warning(f"Fleet HTTP beacon bind failed on port {self.port}: {e}")
            with self._lock:
                srv = self._http_server
                self._http_server = None
                self._http_thread = None
                self._started = False
                self._enabled = False
            if srv is not None:
                try:
                    srv.server_close()
                except Exception:
                    pass
            return False

        # Start LAN UDP discovery listener
        if self.enable_udp_broadcast and self.port > 0:
            try:
                usock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                usock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                if hasattr(socket, "SO_REUSEPORT"):
                    try:
                        usock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                    except Exception:
                        pass
                usock.bind(("", self.port))
                usock.settimeout(1.0)
                self._udp_sock = usock

                def _udp_listen() -> None:
                    while not self._stop_event.is_set():
                        try:
                            data, addr = usock.recvfrom(4096)
                            sender_ip = addr[0]
                            if not data.startswith(UDP_MAGIC) or not is_allowed_lan_or_vlan_ip(sender_ip):
                                continue
                            rec = json.loads(data[len(UDP_MAGIC):].decode("utf-8", errors="ignore"))
                            puid = str(rec.get("node_uid") or "")
                            if not puid or puid == self.node_uid:
                                continue
                            self.ingest_peer_record(rec, sender_ip=sender_ip)
                            # Reply directly to sender port so stateful firewalls receive our lease too
                            reply = UDP_MAGIC + json.dumps(self.get_self_payload(), separators=(",", ":")).encode("utf-8")
                            if len(reply) <= 1400:
                                usock.sendto(reply, addr)
                        except socket.timeout:
                            continue
                        except OSError:
                            break
                        except Exception:
                            continue

                self._udp_thread = threading.Thread(
                    target=_udp_listen, daemon=True, name="FleetUdpDiscovery"
                )
                self._udp_thread.start()
            except Exception as e:
                logger.debug(f"Fleet UDP listener bind skipped on port {self.port}: {e}")

        logger.info(
            f"🛡️ [多机防撞号] 已启动局域网/虚拟局域网同步信标 (端口={self.port}, 槽位={self.preferred_slot}, 仅内网指纹传输)"
        )

        def _hb_loop() -> None:
            if self._stop_event.wait(0.35):
                return
            try:
                self._send_udp_announce()
                self.push_heartbeat_to_peers(timeout_sec=0.6)
                self.pull_peers_now(timeout_sec=0.6)
                self.push_heartbeat_to_peers(timeout_sec=0.6)
                self.sync_account_states_with_peers(force=False, timeout_sec=1.2)
                self.persist_fleet_state()
            except Exception:
                pass
            while not self._stop_event.wait(8.0):
                try:
                    self._send_udp_announce()
                    self.push_heartbeat_to_peers(timeout_sec=0.6)
                    self.pull_peers_now(timeout_sec=0.6)
                    self.sync_account_states_with_peers(force=False, timeout_sec=1.2)
                    self.persist_fleet_state()
                except Exception:
                    pass

        self._hb_thread = threading.Thread(target=_hb_loop, daemon=True, name="FleetHeartbeat")
        self._hb_thread.start()
        return True

    def stop(self) -> None:
        self._stop_event.set()
        with self._lock:
            self._enabled = False
            self._started = False
            self._peers_cache.clear()
            self._discovered_addrs.clear()
            srv = self._http_server
            self._http_server = None
            usock = self._udp_sock
            self._udp_sock = None
            threads = [self._http_thread, self._udp_thread, self._hb_thread]
            self._http_thread = None
            self._udp_thread = None
            self._hb_thread = None
        if srv is not None:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass
        if usock is not None:
            try:
                usock.close()
            except Exception:
                pass
        cur_thread = threading.current_thread()
        for t in threads:
            if t is not None and t is not cur_thread and t.is_alive():
                try:
                    t.join(timeout=2.0)
                except Exception:
                    pass
        self.persist_fleet_state()


_SINGLETON_LOCK = threading.Lock()
_SINGLETON: Optional[FleetSyncGuard] = None


def get_fleet_sync_guard() -> FleetSyncGuard:
    global _SINGLETON
    with _SINGLETON_LOCK:
        if _SINGLETON is None:
            _SINGLETON = FleetSyncGuard()
        return _SINGLETON
