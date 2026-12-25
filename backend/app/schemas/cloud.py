"""Жария сайт шлюзінің келісімшарттары (``app/cloud/gateway.py``)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.finance import ScenarioBaseline
from app.schemas.intent import DomainEnum
from app.schemas.lab import CouncilRequest, QuestionRequest
from app.schemas.smm import PostTemplate


class LiveTaskRequest(BaseModel):
    """Бұлтта тек пост пен жоспар жасалады: шарт пен банк үзіндісі қабылданбайды."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=3, max_length=2000)
    domain: Literal[DomainEnum.SMM, DomainEnum.HR] | None = None
    post_template: PostTemplate | None = None


class LiveScenarioRequest(QuestionRequest):
    baseline: ScenarioBaseline


class LiveCouncilRequest(CouncilRequest):
    baseline: ScenarioBaseline | None = None


class LiveStatus(BaseModel):
    available: bool
    awake: bool = Field(description="Видеокарта қосулы: жауап бірден басталады")


class LiveFile(BaseModel):
    """Дайын сурет ағынның өзімен беріледі: серверде сақталмайды."""

    url: str
    media_type: Literal["image/png"] = "image/png"
    data: str


class PublicBotStatus(BaseModel):
    """Жария боттың байланысы (``app/cloud/telegram.py``). Токені ешқашан қайтарылмайды."""

    username: str | None = None
    connected: bool = False
    waiting: int = 0
    error: str | None = None
