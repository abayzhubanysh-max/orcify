"""«Зертхана» схемалары: егіз, детектив, экспериментатор, виртуалды сатып алушылар, кеңес.

``*Schema`` модельдері — LLM толтыратын Structured Outputs. Қалған сандарды код есептейді.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.scenario import ScenarioChange
from app.schemas.text import OptionalText

# Модель түсіндірмесінде сан болмайды: сандарды тек код көрсетеді.
# llama.cpp үлгі берілсе max_length шегін елемейді, сондықтан ұзындық үлгінің өзінде.
NO_DIGITS = r"^[^0-9\n]{20,600}$"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- Цифрлық егіз (Монте-Карло) ---


class FuturesRequest(Strict):
    changes: list[ScenarioChange] = Field(default_factory=list, max_length=5)


class FutureBand(BaseModel):
    month: str
    low: float
    middle: float
    high: float


class FutureSet(BaseModel):
    bands: list[FutureBand]
    # Қалдық кемінде бір айда минусқа кеткен нұсқалар саны.
    shortfalls: int
    # Сызуға арналған алғашқы нұсқалар: айлар бойынша қалдық.
    samples: list[list[float]]


class FuturesResult(BaseModel):
    runs: int
    history_months: int
    before: FutureSet
    after: FutureSet


# --- Детектив ---


class SuspectKind(StrEnum):
    PAYMENTS = "payments"
    AVERAGE = "average"
    CUSTOMER = "customer"
    EXPENSE = "expense"


class SuspectStatus(StrEnum):
    CONFIRMED = "confirmed"
    PARTIAL = "partial"
    REJECTED = "rejected"


class Suspect(BaseModel):
    kind: SuspectKind
    title: str
    before: float
    after: float
    # Таза нәтижеге әсері, теңге: теріс — азайтты.
    effect: float
    share: float
    status: SuspectStatus


class DetectiveReport(BaseModel):
    month: str
    # Тергеуге болатын айлар.
    months: list[str]
    compared_months: list[str]
    net_before: float
    net_after: float
    change: float
    # Өзгеріс тым аз болса, күдіктілер ізделмейді.
    meaningful: bool
    # Нәтиже алдыңғы айлардың ең төменгі-ең жоғарғы шегінде ме; тарих аз болса — null.
    usual: bool | None
    suspects: list[Suspect]


class DetectiveStorySchema(Strict):
    story: str = Field(min_length=20, max_length=600, pattern=NO_DIGITS, description="Не болғаны, 2–3 сөйлем, сансыз")
    # Ұзындық шегі модельдің шексіз қайталауын тоқтатады.
    checks: list[Annotated[str, Field(min_length=1, max_length=200)]] = Field(min_length=1, max_length=3, description="Себепті растау үшін иесі не тексеруі керек")


# --- Экспериментатор ---


class QuestionRequest(Strict):
    question: str = Field(min_length=3, max_length=600)


class ExperimentDraftSchema(Strict):
    title: str = Field(min_length=1, max_length=80)
    variant_a: str = Field(min_length=1, max_length=120, description="Қазіргі күй")
    variant_b: str = Field(min_length=1, max_length=120, description="Тексерілетін бір ғана өзгеріс")
    metric: str = Field(min_length=1, max_length=80, description="Күн сайын өлшенетін бір көрсеткіш")
    caution: str = Field(max_length=240, description="Нәтижені бұрмалауы мүмкін нәрсе")


class PlanRequest(Strict):
    daily_mean: float = Field(gt=0, le=1e12)
    daily_sd: float = Field(gt=0, le=1e12)
    effect_pct: float = Field(ge=1, le=100)


class ExperimentPlan(BaseModel):
    days: int
    feasible: bool


class ExperimentCreate(PlanRequest):
    title: str = Field(min_length=1, max_length=80)
    variant_a: str = Field(min_length=1, max_length=120)
    variant_b: str = Field(min_length=1, max_length=120)
    metric: str = Field(min_length=1, max_length=80)
    caution: str = Field(default="", max_length=240)
    start: date


class Variant(StrEnum):
    A = "A"
    B = "B"


class ExperimentDay(BaseModel):
    day: date
    variant: Variant
    value: float | None = None


class ExperimentVerdict(StrEnum):
    BETTER = "better"
    WORSE = "worse"
    UNCLEAR = "unclear"
    TOO_LITTLE = "too_little"


class ExperimentOutcome(BaseModel):
    verdict: ExperimentVerdict
    pairs: int
    mean_a: float | None = None
    mean_b: float | None = None
    difference: float | None = None
    low: float | None = None
    high: float | None = None
    p_value: float | None = None


class Experiment(ExperimentCreate):
    id: str = Field(pattern=r"^[0-9a-f]{32}$")
    created_at: datetime
    schedule: list[ExperimentDay]
    finished: bool = False
    outcome: ExperimentOutcome | None = None


class ExperimentBook(BaseModel):
    items: list[Experiment] = Field(default_factory=list)


class ExperimentValues(Strict):
    values: list[float | None] = Field(max_length=100)
    finish: bool = False


# --- Виртуалды сатып алушылар ---


class Persona(BaseModel):
    id: int
    segment: str
    age: int
    budget: str
    habit: str


class Choice(StrEnum):
    YES = "yes"
    MAYBE = "maybe"
    NO = "no"


class ReactionSchema(Strict):
    id: int
    choice: Choice
    reason: str = Field(min_length=1, max_length=140)


class ReactionsSchema(Strict):
    reactions: list[ReactionSchema] = Field(min_length=1, max_length=10)


class OfferRequest(Strict):
    offer: str = Field(min_length=3, max_length=1200)
    batch: int = Field(ge=0, le=4)


class CustomerReaction(BaseModel):
    persona: Persona
    choice: Choice
    reason: str


# --- Директорлар кеңесі ---


class CouncilRole(StrEnum):
    FINANCE = "finance"
    MARKETING = "marketing"
    LEGAL = "legal"


class Stance(StrEnum):
    FOR = "for"
    AGAINST = "against"
    DEPENDS = "depends"


class OpinionSchema(Strict):
    stance: Stance
    argument: str = Field(min_length=1, max_length=400)
    reply: OptionalText = Field(max_length=240, description="Алдыңғы пікірге жауап немесе null")


class Opinion(OpinionSchema):
    role: CouncilRole


class CouncilRequest(QuestionRequest):
    role: CouncilRole
    report_id: str | None = None
    previous: list[Opinion] = Field(default_factory=list, max_length=6)


class VerdictRequest(QuestionRequest):
    opinions: list[Opinion] = Field(min_length=2, max_length=6)


class Decision(StrEnum):
    DO = "do"
    TEST = "test"
    WAIT = "wait"


class CouncilVerdictSchema(Strict):
    decision: Decision = Field(description="do — істеу, test — аз көлемде тексеру, wait — әзірге істемеу")
    reason: str = Field(min_length=1, max_length=400)
    main_risk: str = Field(min_length=1, max_length=240)
    first_step: str = Field(min_length=1, max_length=240)
