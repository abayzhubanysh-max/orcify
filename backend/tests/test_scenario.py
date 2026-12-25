"""«Егер … болса?»: детерминистік есеп, модель нәтижесін тексеру және API."""

from __future__ import annotations

import json

import httpx
import pytest

from app.config import Settings
from app.core.scenario import ScenarioError, calculate, unverified_values
from app.schemas.finance import CategoryTotal, ForecastPoint, ScenarioBaseline
from app.schemas.scenario import ScenarioChange
from tests.conftest import chat_response, intent_json, schema_router
from tests.test_mcp_and_scenarios import REPORT, SAMPLE_CSV, make_client, parse_sse

BASE = ScenarioBaseline(
    closing_balance=300_000,
    forecast=[
        ForecastPoint(month=m, income=1_000_000, expense=900_000, net=100_000, balance=300_000 + 100_000 * (i + 1))
        for i, m in enumerate(["2026-11", "2026-12", "2027-01"])
    ],
    categories=[CategoryTotal(category="Жалға алу", amount=200_000, share=0.2)],
)


def change(**overrides: object) -> ScenarioChange:
    data: dict[str, object] = {
        "label": "Бариста жалақысы", "target": "expense", "direction": "increase", "unit": "money",
        "value": 250_000, "frequency": "monthly", "start_month": None, "category": None,
    }
    return ScenarioChange.model_validate(data | overrides)


def balances(*changes: ScenarioChange) -> list[float]:
    return [p.balance for p in calculate(BASE, list(changes)).after]


def test_monthly_salary_accumulates_and_reports_the_gap() -> None:
    result = calculate(BASE, [change()])
    assert [p.balance for p in result.after] == [150_000, 0, -150_000]
    assert (result.negative_before, result.negative_after) == (None, "2027-01")
    assert result.balance_change == -750_000
    # Айына 50 000 қосымша түсім үш айда 150 000 жабады.
    assert result.extra_income_needed == 50_000


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"start_month": "2026-12"}, [400_000, 250_000, 100_000]),
        ({"frequency": "once"}, [150_000, 250_000, 350_000]),
        ({"frequency": "once", "start_month": "2027-01"}, [400_000, 500_000, 350_000]),
        ({"direction": "decrease"}, [650_000, 1_000_000, 1_350_000]),
        ({"target": "income", "unit": "percent", "value": 10}, [500_000, 700_000, 900_000]),
        ({"unit": "percent", "value": 50, "category": "жалға алу"}, [300_000, 300_000, 300_000]),
        ({"target": "income", "direction": "decrease", "value": 5_000_000}, [-600_000, -1_500_000, -2_400_000]),
    ],
)
def test_change_kinds(overrides: dict[str, object], expected: list[float]) -> None:
    assert balances(change(**overrides)) == expected


def test_changes_combine() -> None:
    assert balances(change(), change(target="income")) == [p.balance for p in BASE.forecast]


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"unit": "percent", "value": 5, "category": "Яхта"}, "unknown_category"),
        ({"target": "income", "unit": "percent", "value": 5, "category": "Жалға алу"}, "unknown_category"),
        ({"start_month": "2028-01"}, "month_out_of_range"),
    ],
)
def test_impossible_changes_are_rejected(overrides: dict[str, object], code: str) -> None:
    with pytest.raises(ScenarioError, match=code):
        calculate(BASE, [change(**overrides)])


@pytest.mark.parametrize(
    ("question", "value", "ok"),
    [
        ("250 000 ₸-ге бариста алсам", 250_000, True),
        ("250 мың теңгеге бариста алсам", 250_000, True),
        ("1,5 млн-ға кофемашина алсам", 1_500_000, True),
        ("баға 20% өссе", 20, True),
        ("250 адам алсам", 250_000, False),
        ("Нанять за 250 тыс. ₸", 250_000, True),
        ("бариста алсам", 250_000, False),
        ("250 000-ға бариста алсам", 300_000, False),
    ],
)
def test_values_missing_from_the_question_are_flagged(question: str, value: float, ok: bool) -> None:
    assert unverified_values(question, [change(value=value)]) == ([] if ok else [0])


def plan(*changes: ScenarioChange, clarification: str | None = None) -> str:
    return json.dumps(
        {"changes": [c.model_dump(mode="json") for c in changes], "clarification": clarification}, ensure_ascii=False
    )


def test_api_answers_clarifies_and_recalculates(settings: Settings) -> None:
    replies = {"IntentClassificationResult": intent_json("Finance"), "FinanceReportSchema": REPORT}
    seen: list[str] = []
    llm_down = False

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if body["response_format"]["json_schema"]["name"] == "ScenarioPlanSchema":
            seen.append(json.dumps(body["messages"], ensure_ascii=False))
            if llm_down:
                return httpx.Response(500)
            return chat_response(replies["ScenarioPlanSchema"])
        return schema_router(replies)(request)

    with make_client(settings, handler) as client:
        task = client.post(
            "/api/tasks",
            json={"text": "Талдау", "domain": "Finance", "attachment": {"filename": "b.csv", "content": SAMPLE_CSV}},
        ).json()
        parse_sse(client.get(task["events_url"]).text)
        record = client.get("/api/finance/reports").json()[0]
        assert [p["month"] for p in record["baseline"]["forecast"]] == ["2026-11", "2026-12", "2027-01"]
        url = f"/api/finance/reports/{record['file']['report_id']}/scenario"
        ask = {"question": "250 мыңға бариста алсам не болады?"}

        replies["ScenarioPlanSchema"] = plan(change())
        answer = client.post(url, json=ask).json()
        assert answer["result"]["balance_change"] == -750_000 and answer["unverified"] == []
        # Модель айлар мен санаттарды көреді, контрагенттерді көрмейді.
        assert "2026-11" in seen[0] and "Жалақы" in seen[0] and "ЖШС" not in seen[0]

        replies["ScenarioPlanSchema"] = plan(change(value=999))
        assert client.post(url, json=ask).json()["unverified"] == [0]

        # Нақтылау сұрағы болса, есеп берілмейді.
        replies["ScenarioPlanSchema"] = plan(change(), clarification="Жалақысы қанша?")
        answer = client.post(url, json=ask).json()
        assert answer["clarification"] == "Жалақысы қанша?" and answer["result"] is None and answer["changes"] == []

        for bad in (plan(), plan(change(start_month="2030-01")), plan(change(unit="percent", value=5, category="Яхта"))):
            replies["ScenarioPlanSchema"] = bad
            answer = client.post(url, json=ask).json()
            assert answer["clarification"] and answer["result"] is None

        llm_down = True
        assert client.post(url, json=ask).status_code == 503
        # Модель өшсе де, қолмен берілген өзгеріс есептеледі.
        fixed = client.post(f"{url}/calculate", json={"changes": [change(value=100_000).model_dump(mode="json")]})
        assert fixed.json()["balance_change"] == -300_000
        bad_month = client.post(f"{url}/calculate", json={"changes": [change(start_month="2030-01").model_dump(mode="json")]})
        assert bad_month.status_code == 409
        assert client.post(f"{url}/calculate", json={"changes": []}).status_code == 422
        assert client.post(f"/api/finance/reports/{'0' * 32}/scenario", json=ask).status_code == 404
