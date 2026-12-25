"""Сценарий сұрағы: LLM сұрақты схемаға аударады -> тексеру -> детерминистік есеп."""

from __future__ import annotations

from typing import Final

from app.core.llm_client import ChatMessage, LLMClient
from app.core.logger import get_logger, payload_hash
from app.core.prompts import PromptLoader
from app.core.scenario import ScenarioError, calculate, unverified_values
from app.schemas.finance import ScenarioBaseline
from app.schemas.scenario import ScenarioAnswer, ScenarioPlanSchema

SCENARIO_PROMPT: Final = "scenario_parser"
_ASK_AMOUNT: Final = "Қай сома немесе пайыз өзгереді? Мысалы: «айына 250 000 ₸-ге бариста алсам»."
_CLARIFY: Final = {
    "unknown_category": "Бұл шығыс санаты есепте жоқ. Қай санат өзгереді?",
    "month_out_of_range": "Болжам тек келесі үш айды қамтиды. Өзгеріс қай айдан басталады?",
}

log = get_logger(__name__)


class ScenarioService:
    def __init__(self, llm: LLMClient, prompts: PromptLoader) -> None:
        self._llm = llm
        self._prompts = prompts

    async def ask(self, question: str, baseline: ScenarioBaseline) -> ScenarioAnswer:
        system = self._prompts.load(
            SCENARIO_PROMPT,
            months=", ".join(p.month for p in baseline.forecast),
            categories=", ".join(c.category for c in baseline.categories) or "жоқ",
        )
        messages = [ChatMessage(role="system", content=system), ChatMessage(role="user", content=question)]
        plan = (await self._llm.structured(messages, ScenarioPlanSchema, stage="parsing_scenario")).data
        clarification = (plan.clarification or "").strip()
        # Сұрақ қойылса, есеп көрсетілмейді: жартылай түсінілген сценарий адастырады.
        if clarification or not plan.changes:
            return self._clarify(clarification or _ASK_AMOUNT, question)
        try:
            result = calculate(baseline, plan.changes)
        except ScenarioError as exc:
            return self._clarify(_CLARIFY[exc.code], question)
        log.info("scenario_calculated", outcome="calculated", payload_hash=payload_hash(question))
        return ScenarioAnswer(
            changes=plan.changes, unverified=unverified_values(question, plan.changes), result=result
        )

    @staticmethod
    def _clarify(text: str, question: str) -> ScenarioAnswer:
        log.info("scenario_calculated", outcome="needs_input", payload_hash=payload_hash(question))
        return ScenarioAnswer(changes=[], clarification=text)
