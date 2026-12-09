#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scripts/render_mock_preview.py
==============================
Reproducible synthetic-data screenshot studio for Antigravity Hub.
Generates 2x Retina Linux Qt6 previews, macOS/Web previews via headless Chrome,
adaptive GitHub hero banners, platform showcase, and 1280x640 OpenGraph card
using 12 fictional example.com accounts in an isolated temporary directory.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ASSETS_DIR = os.path.join(REPO_ROOT, "docs", "assets")
QT_BIN = os.path.join(REPO_ROOT, "build", "antigravity-hub")
BRAND_SVG = os.path.join(REPO_ROOT, "assets", "brand", "antigravity-hub-icon.svg")
BRAND_PNG_256 = os.path.join(REPO_ROOT, "assets", "brand", "icons", "256.png")


def _read_version() -> str:
    version_path = Path(REPO_ROOT) / "VERSION"
    if version_path.is_file():
        ver = version_path.read_text(encoding="utf-8").strip()
        if ver:
            return ver
    return "5.7.0"


def _find_chrome_bin() -> str | None:
    env_bin = os.environ.get("CHROME_BIN", "").strip()
    if env_bin and os.path.isfile(env_bin) and os.access(env_bin, os.X_OK):
        return env_bin
    for name in (
        "google-chrome-stable",
        "google-chrome",
        "chromium",
        "chromium-browser",
    ):
        found = shutil.which(name)
        if found:
            return found
    for candidate in (
        "/usr/bin/google-chrome-stable",
        "/usr/bin/chromium",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ):
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def _find_font(candidates: list[str]) -> str | None:
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


FONT_INTER = _find_font([
    os.path.join(REPO_ROOT, "src", "fonts", "InterVariable.ttf"),
    "/usr/share/fonts/truetype/inter/Inter-Regular.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/SFNS.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
])
FONT_MONO = _find_font([
    "/usr/share/fonts/TTF/JetBrainsMonoNerdFont-Regular.ttf",
    "/usr/share/fonts/TTF/JetBrainsMono-Regular.ttf",
    "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf",
    "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/System/Library/Fonts/Menlo.ttc",
])
FONT_MONO_BOLD = _find_font([
    "/usr/share/fonts/TTF/JetBrainsMonoNerdFont-Bold.ttf",
    "/usr/share/fonts/TTF/JetBrainsMono-Bold.ttf",
    "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/System/Library/Fonts/Menlo.ttc",
]) or FONT_MONO


def _iso_after(base_ts: int, seconds: int) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(base_ts + seconds))


def build_synthetic_accounts(now_ts: int | None = None) -> dict:
    """Build 12 fictional example.com accounts covering all UI states."""
    if now_ts is None:
        now_ts = int(time.time())

    def make_acc(
        idx: int,
        email: str,
        *,
        tier: str = "PRO",
        is_ultra: bool = False,
        has_5h: bool = True,
        claude_disabled: bool = False,
        g_5h: float = 1.0,
        g_5h_off: int | None = 4 * 3600 + 20 * 60,
        g_w: float = 1.0,
        g_w_off: int | None = 6 * 86400 + 20 * 3600,
        c_5h: float = 1.0,
        c_5h_off: int | None = 4 * 3600 + 40 * 60,
        c_w: float = 1.0,
        c_w_off: int | None = 6 * 86400 + 22 * 3600,
        sync_age_sec: int = 45,
    ) -> dict:
        paid_tier = "g1-ultra-tier" if is_ultra else ("g1-pro-tier" if tier == "PRO" else "free-tier")
        return {
            "id": f"demo-acc-{idx:02d}",
            "email": email,
            "name": email.split("@", 1)[0],
            "tier": tier,
            "is_ultra": is_ultra,
            "paid_tier_id": paid_tier,
            "has_5h": has_5h,
            "has_neon": not claude_disabled,
            "claude_disabled": claude_disabled,
            "claude_version": "" if claude_disabled else "5.5",
            "claude_models": [] if claude_disabled else ["claude-opus-5-5-high"],
            "refresh_token": f"1//demo-refresh-{idx:02d}",
            "access_token": f"ya29.demo-access-{idx:02d}",
            "expires_at": now_ts + 3600,
            "last_refreshed_ts": now_ts - sync_age_sec,
            "last_quota_source": "live_api" if idx > 1 else "local_ls",
            "validation_blocked": False,
            "gemini": {
                "quota_5h": g_5h,
                "quota_weekly": g_w,
                "reset_time_5h": "" if g_5h_off is None else _iso_after(now_ts, g_5h_off),
                "reset_time_weekly": "" if g_w_off is None else _iso_after(now_ts, g_w_off),
            },
            "claude": {
                "quota_5h": 0.0 if claude_disabled else c_5h,
                "quota_weekly": 0.0 if claude_disabled else c_w,
                "reset_time_5h": "" if (claude_disabled or c_5h_off is None) else _iso_after(now_ts, c_5h_off),
                "reset_time_weekly": "" if (claude_disabled or c_w_off is None) else _iso_after(now_ts, c_w_off),
            },
        }

    specs = [
        make_acc(1, "alex.dev@example.com", tier="PRO", is_ultra=True,
                 g_5h=0.98, g_5h_off=4 * 3600 + 12 * 60, g_w=0.99, g_w_off=6 * 86400 + 22 * 3600,
                 c_5h=1.00, c_5h_off=4 * 3600 + 40 * 60, c_w=1.00, c_w_off=6 * 86400 + 23 * 3600,
                 sync_age_sec=15),
        make_acc(2, "elena.ops@example.com", tier="PRO", is_ultra=True,
                 g_5h=0.84, g_5h_off=2 * 3600 + 18 * 60, g_w=0.91, g_w_off=5 * 86400 + 14 * 3600,
                 c_5h=0.92, c_5h_off=3 * 3600 + 5 * 60, c_w=0.88, c_w_off=5 * 86400 + 19 * 3600,
                 sync_age_sec=60),
        make_acc(3, "marcus.ai@example.com", tier="PRO", is_ultra=True,
                 g_5h=1.00, g_5h_off=4 * 3600 + 59 * 60, g_w=0.46, g_w_off=3 * 86400 + 8 * 3600,
                 c_5h=0.00, c_5h_off=8 * 60 + 20, c_w=0.32, c_w_off=4 * 86400 + 11 * 3600,
                 sync_age_sec=90),
        make_acc(4, "priya.ml@example.com", tier="PRO",
                 g_5h=0.76, g_5h_off=1 * 3600 + 45 * 60, g_w=0.82, g_w_off=4 * 86400 + 6 * 3600,
                 c_5h=0.64, c_5h_off=2 * 3600 + 12 * 60, c_w=0.71, c_w_off=4 * 86400 + 18 * 3600,
                 sync_age_sec=120),
        make_acc(5, "kenji.sys@example.com", tier="PRO",
                 g_5h=0.42, g_5h_off=3 * 3600 + 25 * 60, g_w=0.65, g_w_off=2 * 86400 + 19 * 3600,
                 c_5h=0.55, c_5h_off=2 * 3600 + 50 * 60, c_w=0.48, c_w_off=3 * 86400 + 4 * 3600,
                 sync_age_sec=180),
        make_acc(6, "sara.eng@example.com", tier="PRO",
                 g_5h=0.18, g_5h_off=8 * 60 + 15, g_w=0.52, g_w_off=3 * 86400 + 21 * 3600,
                 c_5h=1.00, c_5h_off=4 * 3600 + 59 * 60, c_w=0.94, c_w_off=6 * 86400 + 12 * 3600,
                 sync_age_sec=40),
        make_acc(7, "liam.gpu@example.com", tier="PRO",
                 g_5h=0.00, g_5h_off=None, g_w=0.00, g_w_off=2 * 86400 + 10 * 3600,
                 c_5h=1.00, c_5h_off=3 * 3600 + 40 * 60, c_w=0.85, c_w_off=5 * 86400 + 2 * 3600,
                 sync_age_sec=210),
        make_acc(8, "nina.lab@example.com", tier="PRO",
                 g_5h=0.91, g_5h_off=3 * 3600 + 30 * 60, g_w=0.77, g_w_off=4 * 86400 + 9 * 3600,
                 c_5h=0.28, c_5h_off=1 * 3600 + 14 * 60, c_w=0.44, c_w_off=3 * 86400 + 15 * 3600,
                 sync_age_sec=75),
        make_acc(9, "omar.net@example.com", tier="PRO",
                 g_5h=1.00, g_5h_off=4 * 3600 + 59 * 60, g_w=1.00, g_w_off=6 * 86400 + 23 * 3600,
                 c_5h=1.00, c_5h_off=4 * 3600 + 59 * 60, c_w=1.00, c_w_off=6 * 86400 + 23 * 3600,
                 sync_age_sec=30),
        make_acc(10, "chloe.ux@example.com", tier="PRO",
                 g_5h=0.67, g_5h_off=1 * 3600 + 55 * 60, g_w=0.73, g_w_off=5 * 86400 + 1 * 3600,
                 c_5h=0.00, c_5h_off=None, c_w=0.00, c_w_off=1 * 86400 + 16 * 3600,
                 sync_age_sec=300),
        make_acc(11, "dev.free@example.com", tier="FREE", has_5h=True, claude_disabled=True,
                 g_5h=0.88, g_5h_off=3 * 3600 + 12 * 60, g_w=0.60, g_w_off=4 * 86400 + 14 * 3600,
                 sync_age_sec=110),
        make_acc(12, "guest.lab@example.com", tier="FREE", has_5h=False, claude_disabled=True,
                 g_5h=0.00, g_5h_off=None, g_w=0.95, g_w_off=5 * 86400 + 18 * 3600,
                 sync_age_sec=140),
    ]

    return {
        "active_email": "alex.dev@example.com",
        "account_order": [acc["email"] for acc in specs],
        "accounts": {acc["email"]: acc for acc in specs},
    }


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_for_server(port: int, timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    url = f"http://127.0.0.1:{port}/api/health"
    fallback_url = f"http://127.0.0.1:{port}/api/status"
    while time.time() < deadline:
        for probe in (url, fallback_url):
            try:
                with urllib.request.urlopen(probe, timeout=1.0) as resp:
                    if resp.status == 200:
                        return
            except Exception:
                continue
        time.sleep(0.15)
    raise RuntimeError(f"Ephemeral hub server on port {port} did not become ready in {timeout}s")


def _load_font(path: str | None, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if path:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            pass
    return ImageFont.load_default()


def _load_brand_icon(size: int) -> Image.Image:
    """Render the unified brand icon from assets/brand/antigravity-hub-icon.svg or 256.png."""
    rsvg = shutil.which("rsvg-convert")
    if rsvg and os.path.isfile(BRAND_SVG):
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp_path = tmp.name
        try:
            subprocess.run(
                [rsvg, "-w", str(size), "-h", str(size), BRAND_SVG, "-o", tmp_path],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            with Image.open(tmp_path) as im:
                return im.convert("RGBA")
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)

    if os.path.isfile(BRAND_PNG_256):
        with Image.open(BRAND_PNG_256) as im:
            return im.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)

    # Geometric A + emerald diamond vector fallback (matches assets/brand/antigravity-hub-icon.svg)
    icon = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(icon)
    pad = round(size * 32 / 512)
    radius = round(size * 104 / 512)
    d.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=radius,
        fill=(15, 30, 25, 255),
        outline=(42, 74, 62, 255),
        width=max(2, round(size * 6 / 512)),
    )
    # Sharp geometric A scaled into icon interior
    s = size / 24.0
    a_poly = [
        (12.0 * s, 3.8 * s),
        (19.6 * s, 19.2 * s),
        (16.6 * s, 19.2 * s),
        (12.0 * s, 9.8 * s),
        (7.4 * s, 19.2 * s),
        (4.4 * s, 19.2 * s),
    ]
    diamond = [
        (12.0 * s, 14.0 * s),
        (14.2 * s, 16.4 * s),
        (12.0 * s, 18.8 * s),
        (9.8 * s, 16.4 * s),
    ]
    d.polygon(a_poly, fill=(236, 242, 238, 255))
    d.polygon(diamond, fill=(139, 203, 177, 255))
    return icon


def _add_card_shadow(
    canvas: Image.Image,
    card: Image.Image,
    pos: tuple[int, int],
    *,
    shadow_alpha: int = 110,
    blur_radius: int = 22,
    offset: tuple[int, int] = (0, 14),
    border_color: tuple[int, int, int, int] = (255, 255, 255, 28),
) -> None:
    """Composite a UI screenshot with soft layered elevation shadow and crisp 1px border."""
    x, y = pos
    w, h = card.size
    shadow_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(shadow_layer)
    draw.rectangle(
        [x + offset[0], y + offset[1], x + w + offset[0], y + h + offset[1]],
        fill=(4, 10, 8, shadow_alpha),
    )
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(blur_radius))
    canvas.alpha_composite(shadow_layer)

    framed = card.convert("RGBA")
    fdraw = ImageDraw.Draw(framed)
    fdraw.rectangle([0, 0, w - 1, h - 1], outline=border_color, width=2)
    canvas.alpha_composite(framed, dest=(x, y))


def _resize_to_width(img: Image.Image, target_w: int) -> Image.Image:
    ratio = target_w / img.width
    return img.resize((target_w, round(img.height * ratio)), Image.Resampling.LANCZOS)


def generate_hero_banner(
    left_path: str,
    right_path: str,
    out_path: str,
    *,
    bg_rgb: tuple[int, int, int],
    shadow_alpha: int,
    border_left: tuple[int, int, int, int],
    border_right: tuple[int, int, int, int],
) -> None:
    left_img = _resize_to_width(Image.open(left_path), 740)
    right_img = _resize_to_width(Image.open(right_path), 740)

    pad_x = 56
    pad_y = 48
    gap = 44
    total_w = pad_x * 2 + left_img.width + gap + right_img.width
    total_h = pad_y * 2 + max(left_img.height, right_img.height)

    canvas = Image.new("RGBA", (total_w, total_h), (*bg_rgb, 255))
    _add_card_shadow(
        canvas,
        left_img,
        (pad_x, pad_y),
        shadow_alpha=shadow_alpha,
        blur_radius=24,
        offset=(0, 14),
        border_color=border_left,
    )
    _add_card_shadow(
        canvas,
        right_img,
        (pad_x + left_img.width + gap, pad_y),
        shadow_alpha=shadow_alpha,
        blur_radius=24,
        offset=(0, 14),
        border_color=border_right,
    )
    canvas.convert("RGB").save(out_path, "PNG", optimize=True)


def generate_platform_showcase(qt_path: str, web_path: str, out_path: str) -> None:
    qt_img = _resize_to_width(Image.open(qt_path), 740)
    web_img = _resize_to_width(Image.open(web_path), 740)

    pad_x = 56
    top_label_h = 72
    pad_bottom = 52
    gap = 44
    total_w = pad_x * 2 + qt_img.width + gap + web_img.width
    total_h = top_label_h + max(qt_img.height, web_img.height) + pad_bottom

    canvas = Image.new("RGBA", (total_w, total_h), (13, 17, 23, 255))
    draw = ImageDraw.Draw(canvas)
    font_lbl = _load_font(FONT_MONO_BOLD, 24)
    font_sub = _load_font(FONT_INTER, 20)

    # Left label
    lx = pad_x
    draw.rectangle([lx, 26, lx + 6, 52], fill=(139, 203, 177, 255))
    draw.text((lx + 18, 25), "LINUX", fill=(139, 203, 177, 255), font=font_lbl)
    draw.text((lx + 110, 27), "Qt6 QML Native (Omarchy)", fill=(224, 234, 229, 255), font=font_sub)

    # Right label
    rx = pad_x + qt_img.width + gap
    draw.rectangle([rx, 26, rx + 6, 52], fill=(219, 188, 127, 255))
    draw.text((rx + 18, 25), "MACOS", fill=(219, 188, 127, 255), font=font_lbl)
    draw.text((rx + 110, 27), "WKWebView Native Shell", fill=(224, 234, 229, 255), font=font_sub)

    _add_card_shadow(
        canvas,
        qt_img,
        (lx, top_label_h),
        shadow_alpha=135,
        blur_radius=24,
        offset=(0, 14),
        border_color=(139, 203, 177, 56),
    )
    _add_card_shadow(
        canvas,
        web_img,
        (rx, top_label_h),
        shadow_alpha=135,
        blur_radius=24,
        offset=(0, 14),
        border_color=(219, 188, 127, 56),
    )
    canvas.convert("RGB").save(out_path, "PNG", optimize=True)


def generate_social_preview(preview_dark_path: str, out_path: str) -> None:
    """Create 1280x640 GitHub OpenGraph card."""
    w, h = 1280, 640
    version_tag = f"v{_read_version()}"
    canvas = Image.new("RGBA", (w, h), (14, 26, 22, 255))
    draw = ImageDraw.Draw(canvas)

    # Subtle architectural grid (pre-blended onto dark ink-pine canvas)
    grid_col = (22, 39, 33, 255)
    for gx in range(0, w, 40):
        draw.line([(gx, 0), (gx, h)], fill=grid_col, width=1)
    for gy in range(0, h, 40):
        draw.line([(0, gy), (w, gy)], fill=grid_col, width=1)

    # Outer accent hairline
    draw.rectangle([0, 0, w - 1, h - 1], outline=(48, 76, 66, 255), width=2)
    draw.rectangle([0, 0, 8, h], fill=(139, 203, 177, 255))

    # Unified brand icon rendered from assets/brand/antigravity-hub-icon.svg
    brand_icon = _load_brand_icon(72)
    canvas.alpha_composite(brand_icon, dest=(66, 112))

    font_title = _load_font(FONT_INTER, 52)
    font_sub = _load_font(FONT_INTER, 24)
    font_pill = _load_font(FONT_MONO_BOLD, 16)
    font_ver = _load_font(FONT_MONO_BOLD, 18)

    draw.text((152, 120), "Antigravity Hub", fill=(240, 250, 244, 255), font=font_title)

    # Dynamic version pill
    ver_bbox = draw.textbbox((0, 0), version_tag, font=font_ver)
    ver_w = (ver_bbox[2] - ver_bbox[0]) + 24
    draw.rectangle([72, 204, 72 + ver_w, 234], fill=(22, 41, 34, 255), outline=(139, 203, 177, 110), width=1)
    draw.text((84, 209), version_tag, fill=(167, 223, 197, 255), font=font_ver)
    draw.text((72 + ver_w + 16, 207), "MIT Open Source  |  macOS & Linux", fill=(145, 173, 159, 255), font=font_ver)

    # Subtitle
    draw.text(
        (72, 266),
        "Zero-Proxy Multi-Account & Quota Hub",
        fill=(223, 237, 229, 255),
        font=font_sub,
    )
    draw.text(
        (72, 302),
        "for Google Antigravity IDE",
        fill=(190, 214, 201, 255),
        font=font_sub,
    )

    # Feature pills
    pills = [
        "5H + Weekly Telemetry",
        "Zero-Proxy Keychain Swap",
        "LAN Multi-Device Sync",
        "Qt6 & WKWebView Native",
    ]
    px_cur, py_cur = 72, 376
    for idx, text in enumerate(pills):
        bbox = draw.textbbox((0, 0), text, font=font_pill)
        pw = (bbox[2] - bbox[0]) + 28
        ph = 36
        if idx == 2:
            px_cur = 72
            py_cur += 48
        draw.rectangle([px_cur, py_cur, px_cur + pw, py_cur + ph], fill=(20, 38, 32, 255), outline=(100, 136, 123, 140), width=1)
        draw.text((px_cur + 14, py_cur + 9), text, fill=(223, 237, 229, 255), font=font_pill)
        px_cur += pw + 14

    # Framed preview on right
    card = _resize_to_width(Image.open(preview_dark_path), 490)
    _add_card_shadow(
        canvas,
        card,
        (724, 42),
        shadow_alpha=160,
        blur_radius=26,
        offset=(0, 14),
        border_color=(139, 203, 177, 80),
    )
    canvas.convert("RGB").save(out_path, "PNG", optimize=True)


def run_studio(skip_capture: bool = False) -> None:
    os.makedirs(ASSETS_DIR, exist_ok=True)
    if not skip_capture:
        if not os.path.exists(QT_BIN):
            raise FileNotFoundError(f"Missing Qt binary at {QT_BIN}; run ./bin/build first.")
        chrome_bin = _find_chrome_bin()
        if not chrome_bin:
            raise FileNotFoundError("Missing Chrome/Chromium binary; install chromium or set CHROME_BIN.")
    else:
        chrome_bin = None

    tmp_root = tempfile.mkdtemp(prefix="agy_studio_")
    server_proc = None
    try:
        data_dir = os.path.join(tmp_root, "data")
        os.makedirs(data_dir, exist_ok=True)
        payload = build_synthetic_accounts()
        for target in (
            os.path.join(tmp_root, "accounts_hub.json"),
            os.path.join(data_dir, "accounts_hub.json"),
        ):
            with open(target, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)

        settings = {
            "theme_mode": "dark",
            "language": "en",
            "account_mask": False,
            "rotation_mode": "pro_only",
            "rotation_strategy": "balanced",
            "quota_stale_refresh_sec": 7200,
            "auto_verify_expired": True,
            "background_usage_polling": False,
            "hourly_warmup": True,
            "fleet_sync_enabled": True,
            "fleet_device_slot": 1,
        }
        with open(os.path.join(data_dir, "hub_settings.json"), "w", encoding="utf-8") as fh:
            json.dump(settings, fh, ensure_ascii=False, indent=2)

        port = _find_free_port()
        srv_env = os.environ.copy()
        srv_env["HOME"] = tmp_root
        srv_env["ANTIGRAVITY_HUB_DIR"] = tmp_root
        srv_code = (
            "import os, sys; "
            f"sys.path.insert(0, {REPO_ROOT!r}); "
            "import hub.server as s; "
            "from http.server import ThreadingHTTPServer; "
            "s.ENGINE.sync_from_local_language_server = lambda *a, **kw: False; "
            "s.ENGINE.auto_ingest_system_account = lambda *a, **kw: None; "
            f"ThreadingHTTPServer(('127.0.0.1', {port}), s.HubHTTPRequestHandler).serve_forever()"
        )
        server_proc = subprocess.Popen(
            [sys.executable, "-c", srv_code],
            cwd=REPO_ROOT,
            env=srv_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        _wait_for_server(port)
        base_url = f"http://127.0.0.1:{port}"

        if not skip_capture and chrome_bin is not None:
            qt_env = os.environ.copy()
            qt_env["HOME"] = tmp_root
            qt_env["ANTIGRAVITY_HUB_DIR"] = tmp_root
            qt_env["ANTIGRAVITY_HUB_BASE_URL"] = base_url
            qt_env["QT_QPA_PLATFORM"] = "offscreen"
            qt_env["QT_SCALE_FACTOR"] = "2"

            preview_dark_tmp = os.path.join(tmp_root, "preview-dark.png")
            preview_light_tmp = os.path.join(tmp_root, "preview-light.png")
            qt_jobs = [
                (preview_dark_tmp, ["--theme", "dark", "--lang", "en"], False),
                (preview_light_tmp, ["--theme", "light", "--lang", "zh-CN"], False),
                (os.path.join(ASSETS_DIR, "preview-masked.png"), ["--theme", "dark", "--lang", "en", "--masked"], True),
                (os.path.join(ASSETS_DIR, "preview-settings.png"), ["--theme", "dark", "--lang", "en", "--dialog", "settings", "--height", "740"], False),
                (os.path.join(ASSETS_DIR, "preview-add-account.png"), ["--theme", "dark", "--lang", "en", "--dialog", "add"], False),
                (os.path.join(ASSETS_DIR, "preview-help.png"), ["--theme", "dark", "--lang", "en", "--dialog", "help"], False),
            ]
            settings_path = os.path.join(data_dir, "hub_settings.json")
            for out_file, extra_args, mask_on in qt_jobs:
                settings["account_mask"] = mask_on
                settings["theme_mode"] = "light" if ("--theme" in extra_args and "light" in extra_args) else "dark"
                settings["language"] = "zh-CN" if ("--lang" in extra_args and "zh-CN" in extra_args) else "en"
                with open(settings_path, "w", encoding="utf-8") as fh:
                    json.dump(settings, fh, ensure_ascii=False, indent=2)
                cmd = [QT_BIN, "--screenshot", out_file] + extra_args
                subprocess.run(cmd, env=qt_env, check=True, timeout=25)
                print(f"Captured Qt6: {out_file}")

            web_dark_tmp = os.path.join(tmp_root, "web_dark.png")
            chrome_home = os.path.join(tmp_root, "chrome_home")
            os.makedirs(chrome_home, exist_ok=True)
            chrome_env = os.environ.copy()
            chrome_env["HOME"] = chrome_home
            chrome_proc = subprocess.Popen(
                [
                    chrome_bin,
                    "--headless=old",
                    "--disable-gpu",
                    "--no-sandbox",
                    "--password-store=basic",
                    "--remote-debugging-port=0",
                    f"--user-data-dir={chrome_home}",
                    "--window-size=544,614",
                    "--force-device-scale-factor=2",
                    f"--screenshot={web_dark_tmp}",
                    f"{base_url}/?theme=dark&lang=en&refresh=0",
                ],
                env=chrome_env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                deadline = time.time() + 15.0
                last_sz = -1
                while time.time() < deadline:
                    if os.path.exists(web_dark_tmp):
                        sz = os.path.getsize(web_dark_tmp)
                        if sz > 10000 and sz == last_sz:
                            break
                        last_sz = sz
                    if chrome_proc.poll() is not None:
                        break
                    time.sleep(0.25)
                if not os.path.exists(web_dark_tmp) or os.path.getsize(web_dark_tmp) <= 10000:
                    raise RuntimeError("Headless Chrome failed to write web_dark.png")
            finally:
                if chrome_proc.poll() is None:
                    chrome_proc.terminate()
                    try:
                        chrome_proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        chrome_proc.kill()
            print(f"Captured Web: {web_dark_tmp}")

            generate_platform_showcase(
                preview_dark_tmp,
                web_dark_tmp,
                os.path.join(ASSETS_DIR, "showcase-platforms.png"),
            )
            generate_hero_banner(
                preview_dark_tmp,
                preview_light_tmp,
                os.path.join(ASSETS_DIR, "hero-dark.png"),
                bg_rgb=(13, 17, 23),
                shadow_alpha=140,
                border_left=(139, 203, 177, 50),
                border_right=(255, 255, 255, 36),
            )
            generate_hero_banner(
                preview_light_tmp,
                preview_dark_tmp,
                os.path.join(ASSETS_DIR, "hero-light.png"),
                bg_rgb=(246, 248, 250),
                shadow_alpha=55,
                border_left=(27, 77, 62, 42),
                border_right=(15, 23, 42, 40),
            )
            generate_social_preview(
                preview_dark_tmp,
                os.path.join(ASSETS_DIR, "social-preview.png"),
            )
            print("Generated showcase-platforms.png, hero-dark.png, hero-light.png, social-preview.png")
    finally:
        if server_proc is not None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                server_proc.kill()
        shutil.rmtree(tmp_root, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render Antigravity Hub synthetic 2x Retina screenshots")
    parser.add_argument("--skip-capture", action="store_true", help="Only verify fixture generation")
    args = parser.parse_args()
    run_studio(skip_capture=args.skip_capture)


if __name__ == "__main__":
    main()
