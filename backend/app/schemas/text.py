"""LLM жауаптарына арналған ортақ мәтін түрлері."""

from __future__ import annotations

from typing import Annotated

from pydantic import BeforeValidator


def _no_null_word(value: object) -> object:
    """4B-модель кейде null орнына «null» сөзін жазады: ол суретке немесе пікірге түспеуі керек."""
    if isinstance(value, str) and value.strip().casefold() in {"", "null", "none", "жоқ"}:
        return None
    return value


OptionalText = Annotated[str | None, BeforeValidator(_no_null_word)]
