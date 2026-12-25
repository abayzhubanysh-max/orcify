"""«Зертхана» агенттерінің LLM бөлігі: түсіндіру, жоспар ұсыну, рөлдер. Сандарды код есептейді."""

from __future__ import annotations

from typing import Final

from app.core.llm_client import ChatMessage, LLMClient, LLMResponseError, T
from app.core.prompts import PromptLoader
from app.schemas.finance import ScenarioBaseline
from app.schemas.lab import (
    CouncilRequest,
    CouncilRole,
    CouncilVerdictSchema,
    CustomerReaction,
    DetectiveReport,
    DetectiveStorySchema,
    ExperimentDraftSchema,
    Opinion,
    OpinionSchema,
    Persona,
    ReactionsSchema,
    VerdictRequest,
)

BATCH: Final = 10
_SEGMENTS: Final = (
    ("студент", 20), ("кішкентай баласы бар ата-ана", 32), ("кеңсе қызметкері", 36),
    ("зейнеткер", 66), ("жұмысшы", 45),
)
_BUDGETS: Final = ("ақшаны үнемдейді", "орташа жұмсайды", "бағаға аса қарамайды")
_HABITS: Final = ("жаңа нәрсені жақсы көреді", "үйренген орнын ауыстырмайды", "достарының кеңесіне сенеді", "уақытын үнемдейді")
_ROLES: Final = {
    CouncilRole.FINANCE: "қаржы директоры: ақша, тәуекел және қайтарымға қарайсың",
    CouncilRole.MARKETING: "маркетинг директоры: сатып алушыға, сұранысқа және бренд беделіне қарайсың",
    CouncilRole.LEGAL: "заң кеңесшісі: келісімшарт, жұмысшы құқығы, рұқсат және жауапкершілікке қарайсың",
}


def personas(batch: int) -> list[Persona]:
    """50 кейіпкердің бір бөлігі. Құрамы тұрақты: екі ұсыныс бірдей адамдарда салыстырылады."""
    people = []
    for i in range(batch * BATCH, (batch + 1) * BATCH):
        round_, kind = divmod(i, len(_SEGMENTS))
        segment, age = _SEGMENTS[kind]
        people.append(
            Persona(
                id=i + 1, segment=segment, age=age + round_ % 5 - 2,
                budget=_BUDGETS[(round_ + kind) % 3], habit=_HABITS[(round_ + kind) % 4],
            )
        )
    return people


class LabService:
    def __init__(self, llm: LLMClient, prompts: PromptLoader) -> None:
        self._llm = llm
        self._prompts = prompts

    async def _ask(self, prompt: str, text: str, schema: type[T], **variables: str) -> T:
        messages = [
            ChatMessage(role="system", content=self._prompts.load(prompt, **variables)),
            ChatMessage(role="user", content=text),
        ]
        return (await self._llm.structured(messages, schema, stage=prompt)).data

    async def explain(self, report: DetectiveReport) -> DetectiveStorySchema:
        return await self._ask("lab_detective", report.model_dump_json(), DetectiveStorySchema)

    async def draft(self, question: str) -> ExperimentDraftSchema:
        return await self._ask("lab_experiment", question, ExperimentDraftSchema)

    async def react(self, offer: str, batch: int) -> list[CustomerReaction]:
        people = {p.id: p for p in personas(batch)}
        described = "\n".join(f"id={p.id}: {p.segment}, {p.age} жас, {p.budget}, {p.habit}" for p in people.values())
        answer = await self._ask("lab_customers", offer, ReactionsSchema, people=described)
        given = {r.id: r for r in answer.reactions if r.id in people}
        # Жауапсыз кейіпкерді ойдан толтырмаймыз.
        if len(given) < BATCH:
            raise LLMResponseError("incomplete_batch")
        return [CustomerReaction(persona=p, choice=given[i].choice, reason=given[i].reason) for i, p in people.items()]

    async def opinion(self, request: CouncilRequest, baseline: ScenarioBaseline | None) -> Opinion:
        facts = "Қаржылық дерек жоқ. Сома ойлап таппа."
        if baseline is not None:
            facts = "Қаржылық болжам (тек агрегаттар): " + baseline.model_dump_json()
        said = "\n".join(f"{o.role.value} ({o.stance.value}): {o.argument}" for o in request.previous) or "әлі ешкім сөйлемеді"
        data = await self._ask(
            "lab_council", request.question, OpinionSchema, role=_ROLES[request.role], facts=facts, said=said
        )
        return Opinion(role=request.role, **data.model_dump())

    async def verdict(self, request: VerdictRequest) -> CouncilVerdictSchema:
        said = "\n".join(f"{o.role.value} ({o.stance.value}): {o.argument}" for o in request.opinions)
        return await self._ask("lab_council_verdict", request.question, CouncilVerdictSchema, said=said)
