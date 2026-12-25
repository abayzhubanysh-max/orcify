"""Awesome Posts — Instagram-посттарының детерминистік рендері (Pillow).

Модель ештеңе салмайды: ол тек мәтіндерді қайтарады (``PostCopySchema``),
ал бұл модуль оларды үлгіге салады: үш үлгінің фоны — фото (``backend/assets/background``),
қалғандарының суретін код салады (``post_designs``).
Бірдей кіріс -> бірдей PNG (генеративті графикасыз және желісіз).
"""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Final

from PIL import Image, ImageDraw

from app.core.post_canvas import (
    HEIGHT,
    WIDTH,
    PostRenderError,
    _arrow,
    _clean,
    _cover,
    _dots,
    _draw_text,
    _fit_size,
    _Fonts,
    _handle,
    _horizontal_gradient,
    _pill,
    _shade,
    _star_emblem,
    _text_width,
    _wrap_fit,
)
from app.core.post_designs import DESIGNS, draw_art
from app.schemas.smm import PostCopySchema, PostTemplate

__all__ = ["HEIGHT", "TEMPLATES", "WIDTH", "PostRenderError", "PostRenderer", "TemplateSpec"]


@dataclass(frozen=True)
class TemplateSpec:
    id: PostTemplate
    title: str
    use_case: str
    background: str | None  # None — фонды код салады
    # Фонды кадрлаудың тік фокусы (0 — жоғарғы жағы, 1 — төменгі жағы).
    focus_y: float
    credit: str


TEMPLATES: Final[dict[PostTemplate, TemplateSpec]] = {
    PostTemplate.COSMOS: TemplateSpec(
        PostTemplate.COSMOS,
        "Cosmos",
        "Анонс, команданы таныстыру, үлкен жаңалық",
        "cosmos.jpg",
        0.85,
        "Unsplash",
    ),
    PostTemplate.NEON: TemplateSpec(
        PostTemplate.NEON,
        "Neon",
        "Өнімді іске қосу, акция, жеңілдік, промокод",
        "neon.jpg",
        0.5,
        "Unsplash",
    ),
    PostTemplate.SUMMIT: TemplateSpec(
        PostTemplate.SUMMIT,
        "Summit",
        "Дәйексөз, компания құндылықтары, іс-шара",
        "summit.jpg",
        0.6,
        "Unsplash",
    ),
    PostTemplate.DALA: TemplateSpec(PostTemplate.DALA, "Дала", "Ашылу, жаңа мекенжай, жақсы жаңалық", None, 0, "Orcify"),
    PostTemplate.SHANYRAQ: TemplateSpec(PostTemplate.SHANYRAQ, "Шаңырақ", "Мереке, құттықтау, алғыс айту", None, 0, "Orcify"),
    PostTemplate.DASTARQAN: TemplateSpec(PostTemplate.DASTARQAN, "Дастарқан", "Кофехана, тағам, мәзірдегі жаңа өнім", None, 0, "Orcify"),
    PostTemplate.BAGA: TemplateSpec(PostTemplate.BAGA, "Баға", "Үлкен жеңілдік, арнайы баға", None, 0, "Orcify"),
    PostTemplate.SHAQYRU: TemplateSpec(PostTemplate.SHAQYRU, "Шақыру", "Іс-шара, шеберлік сабағы, тіркелу", None, 0, "Orcify"),
    PostTemplate.JAZBA: TemplateSpec(PostTemplate.JAZBA, "Жазба", "Пайдалы кеңес, нұсқаулық, жиі сұрақ", None, 0, "Orcify"),
    PostTemplate.PIKIR: TemplateSpec(PostTemplate.PIKIR, "Пікір", "Клиент пікірі, алғыс хат", None, 0, "Orcify"),
    PostTemplate.MAMAN: TemplateSpec(PostTemplate.MAMAN, "Маман", "Бос жұмыс орны, жаңа қызметкер", None, 0, "Orcify"),
    PostTemplate.JETISTIK: TemplateSpec(PostTemplate.JETISTIK, "Жетістік", "Нәтиже, сан, мерейтой", None, 0, "Orcify"),
    PostTemplate.QYS: TemplateSpec(PostTemplate.QYS, "Қыс", "Жаңа жыл, қысқы ұсыныс, маусым басы", None, 0, "Orcify"),
    PostTemplate.SYILYQ: TemplateSpec(PostTemplate.SYILYQ, "Сыйлық", "Ұтыс ойыны, сыйлық, бонус", None, 0, "Orcify"),
    PostTemplate.SAGAT: TemplateSpec(PostTemplate.SAGAT, "Сағат", "Жұмыс уақыты, соңғы күн, еске салу", None, 0, "Orcify"),
    PostTemplate.JETKIZU: TemplateSpec(PostTemplate.JETKIZU, "Жеткізу", "Жеткізу қызметі, жаңа бағыт", None, 0, "Orcify"),
    PostTemplate.GUL: TemplateSpec(PostTemplate.GUL, "Гүл", "Сұлулық салоны, гүл, нәзік құттықтау", None, 0, "Orcify"),
    PostTemplate.SALYSTYRU: TemplateSpec(PostTemplate.SALYSTYRU, "Салыстыру", "Бұрын және қазір, екі нұсқаны салыстыру", None, 0, "Orcify"),
    PostTemplate.SABAQ: TemplateSpec(PostTemplate.SABAQ, "Сабақ", "Курс, оқу орталығы, жаңа топ", None, 0, "Orcify"),
}


# --- рендерер -------------------------------------------------------------------


def _png(canvas: Image.Image) -> bytes:
    out = BytesIO()
    canvas.convert("RGB").save(out, format="PNG", compress_level=6)
    return out.getvalue()


class PostRenderer:
    def __init__(self, assets_dir: Path, default_handle: str = "@orcify") -> None:
        self._backgrounds = assets_dir / "background"
        self._fonts = _Fonts(assets_dir / "fonts")
        self._default_handle = default_handle

    def background_path(self, template: PostTemplate) -> Path | None:
        """Фондық фото; ``None`` — фонды код салады."""
        name = TEMPLATES[template].background
        return None if name is None else self._backgrounds / name

    def background_png(self, template: PostTemplate) -> bytes:
        """Код салатын үлгінің мәтінсіз фоны."""
        return _png(draw_art(template))

    def render(self, template: PostTemplate, content: PostCopySchema) -> bytes:
        spec = TEMPLATES[template]
        handle = _handle(content.handle) or self._default_handle
        path = self.background_path(template)
        if path is None:
            canvas = draw_art(template)
            DESIGNS[template].text(canvas, self._fonts, content, handle)
            return _png(canvas)
        try:
            with Image.open(path) as source:
                canvas = _cover(source.convert("RGB"), spec.focus_y)
        except OSError:
            raise PostRenderError("background_missing") from None

        if template is PostTemplate.COSMOS:
            self._cosmos(canvas, content, handle)
        elif template is PostTemplate.NEON:
            self._neon(canvas, content, handle)
        else:
            self._summit(canvas, content, handle)

        return _png(canvas)

    # Cosmos: эмблема, үлкен екі жолды градиентті тақырып, карусель нүктелері.
    def _cosmos(self, canvas: Image.Image, c: PostCopySchema, handle: str) -> None:
        f = self._fonts
        _shade(canvas, (0, 0, WIDTH, 760), (6, 8, 30, 200), (6, 8, 30, 0))
        _shade(canvas, (0, 1050, WIDTH, HEIGHT), (0, 0, 0, 0), (0, 0, 10, 150))
        _star_emblem(canvas, WIDTH // 2, 170, 128)

        y = 300
        kicker = _clean(c.kicker).upper()
        if kicker:
            font = f.get("Montserrat", "SemiBold", 30)
            _draw_text(canvas, kicker, font, (WIDTH // 2, y), align="center", tracking=8, fill=(205, 212, 255, 230))
            y += 70

        line1, line2 = _clean(c.headline).upper(), _clean(c.headline_accent).upper()
        size = min(
            _fit_size(f, "Oswald", "Bold", line1, 940, 230, 90),
            _fit_size(f, "Oswald", "Bold", line2, 940, 230, 90),
        )
        font = f.get("Oswald", "Bold", size)
        box = _draw_text(
            canvas, line1, font, (WIDTH // 2, y), align="center",
            fill=((246, 246, 255, 255), (178, 186, 238, 255)), glow=(150, 165, 255, 120), glow_radius=22,
        )
        box = _draw_text(
            canvas, line2, font, (WIDTH // 2, box[3] + 14), align="center",
            fill=((168, 196, 255, 255), (92, 124, 255, 255)), glow=(70, 110, 255, 170), glow_radius=26,
        )
        subtitle = _clean(c.subtitle)
        if subtitle:
            sub_font, lines = _wrap_fit(f, "Montserrat", "Medium", subtitle, 860, 2, 40, 28)
            sy = box[3] + 46
            for line in lines:
                b = _draw_text(canvas, line, sub_font, (WIDTH // 2, sy), align="center", shadow=True)
                sy = b[3] + 10
        cta = _clean(c.cta)
        if cta:
            font = f.get("Montserrat", "Bold", 30)
            w = _text_width(font, cta) + 90
            _pill(canvas, (WIDTH // 2 - w // 2, 1110, WIDTH // 2 + w // 2, 1182), (255, 255, 255, 40), (255, 255, 255, 190))
            _draw_text(canvas, cta, font, (WIDTH // 2, 1129), align="center")
        _draw_text(canvas, handle, f.get("Montserrat", "Medium", 30), (WIDTH // 2, 1228), align="center",
                   fill=(255, 255, 255, 215))
        _dots(canvas, 1300)

    # Neon: сол жақта күңгірт перде, кикер-жолақ, неонды акцентті тақырып, батырма.
    def _neon(self, canvas: Image.Image, c: PostCopySchema, handle: str) -> None:
        f = self._fonts
        canvas.alpha_composite(_horizontal_gradient((WIDTH, HEIGHT), (8, 4, 24, 225), (8, 4, 24, 60)))
        _shade(canvas, (0, 820, WIDTH, HEIGHT), (8, 4, 24, 0), (8, 4, 24, 235))
        x = 84

        kicker = _clean(c.kicker).upper() or "NEW"
        k_font = f.get("Oswald", "Bold", 52)
        kw = _text_width(k_font, kicker) + 64
        _pill(canvas, (x, 120, x + kw, 204), (255, 43, 214, 255))
        _draw_text(canvas, kicker, k_font, (x + 32, 133), glow=(255, 43, 214, 160), glow_radius=20)
        bar = _horizontal_gradient((360, 6), (255, 43, 214, 255), (41, 240, 255, 255))
        canvas.alpha_composite(bar, (x, 236))

        line1, line2 = _clean(c.headline).upper(), _clean(c.headline_accent).upper()
        size = min(
            _fit_size(f, "Oswald", "Bold", line1, 900, 200, 80),
            _fit_size(f, "Oswald", "Bold", line2, 900, 200, 80),
        )
        font = f.get("Oswald", "Bold", size)
        box = _draw_text(canvas, line1, font, (x, 300), shadow=True)
        box = _draw_text(
            canvas, line2, font, (x, box[3] + 6),
            fill=((41, 240, 255, 255), (122, 92, 255, 255)), glow=(41, 240, 255, 150), glow_radius=24,
        )
        subtitle = _clean(c.subtitle)
        if subtitle:
            sub_font, lines = _wrap_fit(f, "Montserrat", "Medium", subtitle, 820, 3, 40, 28)
            sy = box[3] + 48
            for line in lines:
                b = _draw_text(canvas, line, sub_font, (x, sy), fill=(236, 232, 255, 240), shadow=True)
                sy = b[3] + 12
        cta = _clean(c.cta) or "Толығырақ"
        c_font = f.get("Montserrat", "Bold", 36)
        cw = _text_width(c_font, cta) + 110
        _pill(canvas, (x, 1100, x + cw, 1190), (255, 255, 255, 255))
        _draw_text(canvas, f"{cta}", c_font, (x + 44, 1124), fill=(20, 10, 40, 255))
        _arrow(canvas, x + cw - 58, 1145, (255, 43, 214, 255))
        _draw_text(canvas, handle, f.get("Montserrat", "SemiBold", 30), (x, 1240), fill=(255, 255, 255, 200))

    # Summit: сызықтары бар ашық кикер, төменде серифті тақырып, жылы алтын акцент.
    def _summit(self, canvas: Image.Image, c: PostCopySchema, handle: str) -> None:
        f = self._fonts
        _shade(canvas, (0, 0, WIDTH, 360), (4, 8, 20, 170), (4, 8, 20, 0))
        _shade(canvas, (0, 560, WIDTH, HEIGHT), (4, 8, 20, 0), (4, 8, 20, 245))

        kicker = _clean(c.kicker).upper()
        if kicker:
            k_font = f.get("Montserrat", "SemiBold", 28)
            box = _draw_text(canvas, kicker, k_font, (WIDTH // 2, 112), align="center", tracking=7,
                             fill=(255, 255, 255, 225))
            draw = ImageDraw.Draw(canvas)
            mid = (box[1] + box[3]) // 2
            draw.line((box[0] - 90, mid, box[0] - 26, mid), fill=(255, 255, 255, 160), width=2)
            draw.line((box[2] + 26, mid, box[2] + 90, mid), fill=(255, 255, 255, 160), width=2)

        q_font = f.get("PlayfairDisplay", "Bold", 220)
        _draw_text(canvas, "“", q_font, (WIDTH // 2, 560), align="center", fill=(255, 217, 160, 230))

        h_font, h_lines = _wrap_fit(f, "PlayfairDisplay", "Bold", _clean(c.headline), 900, 2, 92, 56)
        a_font, a_lines = _wrap_fit(f, "PlayfairDisplay", "Bold", _clean(c.headline_accent), 900, 2, h_font.size, 56)
        y = 760
        for line in h_lines:
            b = _draw_text(canvas, line, h_font, (WIDTH // 2, y), align="center", shadow=True)
            y = b[3] + 8
        for line in a_lines:
            b = _draw_text(canvas, line, a_font, (WIDTH // 2, y), align="center",
                           fill=((255, 226, 178, 255), (255, 190, 120, 255)), glow=(255, 180, 90, 90))
            y = b[3] + 8
        subtitle = _clean(c.subtitle)
        if subtitle:
            sub_font, lines = _wrap_fit(f, "Montserrat", "Regular", subtitle, 840, 2, 34, 26)
            y += 26
            for line in lines:
                b = _draw_text(canvas, line, sub_font, (WIDTH // 2, y), align="center", fill=(255, 255, 255, 215))
                y = b[3] + 8
        cta = _clean(c.cta)
        if cta:
            font = f.get("Montserrat", "SemiBold", 28)
            w = _text_width(font, cta) + 80
            top = min(max(y + 30, 1120), 1150)
            _pill(canvas, (WIDTH // 2 - w // 2, top, WIDTH // 2 + w // 2, top + 64), (0, 0, 0, 0), (255, 217, 160, 230))
            _draw_text(canvas, cta, font, (WIDTH // 2, top + 15), align="center", fill=(255, 226, 178, 255))
        _draw_text(canvas, handle, f.get("Montserrat", "Medium", 28), (WIDTH // 2, 1262), align="center",
                   fill=(255, 255, 255, 190))
