"""Pillow-based Task Fun Payment Confirmed banner generator (Coral-Crimson & Smartphone Receipt layout)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont


@dataclass(frozen=True)
class BannerData:
    """Data required to render a Task Fun payment confirmation banner."""

    username: str
    amount_display: str
    masked_transaction_id: str
    subtitle: str = "Official Payment Confirmation"
    footer_text: str = "Verified & Processed by Task Fun"
    theme: str = "coral_red"
    timestamp_str: str | None = None


@dataclass(frozen=True)
class BannerTheme:
    name: str
    label: str
    bg_top_left: tuple[int, int, int]
    bg_bottom_right: tuple[int, int, int]
    watermark_color: tuple[int, int, int]
    card_top: tuple[int, int, int]
    card_bottom: tuple[int, int, int]
    accent: tuple[int, int, int]
    accent_dark: tuple[int, int, int]
    check_top: tuple[int, int, int]
    check_bottom: tuple[int, int, int]
    text_dark: tuple[int, int, int]
    text_muted: tuple[int, int, int]


THEMES: dict[str, BannerTheme] = {
    "coral_red": BannerTheme(
        name="coral_red",
        label="Task Fun Coral Red",
        bg_top_left=(255, 96, 110),
        bg_bottom_right=(220, 6, 33),
        watermark_color=(150, 0, 20),
        card_top=(247, 247, 249),
        card_bottom=(235, 236, 240),
        accent=(230, 18, 46),
        accent_dark=(190, 8, 32),
        check_top=(34, 197, 94),
        check_bottom=(21, 128, 61),
        text_dark=(17, 24, 39),
        text_muted=(100, 116, 139),
    ),
    "ruby_dark": BannerTheme(
        name="ruby_dark",
        label="Deep Ruby Crimson",
        bg_top_left=(239, 68, 68),
        bg_bottom_right=(153, 27, 27),
        watermark_color=(100, 10, 15),
        card_top=(249, 249, 251),
        card_bottom=(238, 239, 243),
        accent=(220, 38, 38),
        accent_dark=(153, 27, 27),
        check_top=(34, 197, 94),
        check_bottom=(21, 128, 61),
        text_dark=(17, 24, 39),
        text_muted=(100, 116, 139),
    ),
    "sunset_coral": BannerTheme(
        name="sunset_coral",
        label="Vibrant Coral Sunset",
        bg_top_left=(255, 118, 92),
        bg_bottom_right=(225, 29, 72),
        watermark_color=(155, 10, 42),
        card_top=(248, 248, 250),
        card_bottom=(237, 238, 242),
        accent=(225, 29, 72),
        accent_dark=(180, 15, 55),
        check_top=(34, 197, 94),
        check_bottom=(21, 128, 61),
        text_dark=(17, 24, 39),
        text_muted=(100, 116, 139),
    ),
    "royal_blue": BannerTheme(
        name="royal_blue",
        label="Electric Royal Blue",
        bg_top_left=(59, 130, 246),
        bg_bottom_right=(29, 78, 216),
        watermark_color=(15, 42, 140),
        card_top=(248, 250, 252),
        card_bottom=(236, 240, 247),
        accent=(37, 99, 235),
        accent_dark=(29, 78, 216),
        check_top=(34, 197, 94),
        check_bottom=(21, 128, 61),
        text_dark=(15, 23, 42),
        text_muted=(100, 116, 139),
    ),
}

# Alias legacy keys so older DB records automatically use the signature Coral Red design
_THEME_ALIASES = {
    "emerald": "coral_red",
    "royal": "royal_blue",
    "gold": "sunset_coral",
    "purple": "ruby_dark",
}

BANNER_THEMES: dict[str, dict[str, str]] = {
    key: {"name": theme.label} for key, theme in THEMES.items()
}


_BOLD_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\calibrib.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
]

_REGULAR_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\calibri.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/ubuntu/Ubuntu-R.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
]

_MONO_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\consolab.ttf",
    r"C:\Windows\Fonts\consola.ttf",
    r"C:\Windows\Fonts\courbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
]


def _load_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def ensure_default_logo(logo_path: str | Path) -> Path:
    """Create a crisp white Task Fun emblem if no custom logo exists yet."""
    path = Path(logo_path)
    if path.exists():
        return path

    path.parent.mkdir(parents=True, exist_ok=True)
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Clean white shield/badge emblem so it pops on the coral-red backdrop
    draw.rounded_rectangle((12, 12, size - 12, size - 12), radius=64, fill=(255, 255, 255, 255))
    draw.rounded_rectangle((28, 28, size - 28, size - 28), radius=50, fill=(230, 18, 46, 255))

    font = _load_font(_BOLD_FONT_CANDIDATES, 102)
    text = "TF"
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = (size - tw) // 2 - bbox[0]
    ty = (size - th) // 2 - bbox[1] - 2
    draw.text((tx, ty), text, font=font, fill=(255, 255, 255, 255))

    img.save(path, format="PNG")
    return path


def _fit_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    candidates: list[str],
    max_width: int,
    start_size: int,
    min_size: int = 16,
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    size = start_size
    while size >= min_size:
        font = _load_font(candidates, size)
        bbox = draw.textbbox((0, 0), text, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            return font
        size -= 2
    return _load_font(candidates, min_size)


def _diagonal_gradient(
    width: int,
    height: int,
    c1: tuple[int, int, int],
    c2: tuple[int, int, int],
) -> Image.Image:
    """Fast smooth diagonal gradient via bicubic upscaling."""
    sw, sh = 180, 180
    small = Image.new("RGBA", (sw, sh))
    px = small.load()
    denom = float((sw - 1) + (sh - 1))
    for y in range(sh):
        for x in range(sw):
            t = (x + y) / denom
            r = int(c1[0] + (c2[0] - c1[0]) * t)
            g = int(c1[1] + (c2[1] - c1[1]) * t)
            b = int(c1[2] + (c2[2] - c1[2]) * t)
            px[x, y] = (r, g, b, 255)
    return small.resize((width, height), Image.Resampling.BICUBIC)


def _draw_halftone_dots(base: Image.Image, watermark_color: tuple[int, int, int]) -> Image.Image:
    """Draw a subtle halftone dot matrix in the top-left/upper-left background."""
    w, h = base.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    spacing = 22
    for y in range(18, 620, spacing):
        for x in range(18, 760, spacing):
            dist = ((x / 760.0) ** 2 + (y / 620.0) ** 2) ** 0.5
            alpha = int(max(0.0, (1.0 - dist * 0.92)) * 42)
            if alpha > 2:
                r = 4 if dist < 0.45 else 3
                draw.ellipse((x - r, y - r, x + r, y + r), fill=(*watermark_color, alpha))
    return Image.alpha_composite(base, layer)


def _draw_confetti(base: Image.Image) -> Image.Image:
    """Draw tasteful festive confetti ribbons in the top-right corner."""
    w, h = base.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    pieces = [
        (745, 18, 18, 8, 25, (253, 224, 71, 225)),
        (795, 52, 16, 7, -32, (255, 255, 255, 200)),
        (838, 16, 20, 8, 48, (251, 146, 60, 220)),
        (882, 68, 15, 7, -18, (253, 164, 175, 225)),
        (922, 26, 22, 9, 15, (253, 224, 71, 235)),
        (968, 76, 17, 7, -45, (255, 255, 255, 210)),
        (1015, 34, 19, 8, 32, (251, 146, 60, 230)),
        (1054, 72, 14, 6, -24, (253, 224, 71, 210)),
        (855, 108, 16, 7, 62, (253, 224, 71, 195)),
        (935, 118, 18, 8, -28, (253, 164, 175, 215)),
        (995, 138, 20, 8, 22, (253, 224, 71, 210)),
        (1042, 118, 16, 7, 52, (255, 255, 255, 195)),
        (772, 88, 14, 6, -55, (251, 146, 60, 185)),
        (1038, 185, 17, 7, -15, (255, 255, 255, 185)),
        (898, 158, 14, 6, 40, (251, 146, 60, 185)),
        (962, 178, 15, 7, -42, (253, 224, 71, 175)),
        (825, 142, 12, 6, 18, (253, 164, 175, 185)),
    ]
    for cx, cy, pw, ph, angle, color in pieces:
        tile = Image.new("RGBA", (pw * 3, ph * 3), (0, 0, 0, 0))
        td = ImageDraw.Draw(tile)
        ox, oy = pw, ph
        td.rounded_rectangle((ox, oy, ox + pw, oy + ph), radius=3, fill=color)
        rot = tile.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
        layer.alpha_composite(rot, (cx - rot.width // 2, cy - rot.height // 2))
    return Image.alpha_composite(base, layer)


def _draw_floating_check_tile(
    base: Image.Image,
    cx: int,
    cy: int,
    size: int,
    angle: float,
    tile_color: tuple[int, int, int],
) -> Image.Image:
    """Draw a translucent 3D-style tilted rounded square tile behind foreground elements."""
    pad = 40
    box = size + pad * 2
    tile = Image.new("RGBA", (box, box), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    # Soft drop shadow
    shadow = Image.new("RGBA", (box, box), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((pad + 6, pad + 10, pad + size + 6, pad + size + 10), radius=34, fill=(100, 0, 12, 80))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=14))
    tile = Image.alpha_composite(tile, shadow)

    td = ImageDraw.Draw(tile)
    td.rounded_rectangle(
        (pad, pad, pad + size, pad + size),
        radius=34,
        fill=(*tile_color, 135),
        outline=(255, 255, 255, 70),
        width=2,
    )
    # Subtle embossed checkmark inside the tile
    p1 = (pad + int(size * 0.28), pad + int(size * 0.52))
    p2 = (pad + int(size * 0.45), pad + int(size * 0.68))
    p3 = (pad + int(size * 0.74), pad + int(size * 0.34))
    td.line([p1, p2, p3], fill=(255, 255, 255, 85), width=max(12, size // 9), joint="curve")

    rot = tile.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
    out = base.copy()
    out.alpha_composite(rot, dest=(cx - rot.width // 2, cy - rot.height // 2))
    return out


def _draw_tilted_pill(
    base: Image.Image,
    text: str,
    x: int,
    y: int,
    accent: tuple[int, int, int],
) -> Image.Image:
    """Draw the tilted white status pill (e.g. 'Done') with soft drop shadow."""
    pw, ph = 132, 52
    pad = 30
    canvas = Image.new("RGBA", (pw + pad * 2, ph + pad * 2), (0, 0, 0, 0))

    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((pad + 3, pad + 6, pad + pw + 3, pad + ph + 6), radius=14, fill=(100, 0, 15, 95))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=8))
    canvas = Image.alpha_composite(canvas, shadow)

    cd = ImageDraw.Draw(canvas)
    cd.rounded_rectangle((pad, pad, pad + pw, pad + ph), radius=14, fill=(255, 255, 255, 255))
    font = _load_font(_BOLD_FONT_CANDIDATES, 28)
    bbox = cd.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = pad + (pw - tw) // 2 - bbox[0]
    ty = pad + (ph - th) // 2 - bbox[1] - 1
    cd.text((tx, ty), text, font=font, fill=(*accent, 255))

    rot = canvas.rotate(9, resample=Image.Resampling.BICUBIC, expand=True)
    out = base.copy()
    out.alpha_composite(rot, dest=(x, y))
    return out


def _render_3d_check_badge(
    size: int,
    top_rgb: tuple[int, int, int],
    bottom_rgb: tuple[int, int, int],
) -> Image.Image:
    """Render a glossy 3D-shaded green square badge with a crisp 3D white checkmark."""
    # Draw at 2x supersampling for ultra-clean curves
    s = size * 2
    badge = Image.new("RGBA", (s, s), (0, 0, 0, 0))

    # Gradient fill inside rounded square
    grad = _diagonal_gradient(s, s, top_rgb, bottom_rgb)
    mask = Image.new("L", (s, s), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((16, 16, s - 16, s - 16), radius=int(s * 0.21), fill=255)
    badge.paste(grad, (0, 0), mask)

    # Subtle top glossy reflection clipped inside the rounded square
    gloss = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gd = ImageDraw.Draw(gloss)
    gd.ellipse((-int(s * 0.1), -int(s * 0.25), int(s * 1.1), int(s * 0.52)), fill=(255, 255, 255, 34))
    gloss_clipped = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gloss_clipped.paste(gloss, (0, 0), mask)
    badge = Image.alpha_composite(badge, gloss_clipped)

    # White checkmark with soft 3D shadow underneath
    p1 = (int(s * 0.27), int(s * 0.53))
    p2 = (int(s * 0.44), int(s * 0.69))
    p3 = (int(s * 0.74), int(s * 0.34))
    stroke = max(24, int(s * 0.13))

    check_shadow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    csd = ImageDraw.Draw(check_shadow)
    csd.line(
        [(p1[0] + 4, p1[1] + 10), (p2[0] + 4, p2[1] + 10), (p3[0] + 4, p3[1] + 10)],
        fill=(5, 70, 30, 120),
        width=stroke,
        joint="curve",
    )
    # Round caps on shadow
    for px, py in (p1, p2, p3):
        r = stroke // 2
        csd.ellipse((px + 4 - r, py + 10 - r, px + 4 + r, py + 10 + r), fill=(5, 70, 30, 120))
    check_shadow = check_shadow.filter(ImageFilter.GaussianBlur(radius=12))
    badge = Image.alpha_composite(badge, check_shadow)

    cd = ImageDraw.Draw(badge)
    cd.line([p1, p2, p3], fill=(255, 255, 255, 255), width=stroke, joint="curve")
    for px, py in (p1, p2, p3):
        r = stroke // 2
        cd.ellipse((px - r, py - r, px + r, py + r), fill=(255, 255, 255, 255))

    return badge.resize((size, size), Image.Resampling.LANCZOS)


def _draw_small_check_circle(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    radius: int,
    circle_color: tuple[int, int, int],
) -> None:
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(*circle_color, 255))
    p1 = (cx - int(radius * 0.42), cy + int(radius * 0.04))
    p2 = (cx - int(radius * 0.10), cy + int(radius * 0.36))
    p3 = (cx + int(radius * 0.45), cy - int(radius * 0.30))
    draw.line([p1, p2, p3], fill=(255, 255, 255, 255), width=max(3, radius // 4), joint="curve")


def generate_payment_banner(
    data: BannerData,
    output_path: str | Path,
    logo_path: str | Path,
) -> Path:
    """Render a high-resolution (1080x1080) Coral-Crimson Payment Confirmed banner."""
    theme_key = _THEME_ALIASES.get(data.theme, data.theme)
    theme = THEMES.get(theme_key, THEMES["coral_red"])
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    resolved_logo = ensure_default_logo(logo_path)

    width, height = 1080, 1080
    img = _diagonal_gradient(width, height, theme.bg_top_left, theme.bg_bottom_right)

    # Soft radial ambient brightness in upper-left
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((-120, -120, 620, 620), fill=(255, 165, 175, 55))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=90))
    img = Image.alpha_composite(img, glow)

    # Background halftone dots & festive confetti
    img = _draw_halftone_dots(img, theme.watermark_color)
    img = _draw_confetti(img)

    # Giant subtle bottom watermark ("SUCCESSFUL")
    wm_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    wm_draw = ImageDraw.Draw(wm_layer)
    wm_font = _load_font(_BOLD_FONT_CANDIDATES, 176)
    wm_draw.text((28, height - 188), "SUCCESSFUL", font=wm_font, fill=(*theme.watermark_color, 52))
    img = Image.alpha_composite(img, wm_layer)

    # Floating translucent 3D check tiles behind foreground
    img = _draw_floating_check_tile(img, cx=542, cy=218, size=142, angle=-26, tile_color=theme.bg_top_left)
    img = _draw_floating_check_tile(img, cx=96, cy=455, size=148, angle=18, tile_color=theme.bg_top_left)

    draw = ImageDraw.Draw(img)

    # ------------------------------------------------------------------
    # Top-Left Task Fun Logo & Brand Title
    # ------------------------------------------------------------------
    logo_x, logo_y, logo_size = 72, 50, 88
    try:
        with Image.open(resolved_logo) as raw_logo:
            logo_rgba = raw_logo.convert("RGBA")
            logo_rgba.thumbnail((logo_size, logo_size), Image.Resampling.LANCZOS)
            logo_canvas = Image.new("RGBA", (logo_size, logo_size), (0, 0, 0, 0))
            lx = (logo_size - logo_rgba.width) // 2
            ly = (logo_size - logo_rgba.height) // 2
            logo_canvas.paste(logo_rgba, (lx, ly), logo_rgba)

            # Subtle soft drop shadow so white/transparent logos pop cleanly
            logo_shadow = Image.new("RGBA", (logo_size + 16, logo_size + 16), (0, 0, 0, 0))
            alpha_ch = logo_canvas.getchannel("A")
            dark_mask = Image.new("RGBA", (logo_size, logo_size), (95, 0, 12, 95))
            dark_mask.putalpha(alpha_ch.point(lambda a: int(a * 0.35)))
            logo_shadow.paste(dark_mask, (10, 12))
            logo_shadow = logo_shadow.filter(ImageFilter.GaussianBlur(radius=4))
            img.alpha_composite(logo_shadow, (logo_x - 8, logo_y - 8))
            img.alpha_composite(logo_canvas, (logo_x, logo_y))
    except Exception:
        draw.rounded_rectangle(
            (logo_x, logo_y, logo_x + logo_size, logo_y + logo_size),
            radius=18,
            fill=(255, 255, 255, 255),
        )

    draw = ImageDraw.Draw(img)
    font_brand = _load_font(_BOLD_FONT_CANDIDATES, 34)
    font_sub = _load_font(_REGULAR_FONT_CANDIDATES, 19)
    draw.text((logo_x + 104, logo_y + 12), "TASK FUN", font=font_brand, fill=(255, 255, 255, 255))
    draw.text((logo_x + 104, logo_y + 52), data.subtitle[:44], font=font_sub, fill=(255, 255, 255, 230))

    # ------------------------------------------------------------------
    # Bold 2-Line Headline + Tilted White "Done" Pill
    # ------------------------------------------------------------------
    head_x, head_y = 74, 174
    font_head = _load_font(_BOLD_FONT_CANDIDATES, 76)
    # Soft text shadow for readability
    shadow_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow_layer)
    sd.text((head_x + 2, head_y + 4), "Payment", font=font_head, fill=(100, 0, 12, 85))
    sd.text((head_x + 2, head_y + 78), "Successful", font=font_head, fill=(100, 0, 12, 85))
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=4))
    img = Image.alpha_composite(img, shadow_layer)

    draw = ImageDraw.Draw(img)
    draw.text((head_x, head_y), "Payment", font=font_head, fill=(255, 255, 255, 255))
    draw.text((head_x, head_y + 74), "Successful", font=font_head, fill=(255, 255, 255, 255))

    # Tilted white "Done" pill right next to "Payment"
    img = _draw_tilted_pill(img, "Done", x=426, y=194, accent=theme.accent)

    # ------------------------------------------------------------------
    # Left Frosted Off-White Payment Card
    # ------------------------------------------------------------------
    card_left, card_top, card_right, card_bottom = 74, 372, 578, 902
    card_w = card_right - card_left
    card_h = card_bottom - card_top

    card_shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    csd = ImageDraw.Draw(card_shadow)
    csd.rounded_rectangle(
        (card_left + 4, card_top + 18, card_right + 4, card_bottom + 24),
        radius=34,
        fill=(90, 0, 12, 95),
    )
    card_shadow = card_shadow.filter(ImageFilter.GaussianBlur(radius=22))
    img = Image.alpha_composite(img, card_shadow)

    card_grad = _diagonal_gradient(card_w, card_h, theme.card_top, theme.card_bottom)
    card_mask = Image.new("L", (card_w, card_h), 0)
    ImageDraw.Draw(card_mask).rounded_rectangle((0, 0, card_w - 1, card_h - 1), radius=34, fill=255)
    card_img = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
    card_img.paste(card_grad, (0, 0), card_mask)
    img.alpha_composite(card_img, (card_left, card_top))

    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        (card_left, card_top, card_right, card_bottom),
        radius=34,
        outline=(255, 255, 255, 210),
        width=2,
    )

    # Top-right 3 decorative dots inside card (like reference)
    dot_y = card_top + 36
    dot_colors = [(100, 116, 139), (148, 163, 184), theme.accent]
    for i, dc in enumerate(dot_colors):
        dx = card_right - 74 + i * 18
        draw.ellipse((dx - 5, dot_y - 5, dx + 5, dot_y + 5), fill=(*dc, 255))

    # Card Content
    cx = card_left + 38
    max_card_text_w = card_w - 76

    font_greet = _load_font(_BOLD_FONT_CANDIDATES, 22)
    draw.text((cx, card_top + 38), "Payment Recipient,", font=font_greet, fill=(*theme.accent, 255))

    user_font = _fit_text(draw, data.username, _BOLD_FONT_CANDIDATES, max_card_text_w, start_size=36, min_size=22)
    draw.text((cx, card_top + 72), data.username, font=user_font, fill=(*theme.text_dark, 255))

    # Subtle divider
    draw.line((cx, card_top + 130, card_right - 38, card_top + 130), fill=(216, 220, 228, 255), width=2)

    # Withdrawal Amount
    font_label = _load_font(_BOLD_FONT_CANDIDATES, 16)
    draw.text((cx, card_top + 150), "WITHDRAWAL AMOUNT", font=font_label, fill=(*theme.text_muted, 255))

    amt_font = _fit_text(draw, data.amount_display, _BOLD_FONT_CANDIDATES, max_card_text_w, start_size=58, min_size=30)
    draw.text((cx, card_top + 178), data.amount_display, font=amt_font, fill=(*theme.text_dark, 255))

    # Confirmation line + Status
    font_body = _load_font(_REGULAR_FONT_CANDIDATES, 20)
    draw.text((cx, card_top + 266), "We have confirmed and processed", font=font_body, fill=(51, 65, 85, 255))
    draw.text((cx, card_top + 294), "your Task Fun withdrawal.", font=font_body, fill=(51, 65, 85, 255))

    font_status = _load_font(_BOLD_FONT_CANDIDATES, 18)
    _draw_small_check_circle(draw, cx + 10, card_top + 344, 10, theme.check_top)
    draw.text((cx + 28, card_top + 333), "Status: Successful", font=font_status, fill=(*theme.check_bottom, 255))

    # Elevated White Pill at bottom of card (mirroring the phone-number pill in reference)
    pill_l, pill_t, pill_r, pill_b = card_left + 28, card_bottom - 134, card_right - 28, card_bottom - 52
    pill_shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    psd = ImageDraw.Draw(pill_shadow)
    psd.rounded_rectangle((pill_l, pill_t + 6, pill_r, pill_b + 8), radius=41, fill=(15, 23, 42, 34))
    pill_shadow = pill_shadow.filter(ImageFilter.GaussianBlur(radius=10))
    img = Image.alpha_composite(img, pill_shadow)

    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((pill_l, pill_t, pill_r, pill_b), radius=41, fill=(255, 255, 255, 255))

    # Green circle check on left of pill + bold coral-red masked TXN ID
    _draw_small_check_circle(draw, pill_l + 40, (pill_t + pill_b) // 2, 22, theme.check_top)
    txn_label = f"TXN: {data.masked_transaction_id}"
    txn_font = _fit_text(
        draw,
        txn_label,
        _MONO_FONT_CANDIDATES,
        max_width=(pill_r - pill_l) - 102,
        start_size=29,
        min_size=16,
    )
    tb = draw.textbbox((0, 0), txn_label, font=txn_font)
    tw = tb[2] - tb[0]
    th = tb[3] - tb[1]
    tx = pill_l + 72 + (((pill_r - pill_l - 88) - tw) // 2) - tb[0]
    ty = (pill_t + pill_b - th) // 2 - tb[1]
    draw.text((tx, ty), txn_label, font=txn_font, fill=(*theme.accent, 255))

    # Subtle timestamp at bottom of card
    ts = data.timestamp_str or datetime.now(timezone.utc).strftime("%d %b %Y • %H:%M UTC")
    font_ts = _load_font(_REGULAR_FONT_CANDIDATES, 15)
    ts_b = draw.textbbox((0, 0), ts, font=font_ts)
    ts_w = ts_b[2] - ts_b[0]
    draw.text(((card_left + card_right - ts_w) // 2, card_bottom - 34), ts, font=font_ts, fill=(100, 116, 139, 255))

    # ------------------------------------------------------------------
    # Right Smartphone Mockup with 3D Emerald Checkmark Badge
    # ------------------------------------------------------------------
    ph_l, ph_t, ph_r, ph_b = 618, 298, 1002, 1002
    ph_w = ph_r - ph_l
    ph_h = ph_b - ph_t

    phone_shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    phsd = ImageDraw.Draw(phone_shadow)
    phsd.rounded_rectangle((ph_l + 10, ph_t + 22, ph_r + 10, ph_b + 28), radius=58, fill=(85, 0, 10, 120))
    phone_shadow = phone_shadow.filter(ImageFilter.GaussianBlur(radius=24))
    img = Image.alpha_composite(img, phone_shadow)

    draw = ImageDraw.Draw(img)
    # Side buttons
    draw.rounded_rectangle((ph_l - 5, ph_t + 140, ph_l + 2, ph_t + 195), radius=3, fill=(45, 45, 52, 255))
    draw.rounded_rectangle((ph_l - 5, ph_t + 215, ph_l + 2, ph_t + 270), radius=3, fill=(45, 45, 52, 255))
    draw.rounded_rectangle((ph_r - 2, ph_t + 170, ph_r + 5, ph_t + 245), radius=3, fill=(45, 45, 52, 255))

    # Metallic bezel + dark inner border
    draw.rounded_rectangle((ph_l, ph_t, ph_r, ph_b), radius=58, fill=(28, 28, 32, 255), outline=(195, 195, 205, 220), width=3)
    draw.rounded_rectangle((ph_l + 6, ph_t + 6, ph_r - 6, ph_b - 6), radius=52, fill=(12, 12, 16, 255))

    # Phone screen with matching coral-red gradient
    scr_l, scr_t, scr_r, scr_b = ph_l + 16, ph_t + 16, ph_r - 16, ph_b - 16
    scr_w, scr_h = scr_r - scr_l, scr_b - scr_t
    scr_grad = _diagonal_gradient(scr_w, scr_h, theme.bg_top_left, theme.bg_bottom_right)
    scr_mask = Image.new("L", (scr_w, scr_h), 0)
    ImageDraw.Draw(scr_mask).rounded_rectangle((0, 0, scr_w - 1, scr_h - 1), radius=44, fill=255)
    scr_img = Image.new("RGBA", (scr_w, scr_h), (0, 0, 0, 0))
    scr_img.paste(scr_grad, (0, 0), scr_mask)

    # Subtle glossy screen highlight
    sheen = Image.new("RGBA", (scr_w, scr_h), (0, 0, 0, 0))
    shd = ImageDraw.Draw(sheen)
    shd.polygon([(0, 0), (int(scr_w * 0.72), 0), (int(scr_w * 0.22), int(scr_h * 0.55)), (0, int(scr_h * 0.42))], fill=(255, 255, 255, 24))
    scr_img.paste(Image.alpha_composite(scr_img, sheen), (0, 0), scr_mask)
    img.alpha_composite(scr_img, (scr_l, scr_t))

    draw = ImageDraw.Draw(img)
    # Dynamic Island pill at top of phone screen
    di_w, di_h = 104, 24
    di_x = (scr_l + scr_r - di_w) // 2
    di_y = scr_t + 16
    draw.rounded_rectangle((di_x, di_y, di_x + di_w, di_y + di_h), radius=12, fill=(14, 14, 18, 255))

    # Glossy 3D Green Checkmark Badge centered on phone screen
    badge_size = 188
    badge_x = (scr_l + scr_r - badge_size) // 2
    badge_y = (scr_t + scr_b - badge_size) // 2 - 22

    badge_shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    bsd = ImageDraw.Draw(badge_shadow)
    bsd.rounded_rectangle(
        (badge_x + 12, badge_y + 18, badge_x + badge_size - 4, badge_y + badge_size + 14),
        radius=38,
        fill=(60, 0, 10, 95),
    )
    badge_shadow = badge_shadow.filter(ImageFilter.GaussianBlur(radius=16))
    img = Image.alpha_composite(img, badge_shadow)

    badge_img = _render_3d_check_badge(badge_size, theme.check_top, theme.check_bottom)
    img.alpha_composite(badge_img, (badge_x, badge_y))

    draw = ImageDraw.Draw(img)
    # Clean status text below green check inside phone screen
    font_scr_title = _load_font(_BOLD_FONT_CANDIDATES, 24)
    scr_title = "Verified Payment"
    stb = draw.textbbox((0, 0), scr_title, font=font_scr_title)
    st_w = stb[2] - stb[0]
    draw.text(((scr_l + scr_r - st_w) // 2, badge_y + badge_size + 26), scr_title, font=font_scr_title, fill=(255, 255, 255, 245))

    # Home indicator bar at bottom of phone screen
    hb_w = 112
    draw.rounded_rectangle(
        ((scr_l + scr_r - hb_w) // 2, scr_b - 20, (scr_l + scr_r + hb_w) // 2, scr_b - 14),
        radius=3,
        fill=(255, 255, 255, 160),
    )

    # Subtle bottom-left footer text on canvas
    font_footer = _load_font(_REGULAR_FONT_CANDIDATES, 17)
    draw.text((76, height - 48), data.footer_text[:58], font=font_footer, fill=(255, 255, 255, 210))

    img.convert("RGB").save(out_path, format="PNG", optimize=True)
    return out_path
