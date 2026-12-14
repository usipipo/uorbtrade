"""
Dynamic Telegram notification cards for uorbtrade.

Dark-theme cards optimised for Telegram mobile. Two modes:

* Custom background (``background_path``) — e.g. the rocket artwork in
  ``public/bg.png`` designed in another AI. The artwork is placed on the
  right ~55 % of the card, scaled to fit height, while the left ~45 % is an
  opaque dark panel where all text sits — perfectly legible on any artwork.
* Fallback dark theme — subtle geometric rocket watermark behind the text.

Pair icons use official token logos fetched via the crypto-logo.com public
API (no API key, no local logo downloads). Falls back to a coloured circle
with the pair initial if the API is unreachable.

All state icons (LONG/SHORT/STOP/TARGET/EXIT) are drawn programmatically so
they render reliably instead of turning into tofu boxes with DejaVu.

Only depends on Pillow (bundled DejaVu fonts) and stdlib urllib.
"""

from __future__ import annotations

import io
import math
import os
from pathlib import Path
from typing import Dict, Optional, Tuple
from urllib.request import urlopen, Request
from urllib.error import URLError, HTTPError

from PIL import Image, ImageDraw, ImageFont, ImageOps
import cairosvg

# ---------------------------------------------------------------------------
# Design tokens
# ---------------------------------------------------------------------------
BG = (11, 11, 16)          # deep near-black (fallback theme / panel)
TEXT = (238, 238, 245)     # primary text (off-white)
MUTED = (145, 145, 160)    # secondary labels
ACCENT = (110, 165, 255)   # entry / info (blue)
GREEN = (60, 220, 130)     # long / profit
RED = (245, 80, 100)       # short / loss
WARN = (255, 175, 60)      # stop / warning (orange)
PANEL_ALPHA = 225          # opacity of the left text panel (opaque = readable)
BG_DIM_ALPHA = 55          # mild dim over the artwork side

WIDTH, HEIGHT = 760, 520
PAD = 34
PANEL_W = 350              # width of the opaque left text panel

# Logo cache dir (relative to project root, created on first use).
LOGO_CACHE_DIR = "user_data/logos"
# Public API that serves token logos in PNG/SVG without API key.
LOGO_API_BASE = "https://crypto-logo.com/api/logo"

# ---------------------------------------------------------------------------
# Fonts
# ---------------------------------------------------------------------------

def _font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    """Load a DejaVu font (bundled with Pillow), falling back to default."""
    path = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    )
    if not os.path.exists(path):
        path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    if os.path.exists(path):
        return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _text_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> int:
    return draw.textlength(text, font=font)


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def _wallet_suffix(wallet_address: Optional[str]) -> str:
    """Return the last 5 characters of a wallet address, or '?????' if missing."""
    if not wallet_address:
        return "?????"
    w = str(wallet_address).strip()
    return w[-5:] if len(w) >= 5 else w


def _side_style(side: str) -> Tuple[str, str]:
    """Return (label, color) for a trade side."""
    if side == "long":
        return "LONG", GREEN
    return "SHORT", RED


def _event_style(event: str) -> Tuple[str, str]:
    """Return (label, color) for the event header."""
    if event == "entry":
        return "ENTRY", ACCENT
    return "EXIT", WARN


def _draw_text(
    draw: ImageDraw.ImageDraw,
    xy: Tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill,
    stroke_width: int = 2,
    anchor: str = "la",
) -> None:
    """Draw text with a contrasting outline so it pops on any background."""
    draw.text(
        xy,
        text,
        font=font,
        fill=fill,
        stroke_width=stroke_width,
        stroke_fill=(0, 0, 0),
        anchor=anchor,
    )


# ---------------------------------------------------------------------------
# Token logo via crypto-logo.com API (SVG → PNG, no API key, cached locally)
# ---------------------------------------------------------------------------

# Ticker -> slug mapping built from /api/coins.json on first use.
_SLUG_CACHE: Optional[Dict[str, str]] = None


def _load_slug_map() -> Dict[str, str]:
    """Fetch /api/coins.json and build a ticker -> slug mapping."""
    global _SLUG_CACHE
    if _SLUG_CACHE is not None:
        return _SLUG_CACHE
    try:
        req = Request("https://crypto-logo.com/api/coins.json",
                      headers={"User-Agent": "uorbtrade/1.0"})
        with urlopen(req, timeout=10) as resp:
            coins = resp.read().decode("utf-8")
        import json
        data = json.loads(coins)
        _SLUG_CACHE = {c["ticker"].upper(): c["slug"] for c in data if "ticker" in c and "slug" in c}
    except Exception:
        _SLUG_CACHE = {}
    return _SLUG_CACHE


def _token_slug(symbol: str) -> Optional[str]:
    """Resolve the API slug for the base token of a pair symbol.

    Example: 'BTC/USDC:USDC' -> 'bitcoin-btc'. Returns None if unknown.
    """
    base = symbol.split("/")[0] if symbol else ""
    base = base.split(":")[0].strip().upper()
    if not base:
        return None
    slug_map = _load_slug_map()
    return slug_map.get(base)


def _svg_to_png(svg_data: bytes, size: int = 512) -> bytes:
    """Convert SVG bytes to PNG bytes using cairosvg."""
    return cairosvg.svg2png(bytestring=svg_data, output_width=size, output_height=size)


def _fetch_token_logo(symbol: str) -> Optional[Image.Image]:
    """Fetch the official token logo from crypto-logo.com API.

    Resolves the ticker to an API slug via coins.json, downloads the SVG,
    converts it to PNG with cairosvg, and caches the result locally under
    ``user_data/logos/<slug>.png``. Returns a PIL Image or None if every
    step fails (caller falls back to the circle-with-letter icon).
    """
    slug = _token_slug(symbol)
    if not slug:
        return None

    # --- Local cache -------------------------------------------------------
    cache_dir = Path(LOGO_CACHE_DIR)
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        cache_dir = None
    cache_path = cache_dir / f"{slug}.png" if cache_dir else None
    if cache_path and cache_path.exists():
        try:
            return Image.open(cache_path).convert("RGBA")
        except Exception:
            pass

    # --- Remote API: download SVG ------------------------------------------
    url = f"{LOGO_API_BASE}/{slug}.svg"
    try:
        req = Request(url, headers={"User-Agent": "uorbtrade/1.0"})
        with urlopen(req, timeout=10) as resp:
            if resp.status != 200:
                return None
            svg_data = resp.read()
    except (URLError, HTTPError, OSError):
        return None

    # --- Convert SVG -> PNG ------------------------------------------------
    try:
        png_data = _svg_to_png(svg_data, size=512)
        img = Image.open(io.BytesIO(png_data)).convert("RGBA")
    except Exception:
        return None

    # --- Cache locally -----------------------------------------------------
    if cache_path:
        try:
            img.save(cache_path, "PNG")
        except OSError:
            pass

    return img


def _draw_pair_logo(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    radius: int,
    symbol: str,
    fallback_color,
) -> bool:
    """Draw the official token logo inside a circle at (cx, cy).

    Returns True if the logo was drawn, False if caller should use the
    fallback circle-with-letter.
    """
    logo = _fetch_token_logo(symbol)
    if logo is None:
        return False

    # Fit logo into the circle: scale to diameter, then crop to circle.
    diameter = radius * 2
    logo = ImageOps.fit(logo, (diameter, diameter), Image.LANCZOS)

    # Build a circular alpha mask so the logo sits inside a perfect circle.
    mask = Image.new("L", (diameter, diameter), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.ellipse([0, 0, diameter, diameter], fill=255)

    # Composite logo onto a transparent canvas using the mask.
    canvas = Image.new("RGBA", (diameter, diameter), (0, 0, 0, 0))
    canvas.paste(logo, (0, 0), mask)

    # Paste onto the card at the right position.
    draw_im = ImageDraw.Draw(draw._image) if hasattr(draw, "_image") else draw
    # We need the actual image to paste onto; use image attribute of the draw.
    img = getattr(draw, "_image", None)
    if img is None:
        # Fallback: draw circle-with-letter instead.
        return False

    # Paste the circular logo onto the main image.
    top_left = (cx - radius, cy - radius)
    img.paste(canvas, top_left, canvas)
    return True


# ---------------------------------------------------------------------------
# Icons drawn as shapes (no emoji-font dependency)
# ---------------------------------------------------------------------------

def _draw_circle_icon(draw, cx: int, cy: int, radius: int, color) -> None:
    """Filled circle with a thin dark outline — LONG / SHORT marker."""
    draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=color)
    draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                 outline=(0, 0, 0), width=2)


def _draw_pair_icon(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    radius: int,
    symbol: str,
    color,
) -> None:
    """Draw the official token logo (via crypto-logo.com API) with a
    coloured circle fallback showing the pair initial."""
    drew_logo = _draw_pair_logo(draw, cx, cy, radius, symbol, color)
    if drew_logo:
        return
    # Fallback: coloured circle with initial letter.
    draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=color)
    draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                 outline=(0, 0, 0), width=2)
    initial = symbol.split("/")[0][:1].upper() if symbol else "?"
    init_font = _font(int(radius * 1.05), bold=True)
    bbox = init_font.getbbox(initial)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    draw.text((cx - tw / 2, cy - th / 2 - 2), initial, font=init_font, fill=BG)


def _draw_octagon_icon(draw, cx: int, cy: int, radius: int, color) -> None:
    """Filled octagon — STOP marker."""
    pts = []
    for k in range(8):
        a = -math.pi / 4 + k * math.pi / 4
        pts.append((cx + radius * math.cos(a), cy + radius * math.sin(a)))
    draw.polygon(pts, fill=color)
    draw.polygon(pts, outline=(0, 0, 0), width=2)


def _draw_exit_icon(draw, cx: int, cy: int, size: int, color) -> None:
    """Outbox / arrow — EXIT marker: square with an arrow leaving top-right."""
    s = size
    draw.rectangle([cx - s, cy - s, cx + s, cy + s], fill=(0, 0, 0, 0),
                   outline=color, width=4)
    draw.line([cx + s * 0.55, cy - s * 0.55, cx + s * 1.55, cy - s * 1.55],
              fill=color, width=5)
    draw.polygon([(cx + s * 1.45, cy - s * 1.65),
                  (cx + s * 1.75, cy - s * 1.35),
                  (cx + s * 1.65, cy - s * 1.55)], fill=color)


def _draw_rocket_icon(draw, cx: int, cy: int, scale: float, color) -> None:
    """Small geometric rocket — ENTRY marker."""
    s = scale
    body = [(cx - 10 * s, cy + 14 * s), (cx + 10 * s, cy + 14 * s),
            (cx + 6 * s, cy - 10 * s), (cx - 6 * s, cy - 10 * s)]
    draw.polygon(body, fill=(20, 20, 27), outline=TEXT, width=2)
    nose = [(cx - 10 * s, cy + 14 * s), (cx, cy - 26 * s), (cx + 10 * s, cy + 14 * s)]
    draw.polygon(nose, fill=color)
    draw.rectangle([cx - 4 * s, cy + 14 * s, cx + 4 * s, cy + 30 * s], fill=color)


# ---------------------------------------------------------------------------
# Background handling
# ---------------------------------------------------------------------------

def _place_background(
    img: Image.Image,
    background_path: Optional[str | Path],
) -> None:
    """Place the custom artwork on the right side of the card, scaled to fit height."""
    if not background_path or not os.path.exists(str(background_path)):
        return
    bg = Image.open(background_path).convert("RGB")
    right_w = WIDTH - PANEL_W
    bg = ImageOps.fit(bg, (right_w, HEIGHT), Image.LANCZOS)
    # Mild dim so the neon artwork keeps contrast but doesn't fight the text.
    dim = Image.new("RGB", (right_w, HEIGHT), (0, 0, 0))
    bg = Image.blend(bg, dim, BG_DIM_ALPHA / 255)
    img.paste(bg, (PANEL_W, 0))


def _left_panel(img: Image.Image) -> None:
    """Opaque dark panel on the left so text is perfectly legible."""
    panel = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(panel)
    pdraw.rectangle([0, 0, PANEL_W, HEIGHT], fill=(0, 0, 0, PANEL_ALPHA))
    img.paste(panel, (0, 0), panel)


# ---------------------------------------------------------------------------
# Main renderer
# ---------------------------------------------------------------------------

def render_orb_card(
    *,
    event: str,            # "entry" | "exit"
    side: str,             # "long" | "short"
    symbol: str,
    fields: Dict[str, str],  # label -> value (already formatted strings)
    wallet_address: Optional[str],
    accent_color,
    output_path: str | Path,
    background_path: Optional[str | Path] = None,
) -> None:
    """Render a notification card PNG to ``output_path``.

    If ``background_path`` points to a valid image, the artwork is placed on
    the right side and text sits in an opaque left panel. Otherwise a dark
    theme with a subtle geometric rocket watermark is used.
    """
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)

    # Attach the image to the draw object so _draw_pair_logo can paste onto it.
    draw._image = img  # type: ignore[attr-defined]

    # --- Background artwork on the right (custom) -------------------------
    if background_path and os.path.exists(str(background_path)):
        _place_background(img, background_path)
        _left_panel(img)
    else:
        # Fallback: subtle rocket watermark on the right side.
        wm_layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        wm_draw = ImageDraw.Draw(wm_layer)
        _draw_rocket_icon(wm_draw, WIDTH - 180, 300, 2.0, accent_color)
        alpha = wm_layer.split()[3].point(lambda p: min(p, 45))
        wm_layer.putalpha(alpha)
        img = Image.alpha_composite(img.convert("RGBA"), wm_layer).convert("RGB")
        draw = ImageDraw.Draw(img)
        draw._image = img  # type: ignore[attr-defined]

    x = PAD  # everything lives inside the left panel
    panel_right = PANEL_W - PAD

    # --- Brand ------------------------------------------------------------
    brand_font = _font(28, bold=True)
    _draw_text(draw, (x, 24), "UORBTRADE", brand_font, TEXT, stroke_width=1)

    # --- Event header -----------------------------------------------------
    header_font = _font(32, bold=True)
    header_label, header_color = _event_style(event)
    _draw_text(draw, (x, 70), header_label, header_font, header_color,
               stroke_width=2)

    # --- Pair icon + symbol -----------------------------------------------
    pair_radius = 20
    pair_cx = x + pair_radius
    pair_cy = 142
    _draw_pair_icon(draw, pair_cx, pair_cy, pair_radius, symbol, accent_color)
    symbol_font = _font(25, bold=True)
    _draw_text(draw, (x + pair_radius * 2 + 14, pair_cy - 11), symbol,
               symbol_font, TEXT, stroke_width=1)

    # --- Big number (auto-fits inside the panel width) --------------------
    big_label = fields.pop("__big__", "")
    big_value = fields.pop("__big_value__", "")
    if big_value:
        max_w = panel_right - x
        size = 60
        while size > 28 and _text_width(draw, big_value, _font(size, bold=True)) > max_w:
            size -= 2
        big_font = _font(size, bold=True)
        _draw_text(draw, (x, 198), big_value, big_font, TEXT, stroke_width=2)
        _draw_text(draw, (x + 6, 192), big_label, _font(17, bold=False),
                   MUTED, stroke_width=1)

    # --- Detail fields: single column, value on top, label below ----------
    field_font = _font(22, bold=False)
    label_font = _font(18, bold=False)
    y = 270
    row_h = 56
    side_label, side_color = _side_style(side)
    for label_txt, value_txt in fields.items():
        val_x = x
        if label_txt == "Side:":
            _draw_circle_icon(draw, x - 12, y + 12, 8, side_color)
            value_txt = side_label
            val_x = x + 6
        elif label_txt == "Exit Reason:":
            reason = value_txt.upper()
            if reason == "STOP":
                _draw_octagon_icon(draw, x - 12, y + 12, 8, RED)
            elif reason == "TARGET":
                _draw_circle_icon(draw, x - 12, y + 12, 8, GREEN)
            else:
                _draw_exit_icon(draw, x - 12, y + 12, 8, WARN)
            val_x = x + 6
        _draw_text(draw, (val_x, y), value_txt, field_font, TEXT,
                   stroke_width=1)
        _draw_text(draw, (x, y + 26), label_txt, label_font, MUTED,
                   stroke_width=1)
        y += row_h

    img.save(output_path, "PNG", optimize=True)


# ---------------------------------------------------------------------------
# Card builders (entry / exit)
# ---------------------------------------------------------------------------

def make_entry_card(
    *,
    symbol: str,
    side: str,
    entry: float,
    stop: float,
    target: float,
    size_btc: float,
    wallet_address: Optional[str],
    output_path: str | Path,
    background_path: Optional[str | Path] = None,
) -> None:
    """Render an entry notification card."""
    _label, color = _side_style(side)
    fields: Dict[str, str] = {
        "__big__": "ENTRY PRICE",
        "__big_value__": f"${entry:,.2f}",
        "Pair:": symbol,
        "Side:": "",          # icon + label drawn inline in renderer
        "Stop:": f"${stop:,.2f}",
        "Target:": f"${target:,.2f}",
        "Amount:": f"{size_btc:,.3f} BTC",
        "Leverage:": "10×",
    }
    render_orb_card(
        event="entry",
        side=side,
        symbol=symbol,
        fields=fields,
        wallet_address=wallet_address,
        accent_color=color,
        output_path=output_path,
        background_path=background_path,
    )


def make_exit_card(
    *,
    symbol: str,
    side: str,
    entry: float,
    exit_price: float,
    pnl_usdc: float,
    pnl_pct: float,
    reason: str,
    size_btc: float,
    duration_min: int,
    wallet_address: Optional[str],
    output_path: str | Path,
    background_path: Optional[str | Path] = None,
) -> None:
    """Render an exit notification card."""
    _label, color = _side_style(side)
    profit_color = GREEN if pnl_usdc >= 0 else RED
    fields: Dict[str, str] = {
        "__big__": "PnL",
        "__big_value__": f"{pnl_usdc:+.2f} USDC",
        "Pair:": symbol,
        "Side:": "",          # icon + label drawn inline in renderer
        "Exit Reason:": reason.upper(),
        "Exit Price:": f"${exit_price:,.2f}",
        "PnL %:": f"{pnl_pct:+.2f}%",
        "Duration:": f"{duration_min} min",
        "Amount:": f"{size_btc:,.3f} BTC",
    }
    render_orb_card(
        event="exit",
        side=side,
        symbol=symbol,
        fields=fields,
        wallet_address=wallet_address,
        accent_color=profit_color,
        output_path=output_path,
        background_path=background_path,
    )
