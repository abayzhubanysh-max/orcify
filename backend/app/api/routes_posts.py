"""Awesome Posts: үлгілер, дайын посттар галереясы және Telegram-ға жіберу."""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse, Response

from app.api.deps import get_post_renderer, get_post_store, get_telegram_bot
from app.channels.telegram import TelegramBot
from app.core.post_renderer import TEMPLATES, PostRenderer
from app.core.post_store import PostStore
from app.core.post_renderer import PostRenderError
from app.schemas.smm import PostCopySchema, PostRecord, PostTemplate, TemplateInfo
from app.schemas.telegram import SendPostResponse

router = APIRouter(prefix="/api/posts", tags=["posts"])
CACHE = {"Cache-Control": "public, max-age=86400"}

# UI-дағы үлгілер превьюіне арналған демо-мәтіндер (бұл мазмұн мысалы, модель промпты емес).
PREVIEW_COPY: dict[PostTemplate, dict[str, str | None]] = {
    PostTemplate.COSMOS: {"kicker": None, "headline": "Танысыңыз", "headline_accent": "Orcify командасы",
                          "subtitle": "Біз жергілікті ЖИ-ды бизнеске жұмыс істеуге үйретеміз", "cta": None},
    PostTemplate.NEON: {"kicker": "−30%", "headline": "Қара", "headline_accent": "Жұма",
                        "subtitle": "Жексенбіге дейін жеткізудің барлық тарифтеріне жеңілдік", "cta": "Тапсырыс беру"},
    PostTemplate.SUMMIT: {"kicker": "Orcify құндылықтары", "headline": "Клиент деректері",
                          "headline_accent": "құрылғыдан шықпайды",
                          "subtitle": "Коммерциялық құпияны сеніп тапсыруға болатын ЖИ", "cta": None},
    PostTemplate.DALA: {"kicker": "Ашылды", "headline": "Жаңа кофехана", "headline_accent": "енді сіздің ауданда",
        "subtitle": "Таңғы сағат 8-ден бастап күтеміз", "cta": "Мекенжайды көру"},
    PostTemplate.SHANYRAQ: {"kicker": "Құттықтаймыз", "headline": "Наурыз мейрамы", "headline_accent": "құтты болсын",
        "subtitle": "Әр шаңыраққа береке мен амандық тілейміз", "cta": None},
    PostTemplate.DASTARQAN: {"kicker": "Мәзірде жаңа", "headline": "Балқарағайлы", "headline_accent": "раф кофе",
        "subtitle": "Жылы бауырсақпен бірге дәмі ерекше", "cta": "Дәмін көру"},
    PostTemplate.BAGA: {"kicker": "−30%", "headline": "Барлық", "headline_accent": "кофеге",
        "subtitle": "Тек осы демалыс күндері", "cta": "Тапсырыс беру"},
    PostTemplate.SHAQYRU: {"kicker": "12 қаңтар, сағат 18:00", "headline": "Латте-арт", "headline_accent": "шеберлік сабағы",
        "subtitle": "Бариста болып көргіңіз келсе, бір кеш жеткілікті", "cta": "Орын алу"},
    PostTemplate.JAZBA: {"kicker": "Пайдалы кеңес", "headline": "Кофені үйде", "headline_accent": "қалай сақтау керек",
        "subtitle": "Ауа кірмейтін ыдысқа салып, күн түспейтін жерге қойыңыз", "cta": None},
    PostTemplate.PIKIR: {"kicker": "Тұрақты клиентіміз", "headline": "Таңым осы", "headline_accent": "кофеханадан басталады",
        "subtitle": "Мұнда мені атымнан таниды және сүйікті кофемді біледі", "cta": None},
    PostTemplate.MAMAN: {"kicker": "Жұмысқа шақырамыз", "headline": "Бариста", "headline_accent": "іздейміз",
        "subtitle": "Тәжірибе міндетті емес, өзіміз үйретеміз", "cta": "Өтінім жіберу"},
    PostTemplate.JETISTIK: {"kicker": "1 000", "headline": "кесе кофе", "headline_accent": "бір айда",
        "subtitle": "Бізді таңдағаныңызға рақмет", "cta": "Бізбен бірге болу"},
    PostTemplate.QYS: {"kicker": "Жаңа жылға дейін", "headline": "Қысқы мәзір", "headline_accent": "басталды",
        "subtitle": "Зімбірлі шай мен ыстық шоколад сізді күтеді", "cta": "Мәзірді көру"},
    PostTemplate.SYILYQ: {"kicker": "Ұтыс ойыны", "headline": "Бір айға", "headline_accent": "тегін кофе",
        "subtitle": "Жазбаға пікір қалдырып, ойынға қатысыңыз", "cta": "Қатысу"},
    PostTemplate.SAGAT: {"kicker": "Жұмыс уақыты", "headline": "Енді ерте", "headline_accent": "ашыламыз",
        "subtitle": "Дүйсенбіден бастап таңғы сағат 7-ден күтеміз", "cta": None},
    PostTemplate.JETKIZU: {"kicker": "Қала ішінде", "headline": "Кофені үйге", "headline_accent": "жеткіземіз",
        "subtitle": "Тапсырысты Telegram арқылы қабылдаймыз", "cta": "Тапсырыс беру"},
    PostTemplate.GUL: {"kicker": "Көктемгі ұсыныс", "headline": "Өзіңізге", "headline_accent": "уақыт бөліңіз",
        "subtitle": "Сұлулық салонына алдын ала жазылыңыз", "cta": "Жазылу"},
    PostTemplate.SALYSTYRU: {"kicker": "Бұрын", "headline": "Есепке екі күн", "headline_accent": "бес минут",
        "subtitle": "Қазір есепті Orcify дайындайды", "cta": "Байқап көру"},
    PostTemplate.SABAQ: {"kicker": "Жаңа топ", "headline": "Ағылшын тілі", "headline_accent": "нөлден бастап",
        "subtitle": "Сабақ аптасына үш рет, кешкі уақытта", "cta": "Орын алу"},
}
_previews: dict[PostTemplate, bytes] = {}


@router.get("/templates", response_model=list[TemplateInfo])
async def templates() -> list[TemplateInfo]:
    return [
        TemplateInfo(
            id=spec.id,
            title=spec.title,
            use_case=spec.use_case,
            background_url=f"/api/posts/templates/{spec.id.value}/background",
            preview_url=f"/api/posts/templates/{spec.id.value}/preview",
            credit=spec.credit,
        )
        for spec in TEMPLATES.values()
    ]


@router.get("/templates/{template}/background")
async def template_background(
    template: PostTemplate, renderer: Annotated[PostRenderer, Depends(get_post_renderer)]
) -> Response:
    path = renderer.background_path(template)
    if path is None:
        return Response(await asyncio.to_thread(renderer.background_png, template), media_type="image/png", headers=CACHE)
    if not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="background missing")
    return FileResponse(path, media_type="image/jpeg", headers=CACHE)


@router.get("/templates/{template}/preview")
async def template_preview(
    template: PostTemplate, renderer: Annotated[PostRenderer, Depends(get_post_renderer)]
) -> Response:
    """Үлгідегі пост мысалы (бір рет рендерленеді және жадта кэштеледі)."""
    if template not in _previews:
        content = PostCopySchema.model_validate(
            {**PREVIEW_COPY[template], "template": template, "handle": "@orcify", "caption": "", "hashtags": []}
        )
        try:
            _previews[template] = await asyncio.to_thread(renderer.render, template, content)
        except PostRenderError:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="template assets missing") from None
    return Response(_previews[template], media_type="image/png", headers=CACHE)


@router.get("", response_model=list[PostRecord])
async def list_posts(store: Annotated[PostStore, Depends(get_post_store)]) -> list[PostRecord]:
    return store.list()


@router.get("/{post_id}.png")
async def post_image(post_id: str, store: Annotated[PostStore, Depends(get_post_store)]) -> FileResponse:
    path = store.png_path(post_id)
    if path is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="post not found")
    return FileResponse(path, media_type="image/png", filename=f"orcify_post_{post_id[:8]}.png", headers=CACHE)


@router.post("/{post_id}/telegram", response_model=SendPostResponse)
async def send_to_telegram(
    post_id: str,
    store: Annotated[PostStore, Depends(get_post_store)],
    bot: Annotated[TelegramBot | None, Depends(get_telegram_bot)],
) -> SendPostResponse:
    if store.get(post_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="post not found")
    if bot is None or not bot.configured:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="telegram bot not configured")
    sent = await bot.send_post(post_id)
    return SendPostResponse(sent=sent, linked_chats=bot.status().linked_chats)
