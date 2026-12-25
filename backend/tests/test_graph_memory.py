"""Графтық жады: таңдамалы қайта есептеу толық analyze_csv есебімен бірдей нәтиже беруі тиіс."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from itertools import combinations, product
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.core import graph_memory
from app.main import create_app
from app.schemas.finance import FinanceMetrics, ReportFile, ReportRecord
from app.schemas.memory import MemoryCorrection, NodeStatus, ReportMemory
from tests.test_mcp_and_scenarios import FINANCE

SAMPLE = Path(__file__).resolve().parents[2] / "frontend" / "public" / "samples" / "coffee_demo_12m.csv"
OPENING = 150_000.0
AMOUNTS = (-20_000, -10_000, 10_000, 20_000)


def analyze(csv_text: str) -> FinanceMetrics:
    return FinanceMetrics.model_validate(FINANCE.analyze_csv(csv_text, OPENING).model_dump(mode="json"))


@pytest.fixture(scope="module")
def csv_lines() -> list[str]:
    return SAMPLE.read_text(encoding="utf-8-sig").splitlines()


@pytest.fixture(scope="module")
def metrics(csv_lines: list[str]) -> FinanceMetrics:
    return analyze("\n".join(csv_lines))


@pytest.fixture(scope="module")
def memory(metrics: FinanceMetrics) -> ReportMemory:
    built = graph_memory.build(metrics)
    assert built is not None
    return built


def variants(months: list[str]) -> Iterator[list[MemoryCorrection]]:
    """Бір не екі айға төрт түзетудің барлық үйлесімі: 48 + 1056 = 1104."""
    for size in (1, 2):
        for chosen in combinations(months, size):
            for deltas in product(AMOUNTS, repeat=size):
                yield [MemoryCorrection(month=m, delta=d) for m, d in zip(chosen, deltas, strict=True)]


def corrected_csv(lines: list[str], corrections: list[MemoryCorrection]) -> str:
    """Әр түзетуді сол айдағы 20 000 теңгеден үлкен бірінші операцияға енгізеді."""
    out = list(lines)
    for c in corrections:
        year, month = c.month.split("-")
        for i, line in enumerate(out[1:], start=1):
            day, amount, *rest = line.split(";")
            value = float(amount.replace(",", "."))
            if day[3:] == f"{month}.{year}" and abs(value) > 20_000:
                out[i] = ";".join([day, f"{value + c.delta:.2f}".replace(".", ","), *rest])
                break
        else:
            raise AssertionError(f"no row for {c.month}")
    return "\n".join(out)


def test_graph_of_twelve_months(memory: ReportMemory) -> None:
    view = graph_memory.evaluate(memory)
    assert view.total == 17 and view.recomputed == 0
    assert memory.basis == ["2026-09", "2026-10", "2026-11"]


def test_node_counts_over_all_1104_corrections(memory: ReportMemory) -> None:
    views = [
        graph_memory.evaluate(graph_memory.add_revision(memory, c)) for c in variants([m.month for m in memory.months])
    ]
    kept = sum(node.status is NodeStatus.KEPT for view in views for node in view.nodes)
    assert len(views) == 1104
    assert sum(v.total for v in views) == 18_768
    assert sum(v.recomputed for v in views) == 6_546
    assert kept == 522


def test_selective_update_matches_full_recalculation(csv_lines: list[str], memory: ReportMemory) -> None:
    cases = list(variants([m.month for m in memory.months]))[::53]
    for corrections in cases:
        view = graph_memory.evaluate(graph_memory.add_revision(memory, corrections))
        full = analyze(corrected_csv(csv_lines, corrections))
        nodes = {n.id: n.after for n in view.nodes}
        assert nodes["closing"] == full.closing_balance
        assert [nodes[f"forecast:{k}"] for k in (1, 2, 3)] == [p.balance for p in full.forecast]


def test_offsetting_payments_keep_the_third_forecast(memory: ReportMemory) -> None:
    corrections = [MemoryCorrection(month="2026-03", delta=-20_000), MemoryCorrection(month="2026-09", delta=10_000)]
    nodes = {n.id: n for n in graph_memory.evaluate(graph_memory.add_revision(memory, corrections)).nodes}
    assert nodes["forecast:3"].status is NodeStatus.KEPT
    assert nodes["forecast:3"].after == nodes["forecast:3"].before
    assert nodes["forecast:1"].status is NodeStatus.CHANGED


def test_memory_remembers_earlier_corrections(memory: ReportMemory) -> None:
    once = graph_memory.add_revision(memory, [MemoryCorrection(month="2026-03", delta=10_000)])
    twice = graph_memory.add_revision(once, [MemoryCorrection(month="2026-03", delta=-10_000)])
    first = {n.id: n for n in graph_memory.evaluate(once).nodes}
    second = {n.id: n for n in graph_memory.evaluate(twice).nodes}
    assert second["closing"].before == first["closing"].after
    assert second["closing"].after == memory.closing_balance
    assert [r.number for r in twice.revisions] == [1, 2]


def test_unknown_month_is_rejected(memory: ReportMemory) -> None:
    with pytest.raises(graph_memory.MemoryError_, match="unknown_month"):
        graph_memory.add_revision(memory, [MemoryCorrection(month="2019-01", delta=1)])


def test_memory_api_saves_corrections(settings: Settings, metrics: FinanceMetrics) -> None:
    report_id = "a" * 32
    record = ReportRecord(
        file=ReportFile(report_id=report_id, filename="r.pdf", download_url="/r.pdf", sha256="0", size_bytes=1),
        created_at=datetime.now(UTC),
        period_start=metrics.period_start,
        period_end=metrics.period_end,
        rows=metrics.rows,
        net=metrics.net,
        closing_balance=metrics.closing_balance,
        memory=graph_memory.build(metrics),
    )
    transport = httpx.MockTransport(lambda _: httpx.Response(500))
    url = f"/api/finance/reports/{report_id}/memory"
    with TestClient(create_app(settings, llm_transport=transport)) as client:
        client.app.state.reports.save(record, b"%PDF")  # type: ignore[attr-defined]
        assert client.get(url).json()["recomputed"] == 0
        body = {"corrections": [{"month": "2026-09", "delta": 10000}]}
        assert client.post(url, json=body).json()["recomputed"] == 6
        assert len(client.get(url).json()["revisions"]) == 1
        assert client.delete(url).json()["revisions"] == []
        assert client.post(url, json={"corrections": [{"month": "2019-01", "delta": 1}]}).status_code == 409
        assert client.post(url, json={"corrections": [{"month": "2026-09", "delta": 0}]}).status_code == 422
        assert client.get(f"/api/finance/reports/{'b' * 32}/memory").status_code == 404
