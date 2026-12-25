"""Демо жазу кезінде табылған модель қателіктері қайталанбауы керек."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from app.core.legal_service import LegalService
from app.schemas.lab import DetectiveStorySchema, OpinionSchema
from app.schemas.legal import ContractEntitiesSchema
from app.schemas.smm import PostCopySchema

COPY = {"template": "cosmos", "headline": "Танысыңыз", "headline_accent": "Tau Coffee", "subtitle": "Кофехана",
        "handle": "@tau", "caption": "Мәтін", "hashtags": ["#кофе"]}


@pytest.mark.parametrize("word", ["null", " NULL ", "none", ""])
def test_null_word_never_reaches_the_picture(word: str) -> None:
    copy = PostCopySchema.model_validate({**COPY, "kicker": word, "cta": word})
    assert copy.kicker is None and copy.cta is None
    assert OpinionSchema(stance="for", argument="Иә", reply=word).reply is None


def test_schema_sent_to_the_model_is_unchanged() -> None:
    kicker = PostCopySchema.model_json_schema()["properties"]["kicker"]
    assert {"type": "null"} in kicker["anyOf"]


def test_detective_check_cannot_run_forever() -> None:
    with pytest.raises(ValidationError):
        DetectiveStorySchema(story="Түсім азайды, себебі белгісіз", checks=["а" * 201])


@pytest.mark.parametrize(("shift", "invalid"), [(-1, ["deadline_date"]), (0, []), (30, [])])
def test_past_deadline_needs_review(shift: int, invalid: list[str]) -> None:
    service = LegalService.__new__(LegalService)
    today = date(2026, 12, 25)
    service.today = lambda: today  # type: ignore[method-assign]
    entities = ContractEntitiesSchema(client_name="ТОО «Альфа Трейд»", bin_iin="900101300017", contract_amount="85000",
                                      currency="KZT", deadline_date=today + timedelta(days=shift), scope_of_work="Кофе жеткізу")
    assert service.validate(entities).invalid_fields == invalid


def test_story_length_is_bounded_inside_the_pattern() -> None:
    """llama.cpp pattern бар өрісте maxLength-ті елемейді: шексіз үлгі модельді тоқтатпайтын."""
    pattern = DetectiveStorySchema.model_json_schema()["properties"]["story"]["pattern"]
    assert "*" not in pattern and pattern.endswith("{20,600}$")
