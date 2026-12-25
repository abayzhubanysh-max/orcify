"""Графтық жады: есептің бастапқы деректері, туынды көрсеткіштері, байланыстары және түзетулер тарихы."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, field_validator

MONTH_PATTERN: Final = r"^\d{4}-\d{2}$"
MAX_REVISIONS: Final = 50


class MemoryMonth(BaseModel):
    month: str = Field(pattern=MONTH_PATTERN)
    net: float


class MemoryCorrection(BaseModel):
    """Бір айдың таза ағынына енгізілген түзету (теңге, таңбасымен)."""

    model_config = ConfigDict(extra="forbid")

    month: str = Field(pattern=MONTH_PATTERN)
    delta: float = Field(ge=-1e12, le=1e12, allow_inf_nan=False)

    @field_validator("delta")
    @classmethod
    def _not_zero(cls, value: float) -> float:
        if round(value, 2) == 0:
            raise ValueError("delta must not be zero")
        return value


class MemoryCorrectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    corrections: list[MemoryCorrection] = Field(min_length=1, max_length=24)

    @field_validator("corrections")
    @classmethod
    def _one_per_month(cls, value: list[MemoryCorrection]) -> list[MemoryCorrection]:
        if len({c.month for c in value}) != len(value):
            raise ValueError("one correction per month")
        return value


class MemoryRevision(BaseModel):
    number: int
    created_at: datetime
    corrections: list[MemoryCorrection]


class ReportMemory(BaseModel):
    """Есеппен бірге сақталатын граф негізі: транзакциясыз, тек айлық жиынтықтар."""

    months: list[MemoryMonth] = Field(min_length=1)
    basis: list[str] = Field(min_length=1)
    closing_balance: float
    forecast_months: list[str] = Field(min_length=1)
    revisions: list[MemoryRevision] = Field(default_factory=list)


class NodeKind(StrEnum):
    MONTH = "month"
    CLOSING = "closing"
    AVERAGE = "average"
    FORECAST = "forecast"


class NodeStatus(StrEnum):
    CHANGED = "changed"  # қайта есептелді, мәні өзгерді
    SAME = "same"  # қайта есептелді, мәні сол күйінде шықты
    KEPT = "kept"  # ереже бойынша есептемей сақталды
    UNTOUCHED = "untouched"  # өзгеріс жеткен жоқ


class MemoryNode(BaseModel):
    id: str
    kind: NodeKind
    month: str | None = None
    before: float
    after: float
    status: NodeStatus


class MemoryEdge(BaseModel):
    source: str
    target: str


class MemoryView(BaseModel):
    """Соңғы түзетуден кейінгі граф күйі."""

    nodes: list[MemoryNode]
    edges: list[MemoryEdge]
    revisions: list[MemoryRevision]
    recomputed: int
    total: int
