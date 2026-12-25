"""Код салатын пост үлгілері: фотосыз, сыртқы суретсіз, лицензия талабынсыз.

Әр үлгі екі бөліктен тұрады: ``art`` фонды салады (бір рет, кэштеледі),
``text`` модель мәтінін сол фондағы бос аймаққа сыйдырады.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Final

from PIL import Image, ImageDraw, ImageFont

from app.core.post_canvas import (
    HEIGHT,
    RGB,
    WIDTH,
    _clean,
    _ellipsize,
    _Fonts,
    _text_width,
    _vertical_gradient,
    _wrap,
)
from app.schemas.smm import PostCopySchema, PostTemplate

SCALE: Final = 2  # фон екі есе үлкен салынып, кішірейтіледі: жиектері тегіс шығады
MARGIN: Final = 84
INNER: Final = WIDTH - MARGIN * 2
WHITE: Final[RGB] = (255, 255, 255)
SANS: Final = "Montserrat"
TALL: Final = "Oswald"
SERIF: Final = "PlayfairDisplay"


# --- мәтін ------------------------------------------------------------------------


@dataclass(frozen=True)
class Block:
    font: ImageFont.FreeTypeFont
    lines: list[str]
    size: int
    step: int

    @property
    def height(self) -> int:
        return round(self.size * 1.15) + self.step * (len(self.lines) - 1) if self.lines else 0


def _fit(
    f: _Fonts, family: str, weight: str, texts: list[str], width: int, height: int, start: int, minimum: int,
    lead: float = 1.18,
) -> list[Block]:
    """Мәтіндерді бір өлшеммен берілген аймаққа сыйдырады; ең кіші өлшемде де сыймаса, қысқартады."""
    size = start
    while True:
        font = f.get(family, weight, size)
        blocks = [Block(font, _wrap(font, text, width), size, round(size * lead)) for text in texts]
        fits = sum(b.height for b in blocks) <= height
        if fits and all(_text_width(font, line) <= width for b in blocks for line in b.lines):
            return blocks
        if size <= minimum:
            break
        size = max(minimum, size - 4)
    room = max(1, height // (round(size * lead) * len(texts)))
    cut = []
    for b in blocks:
        lines = b.lines if len(b.lines) <= room else [*b.lines[: room - 1], " ".join(b.lines[room - 1 :])]
        cut.append(Block(b.font, [_ellipsize(b.font, line, width) for line in lines], b.size, b.step))
    return cut


def _put(canvas: Image.Image, block: Block, x: int, y: int, fill: RGB, center: bool = False) -> int:
    draw = ImageDraw.Draw(canvas)
    for i, line in enumerate(block.lines):
        draw.text((x, y + round(block.size * 0.92) + i * block.step), line, font=block.font, fill=fill,
                  anchor="ms" if center else "ls")
    return y + block.height


def _line(
    canvas: Image.Image, f: _Fonts, text: str, x: int, y: int, fill: RGB, *, size: int = 32, width: int = INNER,
    weight: str = "SemiBold", center: bool = False,
) -> int:
    if not text:
        return y
    return _put(canvas, _fit(f, SANS, weight, [text], width, round(size * 1.2), size, 20)[0], x, y, fill, center)


def _heading(
    canvas: Image.Image, f: _Fonts, c: PostCopySchema, x: int, y: int, colors: tuple[RGB, RGB], *, width: int,
    height: int, start: int, family: str = SANS, weight: str = "ExtraBold", center: bool = False, upper: bool = False,
) -> int:
    texts = [_clean(c.headline), _clean(c.headline_accent)]
    if upper:
        texts = [t.upper() for t in texts]
    for block, color in zip(_fit(f, family, weight, texts, width, height, start, 40), colors, strict=True):
        y = _put(canvas, block, x, y, color, center)
    return y


def _body(
    canvas: Image.Image, f: _Fonts, c: PostCopySchema, x: int, y: int, fill: RGB, *, width: int, height: int,
    center: bool = False,
) -> int:
    text = _clean(c.subtitle)
    return _put(canvas, _fit(f, SANS, "Medium", [text], width, height, 40, 26, 1.35)[0], x, y, fill, center) if text else y


def _button(
    canvas: Image.Image, f: _Fonts, text: str | None, x: int, y: int, fill: RGB, ink: RGB, *, width: int = INNER,
    center: bool = False,
) -> None:
    label = _clean(text)
    if not label:
        return
    block = _fit(f, SANS, "Bold", [label], width - 88, 42, 34, 20)[0]
    w = _text_width(block.font, block.lines[0]) + 88
    left = x - w // 2 if center else x
    layer = Image.new("L", (w * SCALE, 84 * SCALE), 0)
    ImageDraw.Draw(layer).rounded_rectangle((0, 0, w * SCALE - 1, 84 * SCALE - 1), radius=42 * SCALE, fill=255)
    canvas.paste(fill + (255,), (left, y), layer.resize((w, 84), Image.Resampling.LANCZOS))
    ImageDraw.Draw(canvas).text((left + w // 2, y + 42), block.lines[0], font=block.font, fill=ink, anchor="mm")


# --- фон --------------------------------------------------------------------------


class Art:
    """1080×1350 координатасымен екі есе үлкен кенепке салады."""

    def __init__(self, top: RGB, bottom: RGB | None = None) -> None:
        size = (WIDTH * SCALE, HEIGHT * SCALE)
        self.image = _vertical_gradient(size, top + (255,), (bottom or top) + (255,))
        self.draw = ImageDraw.Draw(self.image)

    def circle(self, x: float, y: float, r: float, fill: RGB | None = None, line: RGB | None = None, w: float = 0) -> None:
        self.draw.ellipse([v * SCALE for v in (x - r, y - r, x + r, y + r)], fill=fill, outline=line, width=round(w * SCALE))

    def ellipse(self, box: tuple[float, float, float, float], fill: RGB) -> None:
        self.draw.ellipse([v * SCALE for v in box], fill=fill)

    def box(self, box: tuple[float, float, float, float], fill: RGB, r: float = 0) -> None:
        self.draw.rounded_rectangle([v * SCALE for v in box], radius=r * SCALE, fill=fill)

    def shape(self, points: list[tuple[float, float]], fill: RGB) -> None:
        self.draw.polygon([(x * SCALE, y * SCALE) for x, y in points], fill=fill)

    def line(self, points: list[tuple[float, float]], fill: RGB, w: float) -> None:
        self.draw.line([(x * SCALE, y * SCALE) for x, y in points], fill=fill, width=round(w * SCALE), joint="curve")

    def done(self) -> Image.Image:
        return self.image.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)


def _hill(art: Art, base: float, swing: float, period: float, phase: float, fill: RGB) -> None:
    ridge = [(float(x), base + swing * math.sin(x / period + phase) + swing * 0.4 * math.sin(x / period * 2.3 + phase))
             for x in range(0, WIDTH + 1, 6)]
    art.shape([*ridge, (WIDTH, HEIGHT), (0, HEIGHT)], fill)


# Дала: таңғы аспан, күн, төбелер және киіз үй.
def _dala_art() -> Image.Image:
    # Мәтін тұратын жоғарғы бөлік көк қалады, таң көкжиекте ғана атады.
    art = Art((9, 74, 150))
    art.image.alpha_composite(_vertical_gradient((WIDTH * SCALE, 760 * SCALE), (9, 74, 150, 255), (44, 112, 172, 255)))
    dawn = _vertical_gradient((WIDTH * SCALE, 260 * SCALE), (44, 112, 172, 255), (255, 206, 120, 255))
    art.image.alpha_composite(dawn, (0, 700 * SCALE))
    art.circle(770, 900, 220, (255, 224, 150))
    art.circle(770, 900, 150, (255, 246, 214))
    _hill(art, 900, 34, 190, 0.4, (72, 140, 120))
    _hill(art, 985, 40, 240, 2.2, (32, 104, 88))
    art.shape([(196, 938), (300, 860), (404, 938)], (250, 246, 234))
    art.ellipse((268, 850, 332, 874), (190, 72, 54))
    art.box((200, 934, 400, 1026), (250, 246, 234), 6)
    art.box((200, 934, 400, 950), (190, 72, 54))
    art.box((276, 962, 324, 1026), (120, 58, 44), 4)
    _hill(art, 1050, 26, 300, 4.4, (10, 62, 58))
    return art.done()


def _dala_text(canvas: Image.Image, f: _Fonts, c: PostCopySchema, handle: str) -> None:
    y = _line(canvas, f, _clean(c.kicker), MARGIN, 96, (255, 224, 150), size=36) + 14
    y = _heading(canvas, f, c, MARGIN, y, (WHITE, (255, 224, 150)), width=INNER, height=440, start=124)
    _body(canvas, f, c, MARGIN, y + 20, WHITE, width=820, height=150)
    _button(canvas, f, c.cta, MARGIN, 1124, (255, 224, 150), (10, 62, 58))
    _line(canvas, f, handle, MARGIN, 1246, WHITE)


# Шаңырақ: киіз үйдің төбесі, айналасында уықтар.
def _shanyraq_art() -> Image.Image:
    gold, sky = (255, 206, 84), (0, 126, 148)
    art = Art(sky, (0, 84, 112))
    cx, cy, r = 540, 330, 190
    for i in range(48):
        a = i * math.tau / 48
        art.line([(cx + (r + 22) * math.cos(a), cy + (r + 22) * math.sin(a)),
                  (cx + (r + 74) * math.cos(a), cy + (r + 74) * math.sin(a))], gold, 7)
    art.circle(cx, cy, r, sky, gold, 20)
    # Күлдіреуіштер: үш доғадан екі бағытта айқасады, шеткілері сәл сыртқа иіледі.
    for side in (-1, 0, 1):
        reach = math.sqrt((r - 12) ** 2 - (side * 40) ** 2)
        bow = [(t * reach / 20, side * (54 - 14 * (t / 20) ** 2)) for t in range(-20, 21)]
        art.line([(cx + x, cy + y) for x, y in bow], gold, 11)
        art.line([(cx + y, cy + x) for x, y in bow], gold, 11)
    return art.done()


def _shanyraq_text(canvas: Image.Image, f: _Fonts, c: PostCopySchema, handle: str) -> None:
    mid = WIDTH // 2
    y = _line(canvas, f, _clean(c.kicker), mid, 634, (255, 206, 84), size=34, center=True) + 10
    y = _heading(canvas, f, c, mid, y, (WHITE, (255, 206, 84)), width=INNER, height=300, start=104, family=SERIF,
                 weight="Bold", center=True)
    _body(canvas, f, c, mid, y + 14, WHITE, width=820, height=112, center=True)
    _button(canvas, f, c.cta, mid, 1134, (255, 206, 84), (0, 62, 84), center=True)
    _line(canvas, f, handle, mid, 1252, WHITE, center=True)


# Дастарқан: үстінен қараған кесе және бауырсақ.
def _dastarqan_art() -> Image.Image:
    art = Art((255, 190, 46))
    for i in range(-2, 14):
        art.line([(i * 110, 760), (i * 110 - 340, HEIGHT + 20)], (247, 176, 28), 26)
    cx, cy = 760, 1010
    art.circle(cx + 14, cy + 22, 306, (214, 142, 10))
    art.circle(cx, cy, 306, WHITE)
    art.circle(cx, cy, 262, (226, 236, 244))
    art.circle(cx + 236, cy - 150, 62, None, (22, 84, 140), 26)
    art.circle(cx, cy, 206, (22, 84, 140))
    art.circle(cx, cy, 182, WHITE)
    art.circle(cx, cy, 166, (112, 62, 32))
    # Көбіктен салынған жүрек: x = 16 sin³t, y = 13 cos t − 5 cos 2t − 2 cos 3t − cos 4t.
    for size, milk in ((7.4, (186, 124, 74)), (6.2, (250, 232, 206)), (3.6, (186, 124, 74)), (2.5, (250, 232, 206))):
        art.shape([(cx + size * 16 * math.sin(t) ** 3,
                    cy - size * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)))
                   for t in (i * math.tau / 90 for i in range(90))], milk)
    for x, y in ((150, 930), (306, 880), (216, 1030)):
        art.ellipse((x - 66, y - 44, x + 74, y + 60), (214, 142, 10))
        art.ellipse((x - 70, y - 52, x + 70, y + 48), (196, 112, 40))
        art.ellipse((x - 54, y - 44, x + 40, y + 14), (226, 150, 74))
    return art.done()


def _dastarqan_text(canvas: Image.Image, f: _Fonts, c: PostCopySchema, handle: str) -> None:
    ink, blue = (62, 30, 12), (14, 66, 122)
    _line(canvas, f, handle, MARGIN, 84, ink, size=30)
    y = _line(canvas, f, _clean(c.kicker), MARGIN, 150, blue, size=38, weight="Bold") + 8
    y = _heading(canvas, f, c, MARGIN, y, (ink, blue), width=INNER, height=330, start=122)
    _body(canvas, f, c, MARGIN, y + 16, ink, width=860, height=110)
    _button(canvas, f, c.cta, MARGIN, 1200, ink, WHITE)


# Баға: жұлдызша ішінде үлкен сан.
def _baga_art() -> Image.Image:
    art = Art((222, 26, 40))
    for i in range(24):
        a, b = i * math.tau / 24, (i + 0.5) * math.tau / 24
        art.shape([(540, 660), (540 + 1300 * math.cos(a), 660 + 1300 * math.sin(a)),
                   (540 + 1300 * math.cos(b), 660 + 1300 * math.sin(b))], (204, 16, 32))
    for dx, dy, fill in ((14, 18, (150, 6, 20)), (0, 0, (255, 220, 40))):
        art.shape([(540 + dx + (318 if i % 2 else 276) * math.cos(i * math.pi / 22),
                    660 + dy + (318 if i % 2 else 276) * math.sin(i * math.pi / 22)) for i in range(44)], fill)
    return art.done()


def _baga_text(canvas: Image.Image, f: _Fonts, c: PostCopySchema, handle: str) -> None:
    mid, yellow, ink = WIDTH // 2, (255, 220, 40), (150, 6, 20)
    kicker, title = _clean(c.kicker), _clean(c.headline)
    # Кикер жоқ болса, жұлдызшаға акцент жол шығады.
    big, small = (kicker, f"{title} {_clean(c.headline_accent)}") if kicker else (_clean(c.headline_accent), title)
    block = _fit(f, TALL, "Bold", [small.upper()], INNER, 230, 124, 48)[0]
    _put(canvas, block, mid, 72 + (230 - block.height) // 2, WHITE, center=True)
    price = _fit(f, TALL, "Bold", [big.upper()], 430, 300, 250, 40, 1.1)[0]
    _put(canvas, price, mid, 660 - price.height // 2 - round(price.size * 0.04), ink, center=True)
    _body(canvas, f, c, mid, 1006, WHITE, width=880, height=112, center=True)
    _button(canvas, f, c.cta, mid, 1138, yellow, ink, center=True)
    _line(canvas, f, handle, mid, 1254, WHITE, center=True)


# Шақыру: жыртылатын билет.
def _shaqyru_art() -> Image.Image:
    violet = (104, 40, 214)
    art = Art(violet, (72, 20, 168))
    for i in range(44):
        # Қағаз қиқымдары: орны формуламен, сондықтан сурет әрдайым бірдей.
        x, y, a = (i * 397) % WIDTH, (i * 613) % HEIGHT, i * 1.7
        dx, dy = 15 * math.cos(a), 15 * math.sin(a)
        color = ((255, 210, 63), (255, 122, 162), (120, 226, 214))[i % 3]
        art.line([(x - dx, y - dy), (x + dx, y + dy)], color, 9)
    art.box((94, 146, 1006, 1226), (52, 10, 130), 44)
    art.box((84, 130, 996, 1210), WHITE, 44)
    for x in (84, 996):
        art.circle(x, 930, 40, (82, 27, 184))
    for x in range(146, 940, 30):
        art.box((x, 927, x + 16, 933), (196, 180, 232), 3)
    return art.done()


def _shaqyru_text(canvas: Image.Image, f: _Fonts, c: PostCopySchema, handle: str) -> None:
    ink, violet = (32, 14, 74), (104, 40, 214)
    x, width = 148, 784
    y = _line(canvas, f, _clean(c.kicker), x, 208, violet, size=40, width=width, weight="Bold") + 22
    y = _heading(canvas, f, c, x, y, (ink, violet), width=width, height=410, start=122, family=TALL, weight="Bold",
                 upper=True)
    _body(canvas, f, c, x, y + 20, ink, width=width, height=150)
    _button(canvas, f, c.cta, x, 996, violet, WHITE, width=width)
    _line(canvas, f, handle, x, 1112, ink, width=width)


# Жазба: торкөз дәптер, маркер және қарындаш.
def _jazba_art() -> Image.Image:
    art = Art((252, 253, 255))
    for i in range(0, HEIGHT, 45):
        art.line([(0, i), (WIDTH, i)], (214, 228, 246), 2)
        art.line([(i, 0), (i, HEIGHT)], (214, 228, 246), 2)
    art.line([(120, 0), (120, HEIGHT)], (242, 120, 130), 4)
    for y in range(90, HEIGHT, 195):
        art.circle(58, y, 22, (196, 208, 226))
    ux, uy = math.cos(-0.62), math.sin(-0.62)

    def at(along: float, across: float) -> tuple[float, float]:
        return 690 + along * ux - across * uy, 1262 + along * uy + across * ux

    art.shape([at(70, -34), at(640, -34), at(640, 34), at(70, 34)], (24, 92, 214))
    art.shape([at(70, -12), at(640, -12), at(640, 12), at(70, 12)], (74, 136, 244))
    art.shape([at(0, 0), at(70, -34), at(70, 34)], (244, 206, 160))
    art.shape([at(0, 0), at(24, -12), at(24, 12)], (34, 40, 56))
    return art.done()


def _jazba_text(canvas: Image.Image, f: _Fonts, c: PostCopySchema, handle: str) -> None:
    ink, blue, x, width = (24, 32, 54), (18, 76, 190), 176, 820
    y = _line(canvas, f, _clean(c.kicker), x, 110, blue, size=36, width=width, weight="Bold") + 16
    first, accent = _fit(f, SANS, "ExtraBold", [_clean(c.headline), _clean(c.headline_accent)], width, 430, 112, 40)
    y = _put(canvas, first, x, y, ink) + 8
    draw = ImageDraw.Draw(canvas)
    for i, line in enumerate(accent.lines):
        top = y + i * accent.step + round(accent.size * 0.16)
        right = x + _text_width(accent.font, line) + 16
        draw.polygon([(x - 14, top + 6), (right, top), (right + 6, top + accent.size), (x - 10, top + accent.size + 4)],
                     fill=(255, 226, 64))
    y = _put(canvas, accent, x, y, ink)
    _body(canvas, f, c, x, y + 40, ink, width=width, height=210)
    _button(canvas, f, c.cta, x, 1050, blue, WHITE, width=700)
    _line(canvas, f, handle, x, 1230, ink, width=440)


# Пікір: үлкен сөйлеу бұлты.
def _pikir_art() -> Image.Image:
    art = Art((255, 150, 176), (255, 178, 150))
    art.circle(980, 120, 210, (255, 168, 188))
    art.circle(60, 1290, 260, (255, 196, 172))
    art.box((84, 130, 996, 1000), WHITE, 72)
    art.shape([(176, 980), (340, 980), (176, 1100)], WHITE)
    return art.done()


def _pikir_text(canvas: Image.Image, f: _Fonts, c: PostCopySchema, handle: str) -> None:
    ink, rose, x, width = (66, 14, 40), (200, 24, 78), 152, 776
    ImageDraw.Draw(canvas).text((x - 8, 404), "“", font=f.get(SERIF, "Black", 300), fill=rose, anchor="ls")
    y = _heading(canvas, f, c, x, 326, (ink, rose), width=width, height=380, start=96, weight="Bold")
    _body(canvas, f, c, x, y + 24, ink, width=width, height=160)
    _line(canvas, f, _clean(c.kicker), x, 924, rose, size=30, width=width)
    _button(canvas, f, c.cta, MARGIN, 1130, ink, WHITE)
    _line(canvas, f, handle, MARGIN, 1244, ink)


# Маман: мойынға ілетін бейдж.
def _maman_art() -> Image.Image:
    green, dark = (0, 146, 96), (0, 92, 64)
    art = Art(green, (0, 122, 84))
    art.shape([(330, 0), (420, 0), (576, 250), (504, 250)], dark)
    art.shape([(750, 0), (660, 0), (504, 250), (576, 250)], (178, 240, 92))
    art.box((506, 226, 574, 300), (210, 220, 216), 14)
    art.box((144, 296, 956, 1262), (0, 78, 54), 48)
    art.box((134, 280, 946, 1246), WHITE, 48)
    art.box((460, 306, 620, 332), green, 13)
    art.circle(540, 470, 104, (178, 240, 92))
    art.circle(540, 442, 38, dark)
    art.draw.pieslice([v * SCALE for v in (470, 492, 610, 632)], 180, 360, fill=dark)
    return art.done()


def _maman_text(canvas: Image.Image, f: _Fonts, c: PostCopySchema, handle: str) -> None:
    ink, green, mid, width = (6, 48, 36), (0, 122, 80), WIDTH // 2, 712
    y = _line(canvas, f, _clean(c.kicker), mid, 598, green, size=34, width=width, weight="Bold", center=True) + 6
    y = _heading(canvas, f, c, mid, y, (ink, green), width=width, height=260, start=92, center=True)
    _body(canvas, f, c, mid, y + 14, ink, width=width, height=130, center=True)
    _button(canvas, f, c.cta, mid, 1072, green, WHITE, width=width, center=True)
    _line(canvas, f, handle, mid, 1176, ink, size=30, width=width, center=True)


# Жетістік: баспалдақ және жалау.
def _jetistik_art() -> Image.Image:
    art = Art((18, 52, 214), (12, 34, 160))
    for i in range(5):
        top = 1290 - i * 92
        art.box((i * 216, top, (i + 1) * 216, HEIGHT + 40), (52 + i * 18, 98 + i * 20, 255))
        art.box((i * 216, top, (i + 1) * 216, top + 14), (176, 202, 255))
    art.box((972, 700, 984, 924), WHITE, 5)
    art.shape([(972, 704), (806, 752), (972, 806)], (255, 217, 59))
    return art.done()


def _jetistik_text(canvas: Image.Image, f: _Fonts, c: PostCopySchema, handle: str) -> None:
    yellow = (255, 217, 59)
    _line(canvas, f, handle, MARGIN, 84, WHITE, size=30)
    y, kicker = 140, _clean(c.kicker)
    if kicker:
        y = _put(canvas, _fit(f, TALL, "Bold", [kicker.upper()], INNER, 250, 210, 56)[0], MARGIN, y, yellow) + 8
    y = _heading(canvas, f, c, MARGIN, y, (WHITE, WHITE if kicker else yellow), width=INNER,
                 height=250 if kicker else 420, start=84 if kicker else 124)
    _body(canvas, f, c, MARGIN, y + 16, (214, 226, 255), width=690, height=160)
    _button(canvas, f, c.cta, MARGIN, 1010, yellow, (12, 34, 160))


# Қыс: қарлы төбелер, шыршалар, қар.
def _qys_art() -> Image.Image:
    art = Art((172, 214, 250), (226, 242, 255))
    art.circle(850, 800, 96, (255, 252, 236))
    _hill(art, 900, 40, 210, 1.0, (188, 214, 240))
    _hill(art, 1000, 34, 260, 3.6, (218, 234, 250))
    for x, foot, size in ((120, 1040, 1.0), (260, 1070, 0.7), (930, 1060, 1.15), (790, 1080, 0.75)):
        art.box((x - 11 * size, foot - 20, x + 11 * size, foot + 34 * size), (98, 66, 52))
        for i in range(3):
            top, half = foot - (300 - i * 78) * size, (62 + i * 26) * size
            art.shape([(x, top), (x - half, top + 130 * size), (x + half, top + 130 * size)], (16, 86, 92))
            art.shape([(x, top), (x - half * 0.42, top + 54 * size), (x, top + 44 * size), (x + half * 0.42, top + 54 * size)], WHITE)
    _hill(art, 1110, 24, 230, 5.0, WHITE)
    for i in range(70):
        art.circle((i * 419) % WIDTH, (i * 271) % 1060, 3 + i % 4, WHITE)
    return art.done()


def _qys_text(canvas: Image.Image, f: _Fonts, c: PostCopySchema, handle: str) -> None:
    ink, blue = (10, 40, 92), (0, 82, 196)
    y = _line(canvas, f, _clean(c.kicker), MARGIN, 92, blue, size=36, weight="Bold") + 12
    y = _heading(canvas, f, c, MARGIN, y, (ink, blue), width=INNER, height=400, start=124)
    _body(canvas, f, c, MARGIN, y + 18, ink, width=840, height=120)
    _button(canvas, f, c.cta, MARGIN, 1146, blue, WHITE)
    _line(canvas, f, handle, MARGIN, 1254, ink)


# Сыйлық: лентасы бар қорап.
def _syilyq_art() -> Image.Image:
    wine, gold, cream = (104, 8, 50), (246, 184, 66), (255, 240, 214)
    art = Art((124, 12, 62), (78, 4, 38))
    for i in range(30):
        art.circle(round(math.sin(i * 12.99) * 43758.5 % 1 * WIDTH), 560 + round(math.sin(i * 78.23) * 43758.5 % 1 * 520), 5 + i % 6, ((246, 184, 66), (232, 92, 128), cream)[i % 3])
    art.box((330, 800, 750, 1090), gold, 18)
    art.box((750 - 70, 800, 750, 1090), (224, 156, 40), 18)
    art.box((300, 720, 780, 822), (255, 204, 96), 18)
    art.box((300, 812, 780, 826), wine)
    art.box((494, 720, 586, 1090), cream)
    for side in (-1, 1):
        art.shape([(540, 716), (540 + side * 60, 610), (540 + side * 170, 590), (540 + side * 184, 672), (540 + side * 96, 716)], cream)
        art.shape([(540 + side * 30, 700), (540 + side * 78, 640), (540 + side * 140, 630), (540 + side * 138, 672)], (226, 204, 170))
    art.box((504, 672, 576, 730), (255, 250, 236), 18)
    return art.done()


def _syilyq_text(canvas: Image.Image, f: _Fonts, c: PostCopySchema, handle: str) -> None:
    mid, gold = WIDTH // 2, (255, 204, 96)
    y = _line(canvas, f, _clean(c.kicker), mid, 92, gold, size=36, center=True) + 10
    y = _heading(canvas, f, c, mid, y, (WHITE, gold), width=INNER, height=290, start=112, center=True)
    _body(canvas, f, c, mid, y + 14, (255, 228, 234), width=800, height=110, center=True)
    _button(canvas, f, c.cta, mid, 1142, gold, (78, 4, 38), center=True)
    _line(canvas, f, handle, mid, 1254, WHITE, center=True)


# Сағат: төменгі шетінен шығып тұрған үлкен циферблат.
def _sagat_art() -> Image.Image:
    orange, ink = (255, 104, 40), (58, 18, 4)
    art = Art(orange)
    cx, cy = 700, 1010
    art.circle(cx + 16, cy + 20, 372, (222, 76, 16))
    art.circle(cx, cy, 372, ink)
    art.circle(cx, cy, 340, (255, 248, 238))
    for i in range(60):
        a, long = i * math.tau / 60, i % 5 == 0
        inner = 268 if long else 304
        art.line([(cx + inner * math.cos(a), cy + inner * math.sin(a)), (cx + 318 * math.cos(a), cy + 318 * math.sin(a))],
                 ink if long else (206, 178, 160), 12 if long else 4)
    for angle, length, w, fill in ((-150, 170, 26, ink), (-90, 250, 17, ink), (24, 262, 7, orange)):
        a = math.radians(angle)
        art.line([(cx - 40 * math.cos(a), cy - 40 * math.sin(a)), (cx + length * math.cos(a), cy + length * math.sin(a))], fill, w)
    art.circle(cx, cy, 26, orange)
    return art.done()


def _sagat_text(canvas: Image.Image, f: _Fonts, c: PostCopySchema, handle: str) -> None:
    ink = (58, 18, 4)
    _line(canvas, f, handle, MARGIN, 84, ink, size=30)
    y = _line(canvas, f, _clean(c.kicker), MARGIN, 146, ink, size=36, weight="Bold") + 8
    y = _heading(canvas, f, c, MARGIN, y, (ink, WHITE), width=INNER, height=290, start=118)
    _body(canvas, f, c, MARGIN, y + 14, ink, width=840, height=104)
    _button(canvas, f, c.cta, MARGIN, 1200, ink, WHITE)


# Жеткізу: қала картасы, бағыт сызығы және белгі.
def _jetkizu_art() -> Image.Image:
    lime, ink = (204, 246, 84), (20, 34, 28)
    art = Art((222, 232, 222))
    for i in range(6):
        for j in range(5):
            tone = ((206, 220, 208), (236, 242, 234), (186, 220, 178))[(i * 2 + j) % 3]
            art.box((i * 196 - 40, 600 + j * 156, i * 196 + 128, 600 + j * 156 + 128), tone, 14)
    route = [(142, 1050), (142, 898), (534, 898), (534, 742), (926, 742), (926, 846)]
    art.line(route, WHITE, 34)
    art.line(route, (0, 122, 74), 16)
    for x, y in route[1:-1]:
        art.circle(x, y, 8, (0, 122, 74))
    art.circle(142, 1050, 30, WHITE)
    art.circle(142, 1050, 18, (0, 122, 74))
    art.shape([(926, 880), (866, 776), (986, 776)], (236, 60, 44))
    art.circle(926, 760, 66, (236, 60, 44))
    art.circle(926, 760, 26, WHITE)
    art.shape([(434, 836), (534, 794), (634, 836), (534, 880)], (232, 176, 110))
    art.shape([(434, 836), (534, 880), (534, 990), (434, 944)], (206, 144, 78))
    art.shape([(634, 836), (534, 880), (534, 990), (634, 944)], (182, 120, 60))
    art.shape([(476, 818), (576, 861), (596, 853), (497, 810)], (250, 226, 176))
    art.box((0, -60, WIDTH, 620), lime, 60)
    art.box((0, 1090, WIDTH, HEIGHT + 60), ink, 60)
    return art.done()


def _jetkizu_text(canvas: Image.Image, f: _Fonts, c: PostCopySchema, handle: str) -> None:
    ink, green, lime = (20, 34, 28), (0, 96, 58), (204, 246, 84)
    y = _line(canvas, f, _clean(c.kicker), MARGIN, 84, green, size=36, weight="Bold") + 10
    y = _heading(canvas, f, c, MARGIN, y, (ink, green), width=INNER, height=300, start=116)
    _body(canvas, f, c, MARGIN, y + 14, ink, width=860, height=112)
    _button(canvas, f, c.cta, MARGIN, 1132, lime, ink)
    _line(canvas, f, handle, MARGIN, 1248, WHITE)


# Гүл: төменнен өсіп тұрған қызғалдақтар.
def _gul_art() -> Image.Image:
    art = Art((242, 232, 255), (226, 208, 250))
    tones = ((236, 72, 96), (150, 72, 214), (255, 142, 92))
    for i, (x, top, size) in enumerate(((130, 900, 1.0), (330, 800, 1.2), (560, 880, 1.05), (770, 780, 1.25), (970, 900, 1.0))):
        art.line([(x, top + 60), (x + 14, HEIGHT)], (62, 132, 86), 14)
        for side in (-1, 1):
            art.shape([(x + 10, 1300), (x + side * 60, 1130), (x + side * 104, 1010), (x + side * 92, 1160), (x + 30, 1340)], (82, 160, 104))
        color = tones[i % 3]
        dark, light = tuple(round(v * 0.8) for v in color), tuple(round(v + (255 - v) * 0.3) for v in color)
        w, h = 74 * size, 176 * size
        art.ellipse((x - w, top - h * 0.5, x + w * 0.1, top + h * 0.5), dark)  # type: ignore[arg-type]
        art.ellipse((x - w * 0.1, top - h * 0.5, x + w, top + h * 0.5), dark)  # type: ignore[arg-type]
        art.shape([(x + w * 0.66 * math.sin(t) * (1 - 0.35 * math.cos(t)), top + 6 - h * 0.54 * math.cos(t))
                   for t in (k * math.tau / 60 for k in range(60))], color)
        art.line([(x, top - h * 0.28), (x, top + h * 0.3)], light, 5)  # type: ignore[arg-type]
    return art.done()


def _gul_text(canvas: Image.Image, f: _Fonts, c: PostCopySchema, handle: str) -> None:
    ink, violet, mid = (62, 22, 88), (124, 40, 190), WIDTH // 2
    _line(canvas, f, handle, mid, 82, ink, size=30, center=True)
    y = _line(canvas, f, _clean(c.kicker), mid, 144, violet, size=36, center=True) + 10
    y = _heading(canvas, f, c, mid, y, (ink, violet), width=INNER, height=290, start=116, family=SERIF, weight="Bold",
                 center=True)
    _body(canvas, f, c, mid, y + 14, ink, width=820, height=108, center=True)
    _button(canvas, f, c.cta, mid, 1206, ink, WHITE, center=True)


# Салыстыру: үстінде бұрынғысы, астында қазіргісі.
def _salystyru_art() -> Image.Image:
    art = Art((224, 228, 236))
    art.shape([(0, 640), (WIDTH, 540), (WIDTH, HEIGHT), (0, HEIGHT)], (28, 24, 56))
    art.circle(906, 556, 82, (28, 24, 56))
    art.circle(906, 556, 68, (186, 255, 92))
    art.line([(906, 520), (906, 586)], (28, 24, 56), 13)
    art.shape([(874, 566), (938, 566), (906, 602)], (28, 24, 56))
    return art.done()


def _salystyru_text(canvas: Image.Image, f: _Fonts, c: PostCopySchema, handle: str) -> None:
    ink, lime = (92, 98, 118), (186, 255, 92)
    _line(canvas, f, handle, MARGIN, 84, ink, size=30)
    y = _line(canvas, f, _clean(c.kicker), MARGIN, 160, ink, size=36, weight="Bold") + 10
    _put(canvas, _fit(f, SANS, "ExtraBold", [_clean(c.headline)], INNER, 260, 108, 40)[0], MARGIN, y, ink)
    after = _fit(f, SANS, "ExtraBold", [_clean(c.headline_accent)], INNER, 300, 150, 40)[0]
    y = _put(canvas, after, MARGIN, 700, lime)
    _body(canvas, f, c, MARGIN, y + 20, WHITE, width=860, height=150)
    _button(canvas, f, c.cta, MARGIN, 1204, lime, (28, 24, 56))


# Сабақ: ағаш жақтаулы мектеп тақтасы.
def _sabaq_art() -> Image.Image:
    chalk = (150, 190, 172)
    art = Art((188, 124, 68))
    art.box((34, 34, 1046, 1316), (150, 92, 44), 26)
    art.box((52, 52, 1028, 1298), (24, 72, 58), 14)
    art.line([(640, 1150), (640, 860)], chalk, 6)
    art.line([(640, 1150), (960, 1150)], chalk, 6)
    art.line([(640 + t * 3, 1140 - 230 * (t / 100) ** 2) for t in range(0, 101, 4)], (255, 214, 92), 8)
    art.line([(150, 1080), (290, 1080), (290, 920), (150, 1080)], chalk, 6)
    art.line([(268, 1080), (268, 1058), (290, 1058)], chalk, 5)
    art.circle(440, 1000, 74, None, chalk, 6)
    art.line([(440, 1000), (492, 948)], chalk, 5)
    for x, w, tone in ((760, 74, WHITE), (850, 52, (255, 214, 92)), (918, 60, (244, 140, 150))):
        art.box((x, 1282, x + w, 1300), tone, 9)
    return art.done()


def _sabaq_text(canvas: Image.Image, f: _Fonts, c: PostCopySchema, handle: str) -> None:
    yellow, x, width = (255, 214, 92), 118, 844
    y = _line(canvas, f, _clean(c.kicker), x, 118, yellow, size=36, width=width, weight="Bold") + 12
    y = _heading(canvas, f, c, x, y, (WHITE, yellow), width=width, height=390, start=112)
    _body(canvas, f, c, x, y + 20, (226, 240, 232), width=width, height=150)
    _button(canvas, f, c.cta, x, 1172, yellow, (24, 72, 58), width=480)
    _line(canvas, f, handle, x, 72, (190, 218, 204), size=28, width=width)


# --- тізілім ----------------------------------------------------------------------


@dataclass(frozen=True)
class Design:
    art: Callable[[], Image.Image]
    text: Callable[[Image.Image, _Fonts, PostCopySchema, str], None]


DESIGNS: Final[dict[PostTemplate, Design]] = {
    PostTemplate.DALA: Design(_dala_art, _dala_text),
    PostTemplate.SHANYRAQ: Design(_shanyraq_art, _shanyraq_text),
    PostTemplate.DASTARQAN: Design(_dastarqan_art, _dastarqan_text),
    PostTemplate.BAGA: Design(_baga_art, _baga_text),
    PostTemplate.SHAQYRU: Design(_shaqyru_art, _shaqyru_text),
    PostTemplate.JAZBA: Design(_jazba_art, _jazba_text),
    PostTemplate.PIKIR: Design(_pikir_art, _pikir_text),
    PostTemplate.MAMAN: Design(_maman_art, _maman_text),
    PostTemplate.JETISTIK: Design(_jetistik_art, _jetistik_text),
    PostTemplate.QYS: Design(_qys_art, _qys_text),
    PostTemplate.SYILYQ: Design(_syilyq_art, _syilyq_text),
    PostTemplate.SAGAT: Design(_sagat_art, _sagat_text),
    PostTemplate.JETKIZU: Design(_jetkizu_art, _jetkizu_text),
    PostTemplate.GUL: Design(_gul_art, _gul_text),
    PostTemplate.SALYSTYRU: Design(_salystyru_art, _salystyru_text),
    PostTemplate.SABAQ: Design(_sabaq_art, _sabaq_text),
}


@lru_cache(maxsize=len(DESIGNS))
def _cached_art(template: PostTemplate) -> Image.Image:
    return DESIGNS[template].art()


def draw_art(template: PostTemplate) -> Image.Image:
    """Мәтінсіз фонның көшірмесі: кэштегі түпнұсқа өзгермейді."""
    return _cached_art(template).copy()
