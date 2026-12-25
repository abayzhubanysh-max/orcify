"""Посттарға ортақ сурет салу құралдары: қаріп, мәтінді сыйдыру, градиент, батырма."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Final

from PIL import Image, ImageDraw, ImageFilter, ImageFont

WIDTH: Final = 1080
HEIGHT: Final = 1350  # 4:5 — Instagram таспасының негізгі форматы

RGB = tuple[int, int, int]
RGBA = tuple[int, int, int, int]


class PostRenderError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


# --- қаріптер және примитивтер ---------------------------------------------------


class _Fonts:
    def __init__(self, fonts_dir: Path) -> None:
        self._dir = fonts_dir

    def get(self, family: str, weight: str, size: int) -> ImageFont.FreeTypeFont:
        return _load_font(str(self._dir / f"{family}.ttf"), weight, size)


@lru_cache(maxsize=256)
def _load_font(path: str, weight: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        font = ImageFont.truetype(path, size)
    except OSError:
        raise PostRenderError("font_missing") from None
    try:
        font.set_variation_by_name(weight)
    except (OSError, ValueError):
        pass  # осьсіз статикалық қаріп — сол күйінде қолданамыз
    return font


def _text_width(font: ImageFont.FreeTypeFont, text: str, tracking: int = 0) -> int:
    left, _, right, _ = font.getbbox(text)
    return int(right - left) + tracking * max(len(text) - 1, 0)


def _fit_size(fonts: _Fonts, family: str, weight: str, text: str, max_width: int, start: int, minimum: int) -> int:
    size = start
    while size > minimum and _text_width(fonts.get(family, weight, size), text) > max_width:
        size -= 4
    return size


def _wrap(font: ImageFont.FreeTypeFont, text: str, max_width: int) -> list[str]:
    words, lines, current = text.split(), [], ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and _text_width(font, candidate) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def _wrap_fit(
    fonts: _Fonts, family: str, weight: str, text: str, max_width: int, max_lines: int, start: int, minimum: int
) -> tuple[ImageFont.FreeTypeFont, list[str]]:
    size = start
    while True:
        font = fonts.get(family, weight, size)
        lines = _wrap(font, text, max_width)
        if (len(lines) <= max_lines and all(_text_width(font, ln) <= max_width for ln in lines)) or size <= minimum:
            if len(lines) > max_lines:
                lines = lines[: max_lines - 1] + [_ellipsize(font, " ".join(lines[max_lines - 1 :]), max_width)]
            return font, lines
        size -= 2


def _ellipsize(font: ImageFont.FreeTypeFont, text: str, max_width: int) -> str:
    if _text_width(font, text) <= max_width:
        return text
    while text and _text_width(font, text + "…") > max_width:
        text = text[:-1]
    return text.rstrip() + "…"


def _cover(image: Image.Image, focus_y: float) -> Image.Image:
    scale = max(WIDTH / image.width, HEIGHT / image.height)
    resized = image.resize((round(image.width * scale), round(image.height * scale)), Image.Resampling.LANCZOS)
    left = (resized.width - WIDTH) // 2
    top = round((resized.height - HEIGHT) * focus_y)
    return resized.crop((left, top, left + WIDTH, top + HEIGHT)).convert("RGBA")


def _vertical_gradient(size: tuple[int, int], top: RGBA, bottom: RGBA) -> Image.Image:
    width, height = size
    column = Image.new("RGBA", (1, height))
    for y in range(height):
        t = y / max(height - 1, 1)
        column.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)))  # type: ignore[arg-type]
    return column.resize((width, height))


def _horizontal_gradient(size: tuple[int, int], left: RGBA, right: RGBA) -> Image.Image:
    width, height = size
    row = Image.new("RGBA", (width, 1))
    for x in range(width):
        t = x / max(width - 1, 1)
        row.putpixel((x, 0), tuple(round(a + (b - a) * t) for a, b in zip(left, right)))  # type: ignore[arg-type]
    return row.resize((width, height))


def _shade(canvas: Image.Image, box: tuple[int, int, int, int], top: RGBA, bottom: RGBA) -> None:
    x0, y0, x1, y1 = box
    canvas.alpha_composite(_vertical_gradient((x1 - x0, y1 - y0), top, bottom), (x0, y0))


def _text_mask(text: str, font: ImageFont.FreeTypeFont, tracking: int = 0) -> Image.Image:
    left, top, right, bottom = font.getbbox(text)
    width = int(right - left) + tracking * max(len(text) - 1, 0) + 4
    height = int(bottom - top) + 4
    mask = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(mask)
    if tracking == 0:
        draw.text((2 - left, 2 - top), text, font=font, fill=255)
    else:
        x = 2 - left
        for char in text:
            draw.text((x, 2 - top), char, font=font, fill=255)
            x += _text_width(font, char) + tracking
    return mask


def _place(mask: Image.Image, x: int, y: int, align: str) -> tuple[int, int]:
    if align == "center":
        return x - mask.width // 2, y
    if align == "right":
        return x - mask.width, y
    return x, y


def _draw_text(
    canvas: Image.Image,
    text: str,
    font: ImageFont.FreeTypeFont,
    xy: tuple[int, int],
    *,
    fill: RGBA | tuple[RGBA, RGBA] = (255, 255, 255, 255),
    align: str = "left",
    tracking: int = 0,
    glow: RGBA | None = None,
    glow_radius: int = 18,
    shadow: bool = False,
) -> tuple[int, int, int, int]:
    """Жолды (түс немесе тік градиент) қосымша жарқылмен салады. Bbox қайтарады."""
    mask = _text_mask(text, font, tracking)
    x, y = _place(mask, xy[0], xy[1], align)
    pad = glow_radius * 3
    if glow is not None or shadow:
        halo_mask = Image.new("L", (mask.width + pad * 2, mask.height + pad * 2), 0)
        halo_mask.paste(mask, (pad, pad))
        halo_mask = halo_mask.filter(ImageFilter.GaussianBlur(glow_radius if glow else 10))
        color = glow if glow is not None else (0, 0, 0, 150)
        layer = Image.new("RGBA", halo_mask.size, color[:3] + (0,))
        layer.putalpha(halo_mask.point(lambda v: round(v * color[3] / 255)))
        canvas.alpha_composite(layer, (x - pad, y - pad + (0 if glow else 6)))
    if isinstance(fill[0], tuple):
        top, bottom = fill  # type: ignore[misc]
        paint = _vertical_gradient(mask.size, top, bottom)  # type: ignore[arg-type]
    else:
        paint = Image.new("RGBA", mask.size, fill)  # type: ignore[arg-type]
    paint.putalpha(Image.composite(paint.getchannel("A"), Image.new("L", mask.size, 0), mask))
    canvas.alpha_composite(paint, (x, y))
    return x, y, x + mask.width, y + mask.height


def _pill(
    canvas: Image.Image, box: tuple[int, int, int, int], fill: RGBA, outline: RGBA | None = None, width: int = 3
) -> None:
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    radius = (box[3] - box[1]) // 2
    ImageDraw.Draw(layer).rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)
    canvas.alpha_composite(layer)


def _dots(canvas: Image.Image, cy: int, count: int = 10, active: int = 0) -> None:
    draw = ImageDraw.Draw(canvas)
    gap, r = 26, 6
    start = WIDTH // 2 - gap * (count - 1) // 2
    for i in range(count):
        cx = start + i * gap
        color = (255, 255, 255, 255) if i == active else (255, 255, 255, 110)
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=color)


def _arrow(canvas: Image.Image, x: int, cy: int, color: RGBA) -> None:
    draw = ImageDraw.Draw(canvas)
    draw.line((x, cy, x + 30, cy), fill=color, width=5)
    draw.polygon([(x + 34, cy), (x + 20, cy - 12), (x + 20, cy + 12)], fill=color)


def _star_emblem(canvas: Image.Image, cx: int, cy: int, size: int) -> None:
    """Бейтарап эмблема: сақина және жұлдыз (нақты брендтің логотипі емес)."""
    import math

    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    r = size // 2
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 255, 255, 235), width=7)
    points = []
    for i in range(10):
        angle = -math.pi / 2 + i * math.pi / 5
        radius = r * 0.62 if i % 2 == 0 else r * 0.26
        points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    draw.polygon(points, fill=(255, 255, 255, 245))
    glow = layer.filter(ImageFilter.GaussianBlur(14))
    canvas.alpha_composite(glow)
    canvas.alpha_composite(layer)


def _clean(text: str | None) -> str:
    return " ".join((text or "").split())


def _handle(text: str) -> str:
    value = _clean(text).replace(" ", "")
    if not value:
        return ""
    return value if value.startswith("@") else f"@{value}"
