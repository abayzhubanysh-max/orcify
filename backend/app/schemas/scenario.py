"""«Егер … болса?» сценарийінің схемалары.

Модель тек сұрақты ``ScenarioPlanSchema``-ға аударады. Барлық сандарды
``core/scenario.py`` детерминистік түрде есептейді.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.finance import ForecastPoint

MONTH_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"


class ScenarioTarget(StrEnum):
    INCOME = "income"
    EXPENSE = "expense"


class ScenarioDirection(StrEnum):
    INCREASE = "increase"
    DECREASE = "decrease"


class ScenarioUnit(StrEnum):
    MONEY = "money"
    PERCENT = "percent"


class ScenarioFrequency(StrEnum):
    MONTHLY = "monthly"
    ONCE = "once"


class ScenarioChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=80, description="Өзгерістің қысқа атауы, мысалы «Бариста жалақысы»")
    target: ScenarioTarget = Field(description="Не өзгереді: income — түсім, expense — шығыс")
    direction: ScenarioDirection
    unit: ScenarioUnit = Field(description="money — теңгемен, percent — пайызбен")
    value: float = Field(gt=0, le=1e12, description="Сұрақтағы сан: 250 мың = 250000, 20% = 20")
    frequency: ScenarioFrequency = Field(description="monthly — ай сайын, once — бір рет")
    start_month: str | None = Field(pattern=MONTH_PATTERN, description="YYYY-MM немесе null, егер айтылмаса")
    category: str | None = Field(max_length=80, description="Пайыз нақты шығыс санатына қатысты болса, оның атауы")


class ScenarioPlanSchema(BaseModel):
    """Structured Output: сұрақтан алынған өзгерістер немесе нақтылау сұрағы."""

    model_config = ConfigDict(extra="forbid")

    changes: list[ScenarioChange] = Field(max_length=5)
    clarification: str | None = Field(max_length=240, description="Дерек жетпесе, бір нақты сұрақ; әйтпесе null")


class ScenarioAskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=3, max_length=600)


class ScenarioCalculateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    changes: list[ScenarioChange] = Field(min_length=1, max_length=5)


class ScenarioResult(BaseModel):
    closing_balance: float
    before: list[ForecastPoint]
    after: list[ForecastPoint]
    # Соңғы болжам айындағы қалдық айырмасы.
    balance_change: float
    negative_before: str | None
    negative_after: str | None
    # Қалдық минусқа кетпеуі үшін бірінші айдан бастап ай сайын керек қосымша түсім.
    extra_income_needed: float


class ScenarioAnswer(BaseModel):
    changes: list[ScenarioChange]
    clarification: str | None = None
    # Сұрақта кездеспейтін сандар: қолданушы тексеруі керек өзгерістердің индекстері.
    unverified: list[int] = Field(default_factory=list)
    result: ScenarioResult | None = None
