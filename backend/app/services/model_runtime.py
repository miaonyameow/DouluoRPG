"""App-scoped async clients. Usage records contain no request text or credentials."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import OrderedDict, deque
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from typing import Callable

from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class Call:
    role: str
    model: str
    streaming: bool
    protocol: str = "openai"
    reused: bool = False
    status: str = "interrupted"
    elapsed_ms: int = 0
    first_text_ms: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_tokens: int | None = None
    cache_write_tokens: int | None = None
    thought_tokens: int | None = None
    estimated_cost: float | None = None
    currency: str | None = None
    fallback: bool = False
    failover_from: str | None = None
    http_status: int | None = None
    model_version: str | None = None

    def __post_init__(self):
        self.started = time.monotonic()

    def observe(self, response) -> None:
        usage = getattr(response, "usage", None)
        if usage is not None:
            self.input_tokens = getattr(usage, "prompt_tokens", None)
            self.output_tokens = getattr(usage, "completion_tokens", None)
            self.thought_tokens = getattr(
                getattr(usage, "completion_tokens_details", None), "reasoning_tokens", None
            )
            self.cached_tokens = getattr(
                getattr(usage, "prompt_tokens_details", None), "cached_tokens", None
            )
        if not response.choices:
            return
        choice = response.choices[0]
        body = choice.delta if self.streaming else choice.message
        if self.first_text_ms is None and getattr(body, "content", None):
            self.first_text_ms = self.elapsed()
        if choice.finish_reason:
            self.status = str(choice.finish_reason)

    def estimate(self, pricing):
        if pricing.input is None or pricing.output is None:
            return
        counts = (
            self.input_tokens,
            self.output_tokens,
            self.cached_tokens or 0,
            self.cache_write_tokens or 0,
        )
        if not all(type(x) is int and 0 <= x <= 10**12 for x in counts):
            return
        total, out, read, write = counts
        if read + write > total:
            return
        cached = pricing.input if pricing.cached is None else pricing.cached
        created = pricing.input if pricing.write is None else pricing.write
        self.currency = pricing.currency
        self.estimated_cost = (
            (total - read - write) * pricing.input
            + read * cached
            + write * created
            + out * pricing.output
        ) / 1_000_000

    def elapsed(self) -> int:
        return round((time.monotonic() - self.started) * 1000)


@dataclass
class Entry:
    client: Any
    users: int = 0
    retired: bool = False

    async def retire(self):
        self.retired = True
        if self.users == 0:
            try:
                await self.client.close()
            except Exception:
                logger.warning("Model connection cleanup failed")


class ModelRuntime:
    def __init__(self, capacity: int = 12):
        self.capacity = capacity
        self.cooldowns = {}
        self.pool: OrderedDict[tuple, Entry] = OrderedDict()
        self.calls: deque[Call] = deque(maxlen=200)

    async def invalidate(self):
        entries = list(self.pool.values())
        self.pool.clear()
        self.cooldowns.clear()
        for entry in entries:
            await entry.retire()

    @asynccontextmanager
    async def request(self, role, profile, streaming: bool, factory: Callable):
        key = (profile.connection.identity(), profile.base_url, profile.api_key, streaming)
        entry = self.pool.pop(key, None)
        call = Call(
            role,
            profile.model_name,
            streaming,
            protocol=profile.connection.protocol,
            reused=entry is not None,
        )
        if entry is None:
            entry = Entry(factory(profile, streaming=streaming))
        self.pool[key] = entry
        entry.users += 1
        try:
            if len(self.pool) > self.capacity:
                _, old = self.pool.popitem(last=False)
                await old.retire()
            yield entry.client, call
        except (asyncio.CancelledError, GeneratorExit):
            call.status = "cancelled"
            raise
        except Exception as exc:
            call.http_status = getattr(exc, "status_code", None)
            call.status = "error"
            raise
        finally:
            call.estimate(profile.connection.pricing)
            call.elapsed_ms = call.elapsed()
            self.calls.appendleft(call)
            entry.users -= 1
            if entry.retired and not entry.users:
                await entry.retire()

    def stats(self):
        return {"clients": len(self.pool), "calls": [asdict(call) for call in self.calls]}


# FastAPI lifespan and HTTP requests may be in separate tasks on the same loop.
_runtimes: dict[asyncio.AbstractEventLoop, ModelRuntime] = {}


def current_runtime() -> ModelRuntime | None:
    return _runtimes.get(asyncio.get_running_loop())


@asynccontextmanager
async def model_lifespan():
    loop = asyncio.get_running_loop()
    runtime = ModelRuntime()
    _runtimes[loop] = runtime
    try:
        yield runtime
    finally:
        _runtimes.pop(loop, None)
        await runtime.invalidate()


@asynccontextmanager
async def model_request(role, profile, streaming: bool, factory: Callable):
    runtime = current_runtime()
    # CLI and standalone tests have no application shutdown event.
    owner = runtime or ModelRuntime()
    try:
        async with owner.request(role, profile, streaming, factory) as pair:
            yield pair
    finally:
        if runtime is None:
            await owner.invalidate()
