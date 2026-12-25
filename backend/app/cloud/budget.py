"""Видеокарта уақытының күндік шегі және келушінің сағаттық шегі.

Modal контейнерді соңғы сұраныстан кейін тағы ``idle_s`` секунд қосулы ұстайды және
сол уақытқа да ақы алады. Сондықтан тек жауап уақыты емес, карта қосулы тұрған
барлық уақыт есептеледі: есеп нақты шығыннан кем болмайды.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol

import httpx


class Ledger(Protocol):
    """Күн -> жұмсалған секунд. Modal-да қайта іске қосылғанда да сақталады."""

    async def load(self, day: str) -> float: ...

    async def save(self, day: str, seconds: float) -> None: ...


class MemoryLedger:
    def __init__(self) -> None:
        self.days: dict[str, float] = {}

    async def load(self, day: str) -> float:
        return self.days.get(day, 0.0)

    async def save(self, day: str, seconds: float) -> None:
        self.days[day] = seconds


class GpuBudget:
    def __init__(
        self, ledger: Ledger, daily_s: float, idle_s: float, clock: Callable[[], float] = time.time
    ) -> None:
        self._ledger = ledger
        self._daily_s = daily_s
        self._idle_s = idle_s
        self._clock = clock
        self._awake_until = 0.0

    def _day(self) -> str:
        return datetime.fromtimestamp(self._clock(), UTC).date().isoformat()

    @property
    def awake(self) -> bool:
        return self._clock() < self._awake_until

    async def left(self) -> float:
        return max(0.0, self._daily_s - await self._ledger.load(self._day()))

    async def spend(self, started: float) -> None:
        """Сұраныс аяқталды: карта ``started`` сәтінен қазірге дейін + ``idle_s`` қосулы."""
        until = self._clock() + self._idle_s
        added = until - max(self._awake_until, started)
        if added <= 0:
            return
        self._awake_until = until
        day = self._day()
        await self._ledger.save(day, await self._ledger.load(day) + added)


class MeteredTransport(httpx.AsyncBaseTransport):
    """Модельге кететін әр сұранысты шекпен тексеріп, уақытын есепке жазады."""

    def __init__(self, inner: httpx.AsyncBaseTransport, budget: GpuBudget, clock: Callable[[], float] = time.time) -> None:
        self._inner = inner
        self._budget = budget
        self._clock = clock

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if await self._budget.left() <= 0:
            return httpx.Response(429, request=request)
        started = self._clock()
        try:
            return await self._inner.handle_async_request(request)
        finally:
            await self._budget.spend(started)


class VisitorLimit:
    """Бір келушінің сағаттық сұраныс саны. Мекенжайдың өзі емес, хэші жадта ғана тұрады."""

    def __init__(self, per_hour: int, clock: Callable[[], float] = time.time) -> None:
        self._per_hour = per_hour
        self._clock = clock
        self._seen: dict[str, deque[float]] = {}

    def allow(self, visitor: str) -> bool:
        now = self._clock()
        for key in [k for k, times in self._seen.items() if times[-1] < now - 3600]:
            del self._seen[key]
        times = self._seen.setdefault(visitor, deque())
        while times and times[0] < now - 3600:
            times.popleft()
        if len(times) >= self._per_hour:
            return False
        times.append(now)
        return True
