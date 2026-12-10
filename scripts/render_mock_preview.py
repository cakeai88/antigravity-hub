#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scripts/render_mock_preview.py
==============================
Reproducible flagship visual studio for Antigravity Hub.
Captures 2x Retina synthetic screenshots (12 fictional example.com accounts with
active multi-device badges) and renders looping EN/ZH cinema Demo GIFs,
Dark/Light 3-panel feature strips, and the 1280x640 GitHub social preview card.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ASSETS_DIR = os.path.join(REPO_ROOT, "docs", "assets")
APP_BIN = os.path.join(REPO_ROOT, "build", "antigravity-hub")
BRAND_SVG = os.path.join(REPO_ROOT, "assets", "brand", "antigravity-hub-icon.svg")
BRAND_PNG_256 = os.path.join(REPO_ROOT, "assets", "brand", "icons", "256.png")

# Measured 2x Retina geometry (1088x1220 main window, 1088x1480 settings capture)
ROW2_SWITCH_UV = (1016.0 / 1088.0, 343.0 / 1220.0)
SETTINGS_MODAL_CROP = (76, 97, 1012, 1383)
SETTINGS_SYNC_ROW_REL = (32, 864, 904, 964)


def _read_version() -> str:
    version_path = Path(REPO_ROOT) / "VERSION"
    if version_path.is_file():
        ver = version_path.read_text(encoding="utf-8").strip()
        if ver:
            return ver
    return "5.7.10"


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
FONT_CJK_BOLD = _find_font([
    "/usr/share/fonts/pingFang/pingFang/pingFangSC/PingFangSC-Semibold.otf",
    "/usr/share/fonts/pingFang/pingFang/pingFangSC/PingFangSC-Medium.otf",
    "/usr/share/fonts/pingFang/pingFang/pingFangHK/PingFangHK-Semibold.otf",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Medium.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    FONT_INTER or "",
])
FONT_CJK_REG = _find_font([
    "/usr/share/fonts/pingFang/pingFang/pingFangSC/PingFangSC-Regular.otf",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    FONT_CJK_BOLD or "",
    FONT_INTER or "",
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


def _iso_after(seconds: int) -> str:
    ts = int(time.time()) + seconds
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def build_synthetic_accounts(active_email: str = "alex.dev@example.com") -> dict:
    """Build 12 realistic fictional accounts across 20x ULTRA, PRO, and FREE tiers."""
    now = int(time.time())
    specs = [
        ("alex.dev@example.com", "alex.dev", "PAID_PRO", True, True, True, 0.98, 4 * 3600 + 12 * 60, 0.99, 6 * 86400 + 21 * 3600, 1.00, 4 * 3600 + 40 * 60, 1.00, 6 * 86400 + 22 * 3600),
        ("elena.ops@example.com", "elena.ops", "PAID_PRO", True, True, True, 0.84, 2 * 3600 + 18 * 60, 0.91, 5 * 86400 + 13 * 3600, 0.92, 3 * 3600 + 5 * 60, 0.88, 5 * 86400 + 18 * 3600),
        ("marcus.ai@example.com", "marcus.ai", "PAID_PRO", True, True, True, 1.00, 4 * 3600 + 59 * 60, 0.46, 3 * 86400 + 7 * 3600, 0.00, 9 * 60, 0.32, 4 * 86400 + 10 * 3600),
        ("priya.ml@example.com", "priya.ml", "PAID_PRO", False, True, True, 0.76, 1 * 3600 + 45 * 60, 0.82, 4 * 86400 + 5 * 3600, 0.64, 2 * 3600 + 12 * 60, 0.71, 4 * 86400 + 17 * 3600),
        ("kenji.sys@example.com", "kenji.sys", "PAID_PRO", False, True, True, 0.42, 3 * 3600 + 25 * 60, 0.65, 2 * 86400 + 18 * 3600, 0.55, 2 * 3600 + 50 * 60, 0.48, 3 * 86400 + 3 * 3600),
        ("sara.eng@example.com", "sara.eng", "PAID_PRO", False, True, True, 0.18, 9 * 60, 0.52, 3 * 86400 + 20 * 3600, 1.00, 4 * 3600 + 59 * 60, 0.94, 6 * 86400 + 11 * 3600),
        ("liam.gpu@example.com", "liam.gpu", "PAID_PRO", False, True, True, 0.00, 0, 0.00, 2 * 86400 + 9 * 3600, 1.00, 3 * 3600 + 40 * 60, 0.85, 5 * 86400 + 1 * 3600),
        ("nina.lab@example.com", "nina.lab", "PAID_PRO", False, True, True, 0.91, 3 * 3600 + 30 * 60, 0.77, 4 * 86400 + 8 * 3600, 0.28, 1 * 3600 + 14 * 60, 0.44, 3 * 86400 + 14 * 3600),
        ("omar.net@example.com", "omar.net", "PAID_PRO", False, True, True, 1.00, 4 * 3600 + 59 * 60, 1.00, 6 * 86400 + 22 * 3600, 1.00, 4 * 3600 + 59 * 60, 1.00, 6 * 86400 + 22 * 3600),
        ("chloe.ux@example.com", "chloe.ux", "PAID_PRO", False, True, True, 0.67, 1 * 3600 + 55 * 60, 0.73, 5 * 86400 + 0, 0.00, 0, 0.00, 1 * 86400 + 15 * 3600),
        ("dev.free@example.com", "dev.free", "FREE", False, True, False, 0.88, 3 * 3600 + 12 * 60, 0.60, 4 * 86400 + 13 * 3600, 0.00, 0, 0.00, 0),
        ("guest.lab@example.com", "guest.lab", "FREE", False, False, False, 0.95, 0, 0.95, 5 * 86400 + 17 * 3600, 0.00, 0, 0.00, 0),
    ]

    accounts = {}
    order = []
    for idx, (
        email, name, tier, is_ultra, has_5h, has_claude,
        g5, g5_s, gw, gw_s, c5, c5_s, cw, cw_s
    ) in enumerate(specs, start=1):
        order.append(email)
        accounts[email] = {
            "id": str(idx),
            "email": email,
            "name": name,
            "tier": tier,
            "is_ultra": is_ultra,
            "paid_tier_id": "g1-ultra-tier" if is_ultra else ("g1-pro-tier" if tier != "FREE" else "free-tier"),
            "has_5h": has_5h,
            "has_neon": True,
            "has_claude": has_claude,
            "claude_version": "5.5" if has_claude else "",
            "claude_models": ["claude-opus-5-5-high"] if has_claude else [],
            "last_refreshed_ts": now - 15,
            "last_sync_source": "live_api",
            "has_aicode_scope": True,
            "quota_weekly_estimated": False,
            "gemini": {
                "quota_5h": g5,
                "quota_weekly": gw,
                "quota_remaining": g5,
                "reset_time_5h": _iso_after(g5_s) if g5_s > 0 else "",
                "reset_time_weekly": _iso_after(gw_s) if gw_s > 0 else "",
                "reset_time": _iso_after(g5_s) if g5_s > 0 else "",
            },
            "claude": {
                "quota_5h": c5,
                "quota_weekly": cw,
                "quota_remaining": c5,
                "reset_time_5h": _iso_after(c5_s) if c5_s > 0 else "",
                "reset_time_weekly": _iso_after(cw_s) if cw_s > 0 else "",
                "reset_time": _iso_after(c5_s) if c5_s > 0 else "",
            },
        }

    return {
        "active_email": active_email,
        "account_order": order,
        "accounts": accounts,
        "last_pool_sync_ts": now - 15,
    }


def build_synthetic_fleet_state(self_email: str = "alex.dev@example.com") -> dict:
    """Synthetic 3-device LAN sync snapshot so UI shows crisp [1], [2], [3] badges without collisions."""
    return {
        "enabled": True,
        "self_node": "1",
        "online_count": 3,
        "email_nodes": {
            self_email: ["1"],
            "marcus.ai@example.com": ["2"],
            "priya.ml@example.com": ["3"],
        },
        "updated_at": int(time.time()),
    }


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_for_server(port: int, timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    for _ in range(int(timeout / 0.15) + 1):
        for path in ("/api/health", "/api/status"):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=1.0) as resp:
                    if resp.status == 200:
                        return
            except Exception:
                continue
        if time.time() >= deadline:
            break
        time.sleep(0.15)
    raise RuntimeError(f"Ephemeral hub server on port {port} did not become ready in {timeout}s")


def _load_font(path: str | None, size: int, *, weight: int | None = None) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if path:
        try:
            font = ImageFont.truetype(path, size)
            if weight is not None and hasattr(font, "set_variation_by_axes"):
                try:
                    font.set_variation_by_axes([weight])
                except Exception:
                    pass
            return font
        except Exception:
            pass
    return ImageFont.load_default()


def _load_brand_icon(size: int) -> Image.Image:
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
    return Image.new("RGBA", (size, size), (15, 30, 25, 255))


def _ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def _ease_in_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    if t < 0.5:
        return 4.0 * t * t * t
    return 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


def _make_studio_backdrop(
    w: int,
    h: int,
    *,
    dark: bool,
    glow_center: tuple[float, float] = (0.34, 0.48),
    outer_frame: bool = False,
) -> Image.Image:
    """Create a refined architectural grid plus soft radial studio spotlight canvas."""
    bg = (9, 16, 13, 255) if dark else (246, 245, 240, 255)
    canvas = Image.new("RGBA", (w, h), bg)

    # Soft radial emerald spotlight rendered on downsampled buffer for smooth gradients
    gw, gh = max(1, w // 4), max(1, h // 4)
    glow = Image.new("RGBA", (gw, gh), (0, 0, 0, 0))
    gpx = glow.load()
    cx, cy = gw * glow_center[0], gh * glow_center[1]
    rx, ry = gw * 0.48, gh * 0.64
    glow_rgb = (40, 128, 98) if dark else (139, 203, 177)
    max_alpha = 54 if dark else 44
    for y in range(gh):
        dy = (y - cy) / ry
        dy2 = dy * dy
        if dy2 >= 1.0:
            continue
        for x in range(gw):
            dx = (x - cx) / rx
            d2 = dx * dx + dy2
            if d2 < 1.0:
                falloff = (1.0 - d2) ** 2.2
                a = int(max_alpha * falloff)
                if a > 0:
                    gpx[x, y] = (*glow_rgb, a)
    glow = glow.resize((w, h), Image.Resampling.BICUBIC)
    canvas.alpha_composite(glow)

    # Architectural 40px hairline grid
    grid_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grid_layer)
    grid_col = (139, 203, 177, 14) if dark else (27, 77, 62, 15)
    for gx in range(0, w, 40):
        gdraw.line([(gx, 0), (gx, h)], fill=grid_col, width=1)
    for gy in range(0, h, 40):
        gdraw.line([(0, gy), (w, gy)], fill=grid_col, width=1)
    if outer_frame:
        frame_col = (139, 203, 177, 46) if dark else (27, 77, 62, 42)
        gdraw.rectangle([0, 0, w - 1, h - 1], outline=frame_col, width=2)
    canvas.alpha_composite(grid_layer)
    return canvas


def _add_card_shadow(
    canvas: Image.Image,
    card: Image.Image,
    pos: tuple[int, int],
    *,
    dark: bool = True,
    border_color: tuple[int, int, int, int] | None = None,
) -> None:
    x, y = pos
    w, h = card.size

    # Layered realistic elevation shadow (ambient and key shadow)
    for blur, dy, alpha in ((30, 18, 130 if dark else 46), (10, 5, 85 if dark else 28)):
        sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        sd.rectangle([x, y + dy, x + w, y + h + dy], fill=(3, 8, 6, alpha))
        sh = sh.filter(ImageFilter.GaussianBlur(blur))
        canvas.alpha_composite(sh)

    framed = card.convert("RGBA")
    fdraw = ImageDraw.Draw(framed)
    rim = border_color or ((139, 203, 177, 68) if dark else (27, 77, 62, 56))
    fdraw.rectangle([0, 0, w - 1, h - 1], outline=rim, width=2)
    canvas.alpha_composite(framed, dest=(x, y))


def _resize_to_width(img: Image.Image, target_w: int) -> Image.Image:
    ratio = target_w / img.width
    return img.resize((target_w, round(img.height * ratio)), Image.Resampling.LANCZOS)


def _extract_settings_modal(settings_path: str) -> Image.Image:
    """Extract the unclipped Preferences modal panel from a 1088x1480 2x capture."""
    with Image.open(settings_path) as im:
        return im.convert("RGBA").crop(SETTINGS_MODAL_CROP)


def _compose_modal_window(
    base_window: Image.Image,
    modal_crop: Image.Image,
    *,
    dark: bool,
    scale: float = 1.0,
    opacity: float = 1.0,
    highlight_sync_alpha: float = 0.0,
) -> Image.Image:
    """Composite the unclipped Preferences modal centered on a standard 1088x1220 window."""
    w, h = base_window.size
    out = base_window.convert("RGBA")

    # Scrim veil matching native modal backdrop
    scrim_alpha = int((176 if dark else 118) * opacity)
    if scrim_alpha > 0:
        scrim_rgb = (4, 10, 8) if dark else (14, 24, 20)
        scrim = Image.new("RGBA", (w, h), (*scrim_rgb, scrim_alpha))
        out.alpha_composite(scrim)

    if opacity <= 0.01:
        return out

    # Target modal height fits cleanly inside 1220px with 34px breathing room top and bottom
    target_h = max(20, round((h - 68) * scale))
    ratio = target_h / modal_crop.height
    target_w = max(20, round(modal_crop.width * ratio))
    modal_img = modal_crop.resize((target_w, target_h), Image.Resampling.LANCZOS)

    if highlight_sync_alpha > 0.01:
        # Highlight Multi-Device Sync row cleanly using measured modal-relative coordinates
        rx0, ry0, rx1, ry1 = SETTINGS_SYNC_ROW_REL
        hx0 = round(rx0 * ratio)
        hy0 = round(ry0 * ratio)
        hx1 = round(rx1 * ratio)
        hy1 = round(ry1 * ratio)
        hl = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
        hd = ImageDraw.Draw(hl)
        fill_a = int(28 * highlight_sync_alpha)
        stroke_a = int(215 * highlight_sync_alpha)
        hd.rounded_rectangle([hx0, hy0, hx1, hy1], radius=8, fill=(139, 203, 177, fill_a), outline=(139, 203, 177, stroke_a), width=3)
        modal_img.alpha_composite(hl)

    if opacity < 0.999:
        alpha_band = modal_img.getchannel("A").point(lambda v: int(v * opacity))
        modal_img.putalpha(alpha_band)

    mx = (w - target_w) // 2
    my = (h - target_h) // 2

    # Crisp elevation shadow beneath modal
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.rectangle([mx, my + 12, mx + target_w, my + target_h + 12], fill=(2, 6, 4, int(150 * opacity)))
    sh = sh.filter(ImageFilter.GaussianBlur(22))
    out.alpha_composite(sh)
    out.alpha_composite(modal_img, dest=(mx, my))
    return out


def _draw_wrapped(
    draw: ImageDraw.ImageDraw,
    text: str,
    pos: tuple[int, int],
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill: tuple[int, int, int, int],
    max_w: int,
    line_h: int,
    *,
    cjk: bool = False,
) -> int:
    """Draw word-wrapped (or char-wrapped for CJK) text and return final y."""
    x, y = pos
    lines: list[str] = []
    if cjk:
        no_start = set("，。、；：！？）》」】.,;:!?)")
        cur = ""
        for ch in text:
            cand = cur + ch
            bw = draw.textbbox((0, 0), cand, font=font)[2]
            if bw <= max_w or not cur:
                cur = cand
            elif ch in no_start:
                # Avoid leading CJK punctuation on a new line
                if len(cur) > 1:
                    lines.append(cur[:-1])
                    cur = cur[-1] + ch
                else:
                    cur = cand
            else:
                lines.append(cur)
                cur = ch
        if cur:
            lines.append(cur)
    else:
        cur = ""
        for word in text.split():
            cand = f"{cur} {word}".strip()
            bw = draw.textbbox((0, 0), cand, font=font)[2]
            if bw <= max_w or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)

    for line in lines:
        draw.text((x, y), line, fill=fill, font=font)
        y += line_h
    return y


def _draw_aa_dot(
    canvas: Image.Image,
    cx: float,
    cy: float,
    radius: float,
    fill: tuple[int, int, int, int],
) -> None:
    """Composite a 4x supersampled anti-aliased circular dot onto canvas."""
    ss = 4
    pad = 2
    r_int = math.ceil(radius) + pad
    dim = r_int * 2 * ss
    patch = Image.new("RGBA", (dim, dim), (0, 0, 0, 0))
    pd = ImageDraw.Draw(patch)
    c = r_int * ss
    rr = radius * ss
    pd.ellipse([c - rr, c - rr, c + rr, c + rr], fill=fill)
    small = patch.resize((r_int * 2, r_int * 2), Image.Resampling.LANCZOS)
    canvas.alpha_composite(small, dest=(round(cx) - r_int, round(cy) - r_int))


def _render_cursor_sprite(scale: float = 1.0, opacity: float = 1.0) -> tuple[Image.Image, tuple[int, int]]:
    """Render a 4x supersampled crisp vector pointer arrow with soft drop shadow."""
    ss = 4
    base_size = 38
    buf_size = base_size * ss
    # Classic precision pointer polygon with tip at (6, 5)
    pts = [
        (6, 5),
        (6, 27),
        (11.5, 21.8),
        (15.6, 30.2),
        (19.0, 28.6),
        (14.9, 20.2),
        (22.6, 20.2),
    ]
    pts_ss = [(x * ss, y * ss) for x, y in pts]

    # Shadow layer
    sh = Image.new("RGBA", (buf_size, buf_size), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.polygon([(x + 3 * ss, y + 4 * ss) for x, y in pts_ss], fill=(0, 0, 0, 145))
    sh = sh.filter(ImageFilter.GaussianBlur(3 * ss))

    # Crisp arrow fill and dark rim
    fg = Image.new("RGBA", (buf_size, buf_size), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fg)
    fd.polygon(pts_ss, fill=(255, 255, 255, 255))
    # Thick crisp dark outline via joined segments
    outline_pts = pts_ss + [pts_ss[0]]
    fd.line(outline_pts, fill=(9, 17, 14, 255), width=int(2.1 * ss), joint="curve")
    # Re-fill interior cleanly so stroke sits crisply around border
    fd.polygon(pts_ss, fill=(255, 255, 255, 255))
    fd.line(outline_pts, fill=(9, 17, 14, 255), width=int(1.4 * ss), joint="curve")

    combined = Image.alpha_composite(sh, fg)
    out_size = max(12, round(base_size * scale))
    sprite = combined.resize((out_size, out_size), Image.Resampling.LANCZOS)
    if opacity < 0.999:
        a_ch = sprite.getchannel("A").point(lambda v: int(v * opacity))
        sprite.putalpha(a_ch)
    hotspot = (round(6 * scale), round(5 * scale))
    return sprite, hotspot


def _composite_click_ripple(canvas: Image.Image, center: tuple[int, int], progress: float) -> None:
    """Draw a 4x supersampled expanding emerald click ripple centered at target coordinates."""
    if progress <= 0.0 or progress >= 1.0:
        return
    p = _ease_out_cubic(progress)
    radius_max = 36
    patch_r = radius_max + 8
    ss = 4
    dim = patch_r * 2 * ss
    layer = Image.new("RGBA", (dim, dim), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    c = patch_r * ss

    # Outer expanding ring
    r1 = (7 + (radius_max - 7) * p) * ss
    a1 = int(235 * (1.0 - p) ** 1.3)
    w1 = max(2, int((2.6 - 1.2 * p) * ss))
    d.ellipse([c - r1, c - r1, c + r1, c + r1], outline=(139, 203, 177, a1), width=w1)

    # Inner soft emerald burst
    r2 = (4 + 20 * p) * ss
    a2 = int(95 * (1.0 - p) ** 1.8)
    if a2 > 0:
        d.ellipse([c - r2, c - r2, c + r2, c + r2], fill=(139, 203, 177, a2))

    # Secondary crisp inner ring
    r3 = (4 + 24 * p) * ss
    a3 = int(170 * (1.0 - p) ** 1.6)
    if a3 > 0:
        d.ellipse([c - r3, c - r3, c + r3, c + r3], outline=(200, 242, 224, a3), width=max(1, int(1.4 * ss)))

    small = layer.resize((patch_r * 2, patch_r * 2), Image.Resampling.LANCZOS)
    canvas.alpha_composite(small, dest=(center[0] - patch_r, center[1] - patch_r))


def _composite_keycap_hud(
    canvas: Image.Image,
    *,
    center_x: int,
    base_y: int,
    key_char: str,
    label: str,
    is_zh: bool,
    opacity: float,
    press_amount: float,
    rise_offset: float,
) -> None:
    """Draw a tactile floating mechanical keycap HUD pill over the lower app viewport."""
    if opacity <= 0.02:
        return
    f_key = _load_font(FONT_MONO_BOLD, 21)
    f_lbl = _load_font(FONT_CJK_BOLD if is_zh else FONT_INTER, 16, weight=600)

    tmp = Image.new("RGBA", (10, 10))
    td = ImageDraw.Draw(tmp)
    lb = td.textbbox((0, 0), label, font=f_lbl)
    lw = lb[2] - lb[0]
    lh = lb[3] - lb[1]

    pill_h = 56
    key_box = 38
    pad_l = 12
    pad_r = 20
    gap = 14
    pill_w = pad_l + key_box + gap + lw + pad_r

    # Local supersampled buffer for crisp edges and soft shadow
    pad_s = 18
    buf_w = pill_w + pad_s * 2
    buf_h = pill_h + pad_s * 2
    hud = Image.new("RGBA", (buf_w, buf_h), (0, 0, 0, 0))

    # Soft shadow
    sh = Image.new("RGBA", (buf_w, buf_h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.rounded_rectangle([pad_s, pad_s + 5, pad_s + pill_w, pad_s + pill_h + 5], radius=12, fill=(2, 7, 5, 190))
    sh = sh.filter(ImageFilter.GaussianBlur(9))
    hud.alpha_composite(sh)

    d = ImageDraw.Draw(hud)
    # Frosted dark emerald glass body
    rim_col = (139, 203, 177, 235) if press_amount > 0.2 else (139, 203, 177, 155)
    d.rounded_rectangle(
        [pad_s, pad_s, pad_s + pill_w, pad_s + pill_h],
        radius=12,
        fill=(11, 23, 19, 242),
        outline=rim_col,
        width=2,
    )

    # Mechanical raised keycap square
    kx = pad_s + pad_l
    ky = pad_s + (pill_h - key_box) // 2 + round(press_amount * 2)
    key_fill = (139, 203, 177, 255) if press_amount > 0.35 else (24, 48, 39, 255)
    key_txt = (10, 22, 18, 255) if press_amount > 0.35 else (228, 242, 235, 255)
    if press_amount <= 0.35:
        # 3D keycap base lip
        d.rounded_rectangle([kx, ky + 3, kx + key_box, ky + key_box + 3], radius=8, fill=(7, 15, 12, 255))
    d.rounded_rectangle(
        [kx, ky, kx + key_box, ky + key_box],
        radius=8,
        fill=key_fill,
        outline=(139, 203, 177, 220),
        width=1,
    )
    kb = d.textbbox((0, 0), key_char, font=f_key)
    kw, kh = kb[2] - kb[0], kb[3] - kb[1]
    d.text((kx + (key_box - kw) // 2 - kb[0], ky + (key_box - kh) // 2 - kb[1]), key_char, fill=key_txt, font=f_key)

    # Action label
    tx = kx + key_box + gap
    ty = pad_s + (pill_h - lh) // 2 - lb[1]
    d.text((tx, ty), label, fill=(236, 244, 240, 255), font=f_lbl)

    if opacity < 0.999:
        a_ch = hud.getchannel("A").point(lambda v: int(v * opacity))
        hud.putalpha(a_ch)

    dest_x = center_x - buf_w // 2
    dest_y = round(base_y + rise_offset) - buf_h // 2
    canvas.alpha_composite(hud, dest=(dest_x, dest_y))


def _diagonal_theme_wipe(img_from: Image.Image, img_to: Image.Image, progress: float) -> Image.Image:
    """Sleek diagonal curtain wipe with luminous emerald frontier between Dark and Light themes."""
    t = _ease_in_out_cubic(progress)
    if t <= 0.001:
        return img_from.copy()
    if t >= 0.999:
        return img_to.copy()

    w, h = img_from.size
    # Render soft diagonal mask at 1/2 resolution then upsample cleanly
    mw, mh = w // 2, h // 2
    mask = Image.new("L", (mw, mh), 0)
    md = ImageDraw.Draw(mask)
    # Sweep line x + 0.55*y = sweep
    max_s = mw + 0.55 * mh + 24
    s = -12 + max_s * t
    poly = [(-20, -20), (s + 20, -20), (s - 0.55 * (mh + 20), mh + 20), (-20, mh + 20)]
    md.polygon(poly, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(2.5)).resize((w, h), Image.Resampling.BILINEAR)

    blended = Image.composite(img_to, img_from, mask)

    # Luminous emerald-white sweep hairline along the curtain edge
    beam = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bd = ImageDraw.Draw(beam)
    s_full = s * 2.0
    p0 = (s_full, 0)
    p1 = (s_full - 0.55 * h, h)
    bd.line([p0, p1], fill=(139, 203, 177, 170), width=5)
    bd.line([p0, p1], fill=(235, 252, 245, 220), width=2)
    beam = beam.filter(ImageFilter.GaussianBlur(1.2))
    out = blended.convert("RGBA")
    out.alpha_composite(beam)
    return out


def generate_demo_gif(
    *,
    dark_pre_path: str,
    dark_post_path: str,
    dark_masked_path: str,
    light_post_path: str,
    dark_settings_path: str,
    out_gif_path: str,
    lang: str,
    work_dir: str,
) -> dict:
    """Render a 1160x680 looping 5-beat cinema Demo GIF encoded via FFmpeg 2-pass palette."""
    is_zh = lang == "zh"
    version_str = f"v{_read_version()}"
    fps = 15
    w, h = 1160, 680

    # Left stage: crisp app window (570x639, 105% of native 1x size from 2x Retina source)
    card_h = 639
    with Image.open(dark_pre_path) as im0:
        src_w, src_h = im0.size
    card_w = round(card_h * src_w / src_h)  # 570px
    card_x = 26
    card_y = (h - card_h) // 2  # 20px

    # Prepare crisp RGBA app state buffers
    win_pre_2x = Image.open(dark_pre_path).convert("RGBA")
    win_post_2x = Image.open(dark_post_path).convert("RGBA")
    win_mask_2x = Image.open(dark_masked_path).convert("RGBA")
    win_light_2x = Image.open(light_post_path).convert("RGBA")
    settings_modal_2x = _extract_settings_modal(dark_settings_path)

    win_pre = win_pre_2x.resize((card_w, card_h), Image.Resampling.LANCZOS)
    win_post = win_post_2x.resize((card_w, card_h), Image.Resampling.LANCZOS)
    win_mask = win_mask_2x.resize((card_w, card_h), Image.Resampling.LANCZOS)
    win_light = win_light_2x.resize((card_w, card_h), Image.Resampling.LANCZOS)
    win_settings_full = _compose_modal_window(
        win_post_2x, settings_modal_2x, dark=True, scale=1.0, opacity=1.0, highlight_sync_alpha=0.85
    ).resize((card_w, card_h), Image.Resampling.LANCZOS)

    # Exact Row 2 Switch button coordinates on canvas
    btn_x = card_x + round(ROW2_SWITCH_UV[0] * card_w)
    btn_y = card_y + round(ROW2_SWITCH_UV[1] * card_h)

    # Pre-render static dark studio backdrop + shadow frame once for speed and zero background noise
    backdrop_base = _make_studio_backdrop(w, h, dark=True, glow_center=(0.28, 0.50), outer_frame=True)
    # Pre-bake ambient + key shadow behind the fixed app card position
    for blur, dy, alpha in ((28, 16, 138), (10, 5, 92)):
        sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        sd.rectangle([card_x, card_y + dy, card_x + card_w, card_y + card_h + dy], fill=(2, 6, 4, alpha))
        sh = sh.filter(ImageFilter.GaussianBlur(blur))
        backdrop_base.alpha_composite(sh)

    # Brand header baked into static backdrop right column
    rx = card_x + card_w + 34  # 630
    rw = w - rx - 30           # 500
    brand_icon = _load_brand_icon(36)
    backdrop_base.alpha_composite(brand_icon, dest=(rx, 28))
    bdraw = ImageDraw.Draw(backdrop_base)

    f_brand = _load_font(FONT_INTER, 20, weight=600)
    f_ver = _load_font(FONT_MONO_BOLD, 13)
    f_tag = _load_font(FONT_CJK_BOLD if is_zh else FONT_MONO_BOLD, 13)
    f_h1 = _load_font(FONT_CJK_BOLD if is_zh else FONT_INTER, 33 if is_zh else 35, weight=700)
    f_desc = _load_font(FONT_CJK_REG if is_zh else FONT_INTER, 16 if is_zh else 15, weight=400)
    f_ctx = _load_font(FONT_CJK_BOLD if is_zh else FONT_MONO_BOLD, 14)
    f_rail_num = _load_font(FONT_MONO_BOLD, 13)
    f_rail_txt = _load_font(FONT_CJK_BOLD if is_zh else FONT_INTER, 15, weight=600)
    f_rail_reg = _load_font(FONT_CJK_REG if is_zh else FONT_INTER, 15, weight=400)
    f_badge = _load_font(FONT_CJK_BOLD if is_zh else FONT_MONO_BOLD, 12)

    fg_1 = (238, 244, 240, 255)
    fg_2 = (156, 182, 171, 255)
    fg_dim = (102, 126, 117, 255)
    accent = (139, 203, 177, 255)
    accent_bright = (180, 232, 210, 255)
    pill_bg = (18, 36, 30, 255)
    pill_border = (139, 203, 177, 86)

    bdraw.text((rx + 46, 35), "Antigravity Hub", fill=fg_1, font=f_brand)
    vb = bdraw.textbbox((0, 0), version_str, font=f_ver)
    vw = (vb[2] - vb[0]) + 18
    vx = rx + 210
    bdraw.rounded_rectangle([vx, 34, vx + vw, 58], radius=6, fill=pill_bg, outline=pill_border, width=1)
    bdraw.text((vx + 9, 38), version_str, fill=accent, font=f_ver)

    # Subtle separator hairline under brand bar
    bdraw.line([(rx, 78), (rx + rw, 78)], fill=(139, 203, 177, 30), width=1)

    # 5 Beats copy (zero framework/OS jargon, zero em-dashes, zero tilde ranges)
    if is_zh:
        chapters = [
            {
                "frames": 30,
                "tag": "01 / 05  ·  双窗配额遥测",
                "h1": ("5H 与周配额", "同屏实时掌控"),
                "desc": "并行追踪 Gemini 与 Claude 滑动窗口、刷新倒计时及多设备角标，配额状态一目了然。",
                "ctx": "[1] alex.dev   5H 98%   周 99%   3 台在线",
                "rail": "双窗 5H + 周配额遥测",
                "badge": "实时",
                "hud_key": "",
                "hud_lbl": "",
            },
            {
                "frames": 36,
                "tag": "02 / 05  ·  本地瞬时切换",
                "h1": ("点击即切账号", "直写系统钥匙串"),
                "desc": "点击任意就绪账号的「切换」，毫秒直写本地钥匙串，零中转代理、零断档衔接。",
                "ctx_pre": "正在切换第 2 行: elena.ops",
                "ctx": "已切换: elena.ops [1]  ·  零代理直连",
                "rail": "一键本地钥匙串热切",
                "badge": "点击",
                "hud_key": "",
                "hud_lbl": "",
            },
            {
                "frames": 29,
                "tag": "03 / 05  ·  隐私脱敏模式",
                "h1": ("按 M 一键打码", "录屏演示零泄露"),
                "desc": "随时按下快捷键 M，全部账号名毫秒隐藏为 ******，直播、录屏与远程协作安心无忧。",
                "ctx": "快捷键 M  ·  12 个账号已全部脱敏",
                "rail": "一键全局隐私打码",
                "badge": "M",
                "hud_key": "M",
                "hud_lbl": "隐私打码已开启",
            },
            {
                "frames": 29,
                "tag": "04 / 05  ·  自适应双主题",
                "h1": ("深色与浅色纸感", "随心即时切换"),
                "desc": "按 T 即刻在深邃暗色与温润纸感浅色之间流畅切换，亦可自动跟随系统外观。",
                "ctx": "快捷键 T  ·  浅色纸感主题已启用",
                "rail": "深浅双主题瞬时切换",
                "badge": "T",
                "hud_key": "T",
                "hud_lbl": "切换浅色主题",
            },
            {
                "frames": 33,
                "tag": "05 / 05  ·  局域网防撞号",
                "h1": ("多机零配置协同", "彻底告别撞号"),
                "desc": "基于单向 SHA-256 指纹局域网自动避让，无需服务器或云端账号，多台设备各用各号。",
                "ctx": "快捷键 S  ·  多机防撞号已开启 (#1)",
                "rail": "局域网多机零配置协同",
                "badge": "S",
                "hud_key": "S",
                "hud_lbl": "打开偏好设置",
            },
        ]
    else:
        chapters = [
            {
                "frames": 30,
                "tag": "01 / 05  ·  QUOTA TELEMETRY",
                "h1": ("Real-time 5H &", "Weekly quotas"),
                "desc": "Monitor Gemini and Claude windows side by side with reset countdowns and multi-device badges.",
                "ctx": "[1] alex.dev   5H 98%   W 99%   3 devices",
                "rail": "Live 5H & Weekly Quotas",
                "badge": "LIVE",
                "hud_key": "",
                "hud_lbl": "",
            },
            {
                "frames": 36,
                "tag": "02 / 05  ·  INSTANT SWITCH",
                "h1": ("One-click OS", "keychain swap"),
                "desc": "Click Switch on any ready account to update your local keychain immediately. Zero proxy, zero cloud.",
                "ctx_pre": "Clicking Row 2: elena.ops",
                "ctx": "Active: elena.ops [1]  ·  Zero proxy",
                "rail": "One-Click Keychain Swap",
                "badge": "CLICK",
                "hud_key": "",
                "hud_lbl": "",
            },
            {
                "frames": 29,
                "tag": "03 / 05  ·  PRIVACY MASK",
                "h1": ("Hide every email", "with one key"),
                "desc": "Press M anytime to mask every account identifier as ****** before screen sharing or recording.",
                "ctx": "Press M  ·  All 12 accounts masked",
                "rail": "Instant Privacy Mask",
                "badge": "M",
                "hud_key": "M",
                "hud_lbl": "Privacy Mask ON",
            },
            {
                "frames": 29,
                "tag": "04 / 05  ·  ADAPTIVE THEMES",
                "h1": ("Crisp Dark &", "Light themes"),
                "desc": "Toggle between deep studio dark and warm paper light instantly with T, or follow your system.",
                "ctx": "Press T  ·  Light paper theme active",
                "rail": "Dark & Light Themes",
                "badge": "T",
                "hud_key": "T",
                "hud_lbl": "Light Theme",
            },
            {
                "frames": 33,
                "tag": "05 / 05  ·  MULTI-DEVICE SYNC",
                "h1": ("Zero-collision", "LAN sync"),
                "desc": "Coordinate multiple machines automatically with one-way SHA-256 hashes. No server required.",
                "ctx": "Press S  ·  Multi-Device Sync ON (#1)",
                "rail": "Zero-Config LAN Sync",
                "badge": "S",
                "hud_key": "S",
                "hud_lbl": "Preferences",
            },
        ]

    def draw_right_panel(
        frame: Image.Image,
        beat_idx: int,
        beat_progress: float,
        ctx_override: str | None = None,
        ctx_active: bool = False,
    ) -> None:
        ch = chapters[beat_idx]
        d = ImageDraw.Draw(frame)

        # Eyebrow dot + tag
        y = 96
        _draw_aa_dot(frame, rx + 4, y + 8, 4.0, accent)
        d.text((rx + 16, y), ch["tag"], fill=accent, font=f_tag)

        # 2-line bold headline
        y += 30
        d.text((rx, y), ch["h1"][0], fill=fg_1, font=f_h1)
        y += 44 if is_zh else 42
        d.text((rx, y), ch["h1"][1], fill=accent_bright, font=f_h1)

        # Concise outcome description
        y += 52 if is_zh else 50
        _draw_wrapped(d, ch["desc"], (rx, y), f_desc, fg_2, rw, 24 if is_zh else 23, cjk=is_zh)

        # Live context micro-callout pill
        cy = 290
        ch_h = 40
        ctx_text = ctx_override if ctx_override is not None else ch["ctx"]
        ctx_bg = (19, 44, 35, 255) if ctx_active else (15, 28, 24, 255)
        ctx_rim = (139, 203, 177, 175) if ctx_active else (139, 203, 177, 72)
        d.rounded_rectangle([rx, cy, rx + rw, cy + ch_h], radius=8, fill=ctx_bg, outline=ctx_rim, width=1)
        dot_col = accent_bright if ctx_active else (234, 179, 8, 255) if beat_idx == 1 and not ctx_active else accent
        _draw_aa_dot(frame, rx + 18, cy + 20, 4.0, dot_col)
        d.text((rx + 32, cy + (10 if is_zh else 11)), ctx_text, fill=fg_1, font=f_ctx)

        # 5-Step Chapter Rail with smooth animated progress fill
        rail_y0 = 356
        row_h = 52
        row_gap = 8
        for i, item in enumerate(chapters):
            ry = rail_y0 + i * (row_h + row_gap)
            is_cur = i == beat_idx
            is_done = i < beat_idx

            if is_cur:
                d.rounded_rectangle(
                    [rx, ry, rx + rw, ry + row_h],
                    radius=8,
                    fill=(17, 35, 29, 255),
                    outline=(139, 203, 177, 125),
                    width=1,
                )
                # Left accent bar
                d.rectangle([rx, ry + 8, rx + 3, ry + row_h - 10], fill=accent)
                # Bottom cubic-eased progress fill inside active card
                bar_x0 = rx + 10
                bar_x1 = rx + rw - 10
                bar_y = ry + row_h - 6
                d.rounded_rectangle([bar_x0, bar_y, bar_x1, bar_y + 3], radius=1, fill=(28, 52, 44, 255))
                fill_w = max(4, round((bar_x1 - bar_x0) * min(1.0, max(0.0, beat_progress))))
                d.rounded_rectangle([bar_x0, bar_y, bar_x0 + fill_w, bar_y + 3], radius=1, fill=accent)
            else:
                d.rounded_rectangle(
                    [rx, ry, rx + rw, ry + row_h],
                    radius=8,
                    fill=(12, 22, 18, 255),
                    outline=(139, 203, 177, 26),
                    width=1,
                )

            # Chapter number / check indicator
            num_str = f"0{i + 1}"
            if is_cur:
                num_col = accent_bright
            elif is_done:
                num_col = accent
            else:
                num_col = fg_dim
            d.text((rx + 16, ry + 16), num_str, fill=num_col, font=f_rail_num)

            # Chapter title
            lbl_col = fg_1 if is_cur else ((185, 208, 198, 255) if is_done else fg_dim)
            lbl_font = f_rail_txt if is_cur else f_rail_reg
            d.text((rx + 46, ry + (14 if is_zh else 15)), item["rail"], fill=lbl_col, font=lbl_font)

            # Right shortcut micro-pill
            btxt = item["badge"]
            bb = d.textbbox((0, 0), btxt, font=f_badge)
            bw = (bb[2] - bb[0]) + 16
            bx = rx + rw - bw - 12
            by = ry + 13
            if is_cur:
                b_fill = (139, 203, 177, 255)
                b_txt = (10, 22, 18, 255)
                b_rim = (139, 203, 177, 255)
            else:
                b_fill = (18, 32, 27, 255)
                b_txt = accent if is_done else fg_dim
                b_rim = (139, 203, 177, 52 if is_done else 30)
            d.rounded_rectangle([bx, by, bx + bw, by + 23], radius=5, fill=b_fill, outline=b_rim, width=1)
            d.text((bx + 8, by + (3 if is_zh else 4)), btxt, fill=b_txt, font=f_badge)

    def place_app(frame: Image.Image, app_img: Image.Image, *, light_rim: bool = False) -> None:
        framed = app_img.copy()
        fd = ImageDraw.Draw(framed)
        rim = (27, 77, 62, 120) if light_rim else (139, 203, 177, 84)
        fd.rectangle([0, 0, card_w - 1, card_h - 1], outline=rim, width=2)
        frame.alpha_composite(framed, dest=(card_x, card_y))

    frames_dir = os.path.join(work_dir, f"frames_{lang}")
    os.makedirs(frames_dir, exist_ok=True)
    frame_idx = 0

    def save_frame(im: Image.Image) -> None:
        nonlocal frame_idx
        im.convert("RGB").save(os.path.join(frames_dir, f"frame_{frame_idx:04d}.png"), "PNG")
        frame_idx += 1

    # Beat 1: Live 5H + Weekly Telemetry (30 frames = 2.00s)
    n1 = chapters[0]["frames"]
    for f in range(n1):
        frame = backdrop_base.copy()
        place_app(frame, win_pre)
        draw_right_panel(frame, 0, (f + 1) / n1, ctx_active=True)
        save_frame(frame)

    # Beat 2: Instant Keychain Account Switch (36 frames = 2.40s)
    # Cursor glides onto Row 2 Switch button -> emerald click ripple -> elena.ops becomes In Use
    n2 = chapters[1]["frames"]
    cur_start = (card_x + round(card_w * 0.62), card_y + round(card_h * 0.62))
    cur_ctrl = (card_x + round(card_w * 0.86), card_y + round(card_h * 0.48))
    cur_end = (btn_x, btn_y)
    cur_exit = (btn_x - 36, btn_y + 42)
    click_frame = 12

    for f in range(n2):
        frame = backdrop_base.copy()
        # Crossfade app state cleanly right after click (frames 13..16)
        if f < click_frame + 1:
            app_view = win_pre
            switched = False
        elif f < click_frame + 4:
            a = _ease_out_cubic((f - click_frame) / 3.0)
            app_view = Image.blend(win_pre, win_post, a)
            switched = a >= 0.4
        else:
            app_view = win_post
            switched = True

        place_app(frame, app_view)

        # Click ripple expands on frames 12..25
        if click_frame <= f <= click_frame + 13:
            rp = (f - click_frame) / 13.0
            _composite_click_ripple(frame, (btn_x, btn_y), rp)

        # Vector cursor animation
        if f <= 26:
            if f <= 10:
                t = _ease_in_out_cubic(f / 10.0)
                # Quadratic Bezier curve from cur_start -> cur_ctrl -> cur_end
                cx = (1 - t) ** 2 * cur_start[0] + 2 * (1 - t) * t * cur_ctrl[0] + t ** 2 * cur_end[0]
                cy = (1 - t) ** 2 * cur_start[1] + 2 * (1 - t) * t * cur_ctrl[1] + t ** 2 * cur_end[1]
                c_scale = 1.0
                c_op = min(1.0, f / 3.0)
            elif f <= 15:
                cx, cy = cur_end
                # Crisp tactile press dip on frames 11..13
                press_t = abs(f - click_frame)
                c_scale = 0.85 if press_t == 0 else (0.92 if press_t == 1 else 1.0)
                c_op = 1.0
            else:
                et = _ease_out_cubic((f - 15) / 11.0)
                cx = cur_end[0] + (cur_exit[0] - cur_end[0]) * et
                cy = cur_end[1] + (cur_exit[1] - cur_end[1]) * et
                c_scale = 1.0
                c_op = max(0.0, 1.0 - max(0.0, (f - 19) / 7.0))

            if c_op > 0.02:
                sprite, hotspot = _render_cursor_sprite(scale=c_scale, opacity=c_op)
                frame.alpha_composite(sprite, dest=(round(cx) - hotspot[0], round(cy) - hotspot[1]))

        ctx_str = chapters[1]["ctx"] if switched else chapters[1]["ctx_pre"]
        draw_right_panel(frame, 1, (f + 1) / n2, ctx_override=ctx_str, ctx_active=switched)
        save_frame(frame)

    # Beat 3: One-Key Privacy Mask (M) (29 frames = 1.93s)
    n3 = chapters[2]["frames"]
    for f in range(n3):
        frame = backdrop_base.copy()
        if f < 6:
            app_view = win_post
            masked_on = False
        elif f < 9:
            a = _ease_out_cubic((f - 5) / 3.0)
            app_view = Image.blend(win_post, win_mask, a)
            masked_on = a >= 0.4
        else:
            app_view = win_mask
            masked_on = True

        place_app(frame, app_view)

        # Floating keycap HUD M (rises frames 0..4, presses frames 5..8, fades frames 15..20)
        if f <= 20:
            if f < 4:
                op = _ease_out_cubic((f + 1) / 4.0)
                rise = 14.0 * (1.0 - op)
            elif f > 15:
                op = max(0.0, 1.0 - (f - 15) / 5.0)
                rise = 8.0 * (1.0 - op)
            else:
                op = 1.0
                rise = 0.0
            press = 1.0 if 5 <= f <= 7 else (0.5 if f in (4, 8) else 0.0)
            _composite_keycap_hud(
                frame,
                center_x=card_x + card_w // 2,
                base_y=card_y + card_h - 94,
                key_char=chapters[2]["hud_key"],
                label=chapters[2]["hud_lbl"],
                is_zh=is_zh,
                opacity=op,
                press_amount=press,
                rise_offset=rise,
            )

        draw_right_panel(frame, 2, (f + 1) / n3, ctx_active=masked_on)
        save_frame(frame)

    # Beat 4: Instant Dark / Light Theme (T) (29 frames = 1.93s)
    n4 = chapters[3]["frames"]
    for f in range(n4):
        frame = backdrop_base.copy()
        if f < 6:
            app_view = win_mask
            light_on = False
        elif f < 13:
            wp = (f - 5) / 7.0
            app_view = _diagonal_theme_wipe(win_mask, win_light, wp)
            light_on = wp >= 0.5
        else:
            app_view = win_light
            light_on = True

        place_app(frame, app_view, light_rim=light_on)

        if f <= 20:
            if f < 4:
                op = _ease_out_cubic((f + 1) / 4.0)
                rise = 14.0 * (1.0 - op)
            elif f > 15:
                op = max(0.0, 1.0 - (f - 15) / 5.0)
                rise = 8.0 * (1.0 - op)
            else:
                op = 1.0
                rise = 0.0
            press = 1.0 if 5 <= f <= 7 else (0.5 if f in (4, 8) else 0.0)
            _composite_keycap_hud(
                frame,
                center_x=card_x + card_w // 2,
                base_y=card_y + card_h - 94,
                key_char=chapters[3]["hud_key"],
                label=chapters[3]["hud_lbl"],
                is_zh=is_zh,
                opacity=op,
                press_amount=press,
                rise_offset=rise,
            )

        draw_right_panel(frame, 3, (f + 1) / n4, ctx_active=light_on)
        save_frame(frame)

    # Beat 5: Zero-Config Multi-Device Sync Preferences (S) + seamless loop back to Beat 1 (33 frames = 2.20s)
    n5 = chapters[4]["frames"]
    for f in range(n5):
        frame = backdrop_base.copy()
        if f < 5:
            app_view = win_light
            sync_open = False
            is_light_rim = True
        elif f < 11:
            # Crossfade Light -> Dark backdrop while modal scales in from 0.93 to 1.00
            mp = _ease_out_cubic((f - 4) / 6.0)
            base_bg = Image.blend(win_light_2x, win_post_2x, min(1.0, mp * 1.4))
            comp_2x = _compose_modal_window(
                base_bg,
                settings_modal_2x,
                dark=True,
                scale=0.93 + 0.07 * mp,
                opacity=mp,
                highlight_sync_alpha=max(0.0, (mp - 0.5) * 1.7),
            )
            app_view = comp_2x.resize((card_w, card_h), Image.Resampling.LANCZOS)
            sync_open = mp >= 0.5
            is_light_rim = mp < 0.4
        elif f < n5 - 4:
            # Static crisp hold so diff_mode=rectangle keeps GIF size ultra lean
            app_view = win_settings_full
            sync_open = True
            is_light_rim = False
        else:
            # Seamless fade back into Beat 1 dark view for infinite loop
            lp = _ease_in_out_cubic((f - (n5 - 5)) / 5.0)
            app_view = Image.blend(win_settings_full, win_pre, lp)
            sync_open = True
            is_light_rim = False

        place_app(frame, app_view, light_rim=is_light_rim)

        # Keycap S appears briefly on frames 0..10 before modal takes focus
        if f <= 10:
            if f < 3:
                op = _ease_out_cubic((f + 1) / 3.0)
                rise = 12.0 * (1.0 - op)
            elif f > 7:
                op = max(0.0, 1.0 - (f - 7) / 3.0)
                rise = 6.0 * (1.0 - op)
            else:
                op = 1.0
                rise = 0.0
            press = 1.0 if 4 <= f <= 6 else 0.0
            _composite_keycap_hud(
                frame,
                center_x=card_x + card_w // 2,
                base_y=card_y + card_h - 94,
                key_char=chapters[4]["hud_key"],
                label=chapters[4]["hud_lbl"],
                is_zh=is_zh,
                opacity=op,
                press_amount=press,
                rise_offset=rise,
            )

        draw_right_panel(frame, 4, (f + 1) / n5, ctx_active=sync_open)
        save_frame(frame)

    # Encode via FFmpeg 2-pass optimal palette
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required to encode flagship demo GIFs")

    palette_path = os.path.join(work_dir, f"palette_{lang}.png")
    input_pattern = os.path.join(frames_dir, "frame_%04d.png")

    def _encode_gif(max_colors: int, bayer_scale: int) -> int:
        subprocess.run(
            [
                ffmpeg, "-y", "-v", "error",
                "-framerate", str(fps),
                "-i", input_pattern,
                "-vf", f"palettegen=max_colors={max_colors}:stats_mode=diff",
                palette_path,
            ],
            check=True,
        )
        subprocess.run(
            [
                ffmpeg, "-y", "-v", "error",
                "-framerate", str(fps),
                "-i", input_pattern,
                "-i", palette_path,
                "-lavfi", f"paletteuse=dither=bayer:bayer_scale={bayer_scale}:diff_mode=rectangle",
                "-loop", "0",
                out_gif_path,
            ],
            check=True,
        )
        return os.path.getsize(out_gif_path)

    size_bytes = _encode_gif(max_colors=256, bayer_scale=3)
    # Keep GIFs under 3.8 MB for instant GitHub load while preserving sharpness
    if size_bytes > 3_800_000:
        size_bytes = _encode_gif(max_colors=192, bayer_scale=2)
    if size_bytes > 4_400_000:
        size_bytes = _encode_gif(max_colors=160, bayer_scale=1)

    return {
        "path": out_gif_path,
        "frames": frame_idx,
        "fps": fps,
        "duration_sec": round(frame_idx / fps, 2),
        "bytes": size_bytes,
    }


def generate_feature_strip(
    img_settings: str,
    img_base_window: str,
    img_add: str,
    img_masked: str,
    out_path: str,
    *,
    dark: bool,
    lang: str,
) -> None:
    """Render an editorial 3-panel studio feature strip (1860x820) with zero clipped modals."""
    is_zh = lang == "zh"
    w, h = 1860, 820
    canvas = _make_studio_backdrop(w, h, dark=dark, glow_center=(0.50, 0.55))
    draw = ImageDraw.Draw(canvas)

    fg_1 = (238, 244, 240, 255) if dark else (17, 24, 21, 255)
    fg_2 = (154, 180, 169, 255) if dark else (78, 94, 86, 255)
    accent = (139, 203, 177, 255) if dark else (27, 77, 62, 255)

    f_num = _load_font(FONT_MONO_BOLD, 14)
    f_title = _load_font(FONT_CJK_BOLD if is_zh else FONT_INTER, 20, weight=600)
    f_sub = _load_font(FONT_CJK_REG if is_zh else FONT_INTER, 15)

    # Compose unclipped Preferences modal onto matching 1088x1220 window so all 3 panels align identically
    with Image.open(img_base_window) as base_im:
        settings_card = _compose_modal_window(
            base_im.convert("RGBA"),
            _extract_settings_modal(img_settings),
            dark=dark,
            scale=1.0,
            opacity=1.0,
        )
    add_card = Image.open(img_add).convert("RGBA")
    masked_card = Image.open(img_masked).convert("RGBA")

    if is_zh:
        panels = [
            ("01", "策略、预热与多机防撞号", "一键开启局域网协同、阈值与错峰预热", settings_card),
            ("02", "三步极速纳管账号", "钥匙串一键吸纳、浏览器 OAuth 或 JSON 备份", add_card),
            ("03", "一键全局隐私打码（M）", "录屏、直播与演示时毫秒脱敏为 ******", masked_card),
        ]
    else:
        panels = [
            ("01", "Preferences & Multi-Device Sync", "Rotation thresholds, staggered warmup, and LAN sync", settings_card),
            ("02", "One-Click Account Onboarding", "Ingest active keychain login, OAuth, or JSON backup", add_card),
            ("03", "Instant Privacy Mask (M)", "Hide all account handles as ****** for screen sharing", masked_card),
        ]

    pad_x = 54
    gap = 36
    card_w = (w - pad_x * 2 - gap * 2) // 3  # 560px each
    header_y = 40
    card_top = 128

    for idx, (num, title, subtitle, pil_im) in enumerate(panels):
        cx = pad_x + idx * (card_w + gap)
        draw.rectangle([cx, header_y + 4, cx + 4, header_y + 24], fill=accent)
        draw.text((cx + 14, header_y + 2), num, fill=accent, font=f_num)
        draw.text((cx + 42, header_y), title, fill=fg_1, font=f_title)
        draw.text((cx + 14, header_y + 34), subtitle, fill=fg_2, font=f_sub)

        im = _resize_to_width(pil_im, card_w)
        _add_card_shadow(canvas, im, (cx, card_top), dark=dark)

    canvas.convert("RGB").save(out_path, "PNG", optimize=True)


def generate_social_preview(preview_dark_path: str, out_path: str) -> None:
    """Generate a crisp 1280x640 GitHub OpenGraph social preview card."""
    w, h = 1280, 640
    canvas = _make_studio_backdrop(w, h, dark=True, glow_center=(0.68, 0.50))
    draw = ImageDraw.Draw(canvas)

    draw.rectangle([0, 0, 8, h], fill=(139, 203, 177, 255))

    icon = _load_brand_icon(68)
    canvas.alpha_composite(icon, dest=(72, 110))

    font_title = _load_font(FONT_INTER, 52, weight=700)
    font_ver = _load_font(FONT_MONO_BOLD, 20)
    font_sub = _load_font(FONT_INTER, 24)
    font_pill = _load_font(FONT_MONO, 17)

    draw.text((156, 114), "Antigravity Hub", fill=(238, 244, 240, 255), font=font_title)

    version_str = f"v{_read_version()}"
    v_bbox = draw.textbbox((0, 0), version_str, font=font_ver)
    vw = (v_bbox[2] - v_bbox[0]) + 24
    draw.rectangle([72, 204, 72 + vw, 236], fill=(20, 42, 34, 255), outline=(139, 203, 177, 200), width=1)
    draw.text((84, 209), version_str, fill=(167, 223, 197, 255), font=font_ver)
    draw.text((72 + vw + 18, 209), "MIT Open Source  ·  Zero Proxy", fill=(152, 178, 166, 255), font=font_ver)

    draw.text((72, 276), "Never hit a quota wall in", fill=(214, 228, 221, 255), font=font_sub)
    draw.text((72, 312), "Google Antigravity again.", fill=(214, 228, 221, 255), font=font_sub)

    pills = [
        "5H + Weekly Telemetry",
        "OS Keychain Swap",
        "LAN Multi-Device Sync",
        "100% Local · Zero Cloud",
    ]
    px_cur, py_cur = 72, 384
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

    card = _resize_to_width(Image.open(preview_dark_path), 490)
    _add_card_shadow(canvas, card, (724, 42), dark=True)
    canvas.convert("RGB").save(out_path, "PNG", optimize=True)


def run_studio(skip_capture: bool = False) -> None:
    os.makedirs(ASSETS_DIR, exist_ok=True)
    if not skip_capture and not os.path.exists(APP_BIN):
        raise FileNotFoundError(f"Missing built app binary at {APP_BIN}; run ./bin/build first.")

    tmp_root = tempfile.mkdtemp(prefix="agy_studio_")
    server_proc = None
    try:
        data_dir = os.path.join(tmp_root, "data")
        os.makedirs(data_dir, exist_ok=True)
        settings_path = os.path.join(data_dir, "hub_settings.json")
        fleet_path = os.path.join(data_dir, "fleet_sync_state.json")

        def write_state(active_email: str) -> None:
            payload = build_synthetic_accounts(active_email=active_email)
            for target in (
                os.path.join(tmp_root, "accounts_hub.json"),
                os.path.join(data_dir, "accounts_hub.json"),
            ):
                with open(target, "w", encoding="utf-8") as fh:
                    json.dump(payload, fh, ensure_ascii=False, indent=2)
            with open(fleet_path, "w", encoding="utf-8") as fh:
                json.dump(build_synthetic_fleet_state(self_email=active_email), fh, ensure_ascii=False, indent=2)

        write_state("alex.dev@example.com")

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
            "fleet_node_slot": "1",
        }
        with open(settings_path, "w", encoding="utf-8") as fh:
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
            "s.sync_fleet_runtime_from_settings = lambda *a, **kw: None; "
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

        if not skip_capture:
            cap_env = os.environ.copy()
            cap_env["HOME"] = tmp_root
            cap_env["ANTIGRAVITY_HUB_DIR"] = tmp_root
            cap_env["ANTIGRAVITY_HUB_BASE_URL"] = base_url
            cap_env["QT_QPA_PLATFORM"] = "offscreen"
            cap_env["QT_SCALE_FACTOR"] = "2"

            def cap(
                name: str,
                theme_mode: str,
                lang_code: str,
                extra: list[str],
                *,
                active_email: str = "alex.dev@example.com",
                mask_on: bool = False,
            ) -> str:
                out_p = os.path.join(tmp_root, name)
                write_state(active_email)
                settings["theme_mode"] = theme_mode
                settings["language"] = lang_code
                settings["account_mask"] = mask_on
                with open(settings_path, "w", encoding="utf-8") as fh:
                    json.dump(settings, fh, ensure_ascii=False, indent=2)
                cmd = [APP_BIN, "--screenshot", out_p, "--theme", theme_mode, "--lang", lang_code] + extra
                if mask_on:
                    cmd.append("--masked")
                subprocess.run(cmd, env=cap_env, check=True, timeout=25)
                print(f"Captured: {name}")
                return out_p

            # English captures (pre-switch + post-switch + dialogs)
            en_dark_pre = cap("en_dark_pre.png", "dark", "en", [], active_email="alex.dev@example.com")
            en_dark_post = cap("en_dark_post.png", "dark", "en", [], active_email="elena.ops@example.com")
            en_light_post = cap("en_light_post.png", "light", "en", [], active_email="elena.ops@example.com")
            en_msk_d = cap("en_msk_d.png", "dark", "en", [], active_email="elena.ops@example.com", mask_on=True)
            en_msk_l = cap("en_msk_l.png", "light", "en", [], active_email="elena.ops@example.com", mask_on=True)
            en_set_d = cap("en_set_d.png", "dark", "en", ["--dialog", "settings", "--height", "740"], active_email="elena.ops@example.com")
            en_set_l = cap("en_set_l.png", "light", "en", ["--dialog", "settings", "--height", "740"], active_email="elena.ops@example.com")
            en_add_d = cap("en_add_d.png", "dark", "en", ["--dialog", "add"], active_email="alex.dev@example.com")
            en_add_l = cap("en_add_l.png", "light", "en", ["--dialog", "add"], active_email="alex.dev@example.com")

            # Chinese captures (pre-switch + post-switch + dialogs)
            zh_dark_pre = cap("zh_dark_pre.png", "dark", "zh-CN", [], active_email="alex.dev@example.com")
            zh_dark_post = cap("zh_dark_post.png", "dark", "zh-CN", [], active_email="elena.ops@example.com")
            zh_light_post = cap("zh_light_post.png", "light", "zh-CN", [], active_email="elena.ops@example.com")
            zh_msk_d = cap("zh_msk_d.png", "dark", "zh-CN", [], active_email="elena.ops@example.com", mask_on=True)
            zh_msk_l = cap("zh_msk_l.png", "light", "zh-CN", [], active_email="elena.ops@example.com", mask_on=True)
            zh_set_d = cap("zh_set_d.png", "dark", "zh-CN", ["--dialog", "settings", "--height", "740"], active_email="elena.ops@example.com")
            zh_set_l = cap("zh_set_l.png", "light", "zh-CN", ["--dialog", "settings", "--height", "740"], active_email="elena.ops@example.com")
            zh_add_d = cap("zh_add_d.png", "dark", "zh-CN", ["--dialog", "add"], active_email="alex.dev@example.com")
            zh_add_l = cap("zh_add_l.png", "light", "zh-CN", ["--dialog", "add"], active_email="alex.dev@example.com")

            # Render flagship looping Demo GIFs (EN & ZH)
            en_gif_meta = generate_demo_gif(
                dark_pre_path=en_dark_pre,
                dark_post_path=en_dark_post,
                dark_masked_path=en_msk_d,
                light_post_path=en_light_post,
                dark_settings_path=en_set_d,
                out_gif_path=os.path.join(ASSETS_DIR, "demo.gif"),
                lang="en",
                work_dir=tmp_root,
            )
            print(f"Rendered demo.gif: {en_gif_meta}")

            zh_gif_meta = generate_demo_gif(
                dark_pre_path=zh_dark_pre,
                dark_post_path=zh_dark_post,
                dark_masked_path=zh_msk_d,
                light_post_path=zh_light_post,
                dark_settings_path=zh_set_d,
                out_gif_path=os.path.join(ASSETS_DIR, "demo-zh.gif"),
                lang="zh",
                work_dir=tmp_root,
            )
            print(f"Rendered demo-zh.gif: {zh_gif_meta}")

            # Render 3-panel feature strips (Dark & Light, EN & ZH)
            generate_feature_strip(
                en_set_d, en_dark_post, en_add_d, en_msk_d,
                os.path.join(ASSETS_DIR, "feature-strip-dark.png"),
                dark=True, lang="en",
            )
            generate_feature_strip(
                en_set_l, en_light_post, en_add_l, en_msk_l,
                os.path.join(ASSETS_DIR, "feature-strip-light.png"),
                dark=False, lang="en",
            )
            generate_feature_strip(
                zh_set_d, zh_dark_post, zh_add_d, zh_msk_d,
                os.path.join(ASSETS_DIR, "feature-strip-dark-zh.png"),
                dark=True, lang="zh",
            )
            generate_feature_strip(
                zh_set_l, zh_light_post, zh_add_l, zh_msk_l,
                os.path.join(ASSETS_DIR, "feature-strip-light-zh.png"),
                dark=False, lang="zh",
            )

            # Render GitHub social preview
            generate_social_preview(en_dark_pre, os.path.join(ASSETS_DIR, "social-preview.png"))
            print("Generated demo.gif, demo-zh.gif, 4 feature strips, and social-preview.png")
    finally:
        if server_proc is not None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                server_proc.kill()
        shutil.rmtree(tmp_root, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render Antigravity Hub flagship visual assets")
    parser.add_argument("--skip-capture", action="store_true", help="Only verify fixture generation")
    args = parser.parse_args()
    run_studio(skip_capture=args.skip_capture)


if __name__ == "__main__":
    main()
