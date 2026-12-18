"""App-scoped async clients. Usage records contain no request text or credentials."""
from __future__ import annotations

import asyncio
import logging
import time
from collections import OrderedDict, deque
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from typing import Callable

from openai import AsyncOpenAI

logger = logging.getLogger(__name__)


@dataclass
class Call:
    role: str
    model: str
    streaming: bool
    reused: bool = False
    status: str = "interrupted"
    elapsed_ms: int = 0
    first_text_ms: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_tokens: int | None = None
    fallback: bool = False

    def __post_init__(self):
        self.started = time.monotonic()

    def observe(self, response) -> None:
        usage = getattr(response, "usage", None)
        if usage is not None:
            self.input_tokens = getattr(usage, "prompt_tokens", None)
            self.output_tokens = getattr(usage, "completion_tokens", None)
            self.cached_tokens = getattr(getattr(usage, "prompt_tokens_details", None), "cached_tokens", None)
        if not response.choices:
            return
        choice = response.choices[0]
        body = choice.delta if self.streaming else choice.message
        if self.first_text_ms is None and getattr(body, "content", None):
            self.first_text_ms = self.elapsed()
        if choice.finish_reason:
            self.status = str(choice.finish_reason)

    def elapsed(self) -> int:
        return round((time.monotonic() - self.started) * 1000)


@dataclass
class Entry:
    client: AsyncOpenAI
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
        self.pool: OrderedDict[tuple, Entry] = OrderedDict()
        self.calls: deque[Call] = deque(maxlen=200)

    async def invalidate(self):
        entries = list(self.pool.values())
        self.pool.clear()
        for entry in entries:
            await entry.retire()

    @asynccontextmanager
    async def request(self, role, profile, streaming: bool, factory: Callable):
        key = (profile.base_url, profile.api_key, streaming)
        entry = self.pool.pop(key, None)
        call = Call(role, profile.model_name, streaming, reused=entry is not None)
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
        except Exception:
            call.status = "error"
            raise
        finally:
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
