"""«Зертхана»: егіз, детектив, экспериментатор, сатып алушылар, кеңес."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.core import experiments
from app.core.anonymizer import AnonymizationSession
from app.core.detective import investigate
from app.core.experiments import ExperimentError, ExperimentStore
from app.core.futures import RUNS, simulate
from app.core.lab_service import personas
from app.core.scenario import ScenarioError
from app.schemas.finance import FinanceMetrics, ForecastPoint, MonthDetail, ScenarioBaseline
from app.schemas.lab import DetectiveStorySchema, ExperimentCreate, ExperimentVerdict, PlanRequest, SuspectStatus, Variant
from tests.conftest import chat_response, intent_json, schema_router
from tests.test_mcp_and_scenarios import FINANCE, REPORT, SAMPLE_CSV, make_client, parse_sse
from tests.test_scenario import change

DEMO = Path(__file__).parents[2] / "frontend" / "public" / "samples" / "coffee_demo_12m.csv"


@pytest.fixture(scope="module")
def demo() -> FinanceMetrics:
    return FinanceMetrics.model_validate(
        FINANCE.analyze_csv(DEMO.read_text(encoding="utf-8"), 150_000).model_dump(mode="json")
    )


def month(name: str, income: float, expense: float) -> MonthDetail:
    return MonthDetail(month=name, income=income, expense=expense, payments=10, income_by=[], expense_by=[])


# --- Агрегаттар ---


def test_history_adds_up_and_skips_the_partial_month(demo: FinanceMetrics) -> None:
    assert len(demo.history) == 12
    for detail, flow in zip(demo.history, demo.monthly, strict=True):
        assert sum(c.amount for c in detail.income_by) == pytest.approx(flow.income, abs=0.1)
        assert sum(c.amount for c in detail.expense_by) == pytest.approx(flow.expense, abs=0.1)
    short = FINANCE.analyze_csv(SAMPLE_CSV, 0)
    assert [h.month for h in short.history] == ["2026-07", "2026-08", "2026-09"]


def test_daily_income_counts_days_without_sales() -> None:
    rows = "\n".join(f"2026-01-{d:02d},100" for d in range(1, 32, 2))
    metrics = FINANCE.analyze_csv(f"date,amount\n{rows}\n2026-02-01,100\n")
    assert metrics.daily_income.days == 31 and metrics.daily_income.mean == pytest.approx(1600 / 31, abs=0.01)


# --- Егіз ---

STEADY = [month(f"2026-{m:02d}", 100, 100) for m in range(1, 7)]
WILD = [month(f"2026-{m:02d}", 100 + 60 * (-1) ** m, 100) for m in range(1, 7)]
BASE = ScenarioBaseline(
    closing_balance=50, forecast=[ForecastPoint(month=f"2026-{m:02d}", income=100, expense=100, net=0, balance=50) for m in (7, 8, 9)]
)


def test_futures_without_variation_equal_the_forecast() -> None:
    result = simulate(BASE, STEADY, [])
    assert result.before.shortfalls == 0 and result.before == result.after
    assert {(b.low, b.middle, b.high) for b in result.before.bands} == {(50, 50, 50)}


def test_futures_widen_with_variation_and_are_repeatable() -> None:
    result = simulate(BASE, WILD, [])
    assert result == simulate(BASE, WILD, [])
    widths = [b.high - b.low for b in result.before.bands]
    assert widths[0] < widths[1] < widths[2] and 0 < result.before.shortfalls < RUNS


def test_futures_change_is_compared_in_the_same_worlds() -> None:
    result = simulate(BASE, WILD, [change(value=10)])
    assert result.after.shortfalls >= result.before.shortfalls
    for before, after in zip(result.before.samples, result.after.samples, strict=True):
        assert [round(b - a) for b, a in zip(before, after, strict=True)] == [10, 20, 30]


def test_futures_refuse_a_short_history() -> None:
    with pytest.raises(ScenarioError, match="too_little_history"):
        simulate(BASE, STEADY[:2], [])


def test_futures_cover_unseen_months() -> None:
    """80% ауқым шынайы ма: белгілі үлестірімнен алынған келесі айдың ~80%-ы ішіне түсуі керек."""
    import random

    rng, hits, trials = random.Random(3), 0, 120
    for _ in range(trials):
        past = [rng.gauss(1000, 80) for _ in range(6)]
        center = sum(past[-3:]) / 3
        base = ScenarioBaseline(
            closing_balance=0, forecast=[ForecastPoint(month="2026-07", income=center, expense=0, net=center, balance=center)]
        )
        band = simulate(base, [month(f"2026-{i + 1:02d}", v, 0) for i, v in enumerate(past)], [], runs=300).before.bands[0]
        hits += band.low <= rng.gauss(1000, 80) <= band.high
    assert 0.70 <= hits / trials <= 0.90


# --- Детектив ---


def test_detective_finds_the_planted_causes(demo: FinanceMetrics) -> None:
    report = investigate(demo.history)
    assert report.month == "2026-11" and report.change < 0 and report.usual is False
    confirmed = {s.title for s in report.suspects if s.status is SuspectStatus.CONFIRMED}
    assert {"ЖШС «Көктем Офис»: түсім азайды", "Өнімдер: шығыс өсті"} <= confirmed
    assert all("Жалға алу" not in title and "Жалақы" not in title for title in confirmed)


def test_detective_parts_explain_the_whole_change(demo: FinanceMetrics) -> None:
    for detail in demo.history[1:]:
        report = investigate(demo.history, detail.month)
        if report.meaningful:
            parts = sum(s.effect for s in report.suspects if s.kind != "customer")
            assert parts == pytest.approx(report.change, abs=1)


def test_detective_stays_silent_without_a_real_change() -> None:
    report = investigate(STEADY)
    assert not report.meaningful and report.suspects == []
    with pytest.raises(ScenarioError, match="too_little_history"):
        investigate(STEADY[:1])
    with pytest.raises(ScenarioError, match="month_out_of_range"):
        investigate(STEADY, "2020-01")


def test_detective_story_cannot_contain_numbers() -> None:
    with pytest.raises(ValidationError):
        DetectiveStorySchema(story="Түсім 500 мың теңгеге азайды, себебі клиент кетті.", checks=["Қоңырау шалу"])


# --- Экспериментатор ---


def request(**overrides: object) -> ExperimentCreate:
    data: dict[str, object] = {
        "title": "Латте", "variant_a": "Ескі баға", "variant_b": "Жаңа баға", "metric": "Пайда",
        "daily_mean": 100_000, "daily_sd": 15_000, "effect_pct": 10, "start": date(2027, 1, 4),
    }
    return ExperimentCreate.model_validate(data | overrides)


def test_plan_grows_with_noise_and_shrinks_with_effect() -> None:
    def days(**kw: float) -> int:
        return experiments.plan(PlanRequest(**({"daily_mean": 100, "daily_sd": 20, "effect_pct": 15} | kw))).days

    assert days(daily_sd=40) > days() > days(effect_pct=50) == 14
    assert not experiments.plan(PlanRequest(daily_mean=100, daily_sd=60, effect_pct=5)).feasible
    with pytest.raises(ExperimentError, match="effect_too_small"):
        experiments.create(request(effect_pct=1))


def test_schedule_balances_every_weekday() -> None:
    schedule = experiments.create(request()).schedule
    assert len(schedule) % 14 == 0
    assert [d.day for d in schedule] == [date(2027, 1, 4) + timedelta(days=i) for i in range(len(schedule))]
    for weekday in range(7):
        same = [d.variant for d in schedule if d.day.weekday() == weekday]
        assert same.count(Variant.A) == same.count(Variant.B)


def run(effect: float, noise: int = 1000) -> ExperimentVerdict:
    experiment = experiments.create(request())
    values: list[float | None] = [
        100_000 + 9_000 * d.day.weekday() + (i * 7919 % 11 - 5) * noise + (effect if d.variant is Variant.B else 0)
        for i, d in enumerate(experiment.schedule)
    ]
    assert experiments.record(experiment, values, False).outcome is None
    done = experiments.record(experiment, values, True).outcome
    assert done is not None and done.low is not None and done.high is not None
    assert done.low <= done.difference <= done.high  # type: ignore[operator]
    return done.verdict


def test_experiment_verdicts() -> None:
    assert run(20_000) is ExperimentVerdict.BETTER
    assert run(-20_000) is ExperimentVerdict.WORSE
    # Кесте кездейсоқ, ал 5% деңгейінде жалған дабыл сирек болса да кездеседі: бір емес, он екі іріктеу қаралады.
    assert [run(0) for _ in range(12)].count(ExperimentVerdict.UNCLEAR) >= 8


def test_experiment_false_alarm_rate_is_about_five_percent() -> None:
    import random

    rng = random.Random(5)
    false = sum(experiments._sign_flip([rng.gauss(0, 1) for _ in range(8)]) < 0.05 for _ in range(600))
    assert 0.02 <= false / 600 <= 0.08


def test_t_quantiles_match_the_table() -> None:
    for df, expected in ((6, 2.447), (10, 2.228), (30, 2.042)):
        assert experiments._t975(df) == pytest.approx(expected, abs=0.003)


def test_experiment_needs_enough_filled_pairs() -> None:
    experiment = experiments.create(request())
    values: list[float | None] = [100.0] * 5 + [None] * (len(experiment.schedule) - 5)
    outcome = experiments.record(experiment, values, True).outcome
    assert outcome is not None and outcome.verdict is ExperimentVerdict.TOO_LITTLE
    with pytest.raises(ExperimentError, match="wrong_length"):
        experiments.record(experiment, [1.0], False)


def test_store_survives_restart_and_keeps_a_broken_file(tmp_path: Path) -> None:
    path = tmp_path / "e.json"
    saved = ExperimentStore(path).save(experiments.create(request()))
    assert ExperimentStore(path).get(saved.id) == saved
    path.write_text("{бүлінген", encoding="utf-8")
    assert ExperimentStore(path).list() == []
    assert path.with_suffix(".broken.json").read_text(encoding="utf-8") == "{бүлінген"


# --- Сатып алушылар, маскалау ---


def test_fifty_personas_are_stable_and_diverse() -> None:
    people = [p for b in range(5) for p in personas(b)]
    assert [p.id for p in people] == list(range(1, 51))
    assert len({(p.segment, p.budget, p.habit) for p in people}) >= 40
    assert {p.segment for p in personas(0)} == {p.segment for p in people}


@pytest.mark.parametrize("name", ["ЖШС «Альфа Трейд»", "АҚ «Қала Энерго»", "ЖК Сериков", "ЖК Әбенов"])
def test_kazakh_company_forms_are_masked(name: str) -> None:
    session = AnonymizationSession()
    assert session.anonymize(f"Төлем: {name}.") == "Төлем: [COMPANY_1]."


# --- API ---


def test_lab_api(settings: Settings) -> None:
    opinion = {"stance": "against", "argument": "Ақша аз.", "reply": None}
    replies = {
        "IntentClassificationResult": intent_json("Finance"),
        "FinanceReportSchema": REPORT,
        "DetectiveStorySchema": json.dumps({"story": "Деректер корпоративтік клиенттің кеткенін көрсетеді.", "checks": ["Клиентке қоңырау шалу"]}),
        "ExperimentDraftSchema": json.dumps({"title": "Латте", "variant_a": "Ескі", "variant_b": "Жаңа", "metric": "Пайда", "caution": ""}),
        "ReactionsSchema": json.dumps({"reactions": [{"id": i, "choice": "yes", "reason": "Дәмді"} for i in range(11, 21)]}),
        "OpinionSchema": json.dumps(opinion),
        "CouncilVerdictSchema": json.dumps({"decision": "test", "reason": "Дерек аз", "main_risk": "Ақша", "first_step": "Сынау"}),
    }
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(json.dumps(json.loads(req.content)["messages"], ensure_ascii=False))
        name = json.loads(req.content)["response_format"]["json_schema"]["name"]
        return schema_router(replies)(req) if name in replies else chat_response("{}")

    with make_client(settings, handler) as client:
        task = client.post(
            "/api/tasks",
            json={"text": "Талдау", "domain": "Finance", "opening_balance": 150000,
                  "attachment": {"filename": "b.csv", "content": DEMO.read_text(encoding="utf-8")}},
        ).json()
        parse_sse(client.get(task["events_url"]).text)
        assert not any("payments" in m for m in seen)  # тарих есеп промптын үлкейтпейді
        record = client.get("/api/finance/reports").json()[0]
        assert "history" not in record and record["daily_income"]["days"] == 365
        rid = record["file"]["report_id"]

        futures = client.post(f"/api/lab/futures/{rid}", json={"changes": [change().model_dump(mode="json")]}).json()
        assert futures["runs"] == 1000 and futures["after"]["shortfalls"] >= futures["before"]["shortfalls"]
        assert client.post(f"/api/lab/futures/{'0' * 32}", json={}).status_code == 404

        assert client.get(f"/api/lab/detective/{rid}").json()["suspects"]
        assert client.get(f"/api/lab/detective/{rid}?month=2020-01").status_code == 409
        assert client.post(f"/api/lab/detective/{rid}/story").json()["checks"]

        assert client.post("/api/lab/experiments/draft", json={"question": "Латте бағасын көтерсем?"}).json()["title"] == "Латте"
        made = client.post("/api/lab/experiments", json=request().model_dump(mode="json"))
        assert made.status_code == 201
        eid, size = made.json()["id"], len(made.json()["schedule"])
        done = client.put(f"/api/lab/experiments/{eid}/values", json={"values": [100] * size, "finish": True}).json()
        assert done["outcome"]["verdict"] == "unclear"
        assert client.post("/api/lab/experiments", json=request(effect_pct=1).model_dump(mode="json")).status_code == 409
        assert client.delete(f"/api/lab/experiments/{eid}").status_code == 204
        assert client.get("/api/lab/experiments").json() == []

        reactions = client.post("/api/lab/customers", json={"offer": "Раф кофе 1500 ₸", "batch": 1}).json()
        assert len(reactions) == 10 and reactions[0]["persona"]["id"] == 11
        # Басқа топтың нөмірлері келсе, жауап қабылданбайды.
        assert client.post("/api/lab/customers", json={"offer": "Раф кофе", "batch": 0}).status_code == 503

        ask = {"question": "Екінші нүкте ашайық па?", "role": "finance", "report_id": rid, "previous": []}
        assert client.post("/api/lab/council", json=ask).json() == {"role": "finance", **opinion}
        assert "closing_balance" in seen[-1] and "Көктем Офис" not in seen[-1]
        opinions = [{"role": r, **opinion} for r in ("finance", "marketing", "legal")]
        verdict = client.post("/api/lab/council/verdict", json={"question": ask["question"], "opinions": opinions}).json()
        assert verdict["decision"] == "test"
