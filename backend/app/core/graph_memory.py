"""Графтық жады: түзетуден кейін тек әсерленген түйіндерді қайта есептеу (модельсіз).

Түйіндер: айлық таза ағындар -> соңғы қалдық пен орташа ағын -> айлық болжамдар.
k-шы болжамның өзгерісі C + kS/n (C — барлық түзетудің, S — орташаға кіретін
айлардағы түзетудің қосындысы, n — сол айлар саны). Сондықтан nC + kS = 0 болса,
болжам есептелмей сақталады. Барлық арифметика бүтін тиынмен жүреді.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Final

from app.schemas.finance import FinanceMetrics
from app.schemas.memory import (
    MAX_REVISIONS,
    MemoryCorrection,
    MemoryEdge,
    MemoryMonth,
    MemoryNode,
    MemoryRevision,
    MemoryView,
    NodeKind,
    NodeStatus,
    ReportMemory,
)

BASIS_MONTHS: Final = 3


class MemoryError_(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _tiyn(value: float) -> int:
    return int(Decimal(repr(value)).scaleb(2).to_integral_value(ROUND_HALF_EVEN))


def _divide(total: int, parts: int) -> int:
    return int((Decimal(total) / parts).to_integral_value(ROUND_HALF_EVEN))


def _money(tiyn: int) -> float:
    return tiyn / 100


def _basis(metrics: FinanceMetrics, period_end: date) -> list[str]:
    """Болжамға кіретін айлар: analyze_csv ережесімен бірдей (соңғы толық үш ай)."""
    last_complete = (period_end + timedelta(days=1)).month != period_end.month
    complete = metrics.monthly if last_complete else metrics.monthly[:-1]
    return [m.month for m in (complete[-BASIS_MONTHS:] or metrics.monthly[-1:])]


def build(metrics: FinanceMetrics) -> ReportMemory | None:
    if not metrics.forecast:
        return None
    return ReportMemory(
        months=[MemoryMonth(month=m.month, net=m.net) for m in metrics.monthly],
        basis=_basis(metrics, metrics.period_end),
        closing_balance=metrics.closing_balance,
        forecast_months=[p.month for p in metrics.forecast],
    )


def add_revision(memory: ReportMemory, corrections: list[MemoryCorrection]) -> ReportMemory:
    known = {m.month for m in memory.months}
    if any(c.month not in known for c in corrections):
        raise MemoryError_("unknown_month")
    if len(memory.revisions) >= MAX_REVISIONS:
        raise MemoryError_("too_many_revisions")
    revision = MemoryRevision(number=len(memory.revisions) + 1, created_at=datetime.now(UTC), corrections=corrections)
    return memory.model_copy(update={"revisions": [*memory.revisions, revision]})


def evaluate(memory: ReportMemory) -> MemoryView:
    """Соңғы түзетудің алдындағы және кейінгі күйі."""
    prior: dict[str, int] = {}
    for revision in memory.revisions[:-1]:
        for c in revision.corrections:
            prior[c.month] = prior.get(c.month, 0) + _tiyn(c.delta)
    delta = {c.month: _tiyn(c.delta) for c in memory.revisions[-1].corrections} if memory.revisions else {}

    nets = {m.month: _tiyn(m.net) + prior.get(m.month, 0) for m in memory.months}
    n = len(memory.basis)
    closing = _tiyn(memory.closing_balance) + sum(prior.values())
    basis_sum = sum(nets[m] for m in memory.basis)
    total_change = sum(delta.values())
    basis_change = sum(delta.get(m, 0) for m in memory.basis)
    changed = any(delta.values())
    basis_touched = any(delta.get(m, 0) for m in memory.basis)

    def node(node_id: str, kind: NodeKind, before: int, after: int, status: NodeStatus, month: str | None = None) -> MemoryNode:
        return MemoryNode(id=node_id, kind=kind, month=month, before=_money(before), after=_money(after), status=status)

    def recomputed(before: int, after: int, touched: bool) -> NodeStatus:
        if not touched:
            return NodeStatus.UNTOUCHED
        return NodeStatus.CHANGED if before != after else NodeStatus.SAME

    nodes = [
        node(
            f"month:{m.month}", NodeKind.MONTH, nets[m.month], nets[m.month] + delta.get(m.month, 0),
            NodeStatus.CHANGED if delta.get(m.month, 0) else NodeStatus.UNTOUCHED, m.month,
        )
        for m in memory.months
    ]
    new_closing = closing + total_change
    nodes.append(node("closing", NodeKind.CLOSING, closing, new_closing, recomputed(closing, new_closing, changed)))
    average, new_average = _divide(basis_sum, n), _divide(basis_sum + basis_change, n)
    nodes.append(node("average", NodeKind.AVERAGE, average, new_average, recomputed(average, new_average, basis_touched)))
    for k, month in enumerate(memory.forecast_months, start=1):
        before = _divide(n * closing + k * basis_sum, n)
        if changed and n * total_change + k * basis_change == 0:
            after, status = before, NodeStatus.KEPT  # есептеу жүргізілмейді
        else:
            after = _divide(n * new_closing + k * (basis_sum + basis_change), n)
            status = recomputed(before, after, changed)
        nodes.append(node(f"forecast:{k}", NodeKind.FORECAST, before, after, status, month))

    edges = [MemoryEdge(source=f"month:{m.month}", target="closing") for m in memory.months]
    edges += [MemoryEdge(source=f"month:{m}", target="average") for m in memory.basis]
    for k in range(1, len(memory.forecast_months) + 1):
        edges += [MemoryEdge(source=source, target=f"forecast:{k}") for source in ("closing", "average")]

    return MemoryView(
        nodes=nodes,
        edges=edges,
        revisions=memory.revisions,
        recomputed=sum(x.status in (NodeStatus.CHANGED, NodeStatus.SAME) for x in nodes),
        total=len(nodes),
    )
