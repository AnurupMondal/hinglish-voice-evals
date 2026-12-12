"""A thin LLM interface so the agent, caller and judge can run on Claude or on scripted fakes.

Messages and content blocks use the Anthropic Messages API shape (plain dicts), so the
Claude implementation passes them through and the fakes only have to imitate that shape.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from .config import RoleConfig

FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Models that accept the server-side refusal fallback. Others (Haiku 5.5, for one) don't.
FALLBACK_MODELS = ("claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5")


@dataclass
class LLMReply:
    content: list[dict[str, Any]]
    stop_reason: str
    latency_ms: float
    model: str = ""
    usage: dict[str, int] = field(default_factory=dict)

    @property
    def text(self) -> str:
        return "".join(b["text"] for b in self.content if b.get("type") == "text").strip()

    @property
    def tool_uses(self) -> list[dict[str, Any]]:
        return [b for b in self.content if b.get("type") == "tool_use"]


class LLM(Protocol):
    async def create(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        json_schema: dict[str, Any] | None = None,
    ) -> LLMReply: ...


class ClaudeLLM:
    """Calls Claude through the official SDK (AsyncAnthropic)."""

    def __init__(self, role: RoleConfig, *, refusal_fallback: bool = True, client: Any = None):
        import anthropic

        self.role = role
        self.refusal_fallback = refusal_fallback and role.model.startswith(FALLBACK_MODELS)
        # The SDK resolves credentials itself: ANTHROPIC_API_KEY, or an `ant auth login` profile.
        self.client = client or anthropic.AsyncAnthropic(max_retries=4)

    async def create(self, *, system, messages, tools=None, json_schema=None) -> LLMReply:
        output_config: dict[str, Any] = {"effort": self.role.effort}
        if json_schema is not None:
            output_config["format"] = {"type": "json_schema", "schema": json_schema}
        kwargs: dict[str, Any] = dict(
            model=self.role.model,
            max_tokens=self.role.max_tokens,
            system=system,
            messages=messages,
            output_config=output_config,
        )
        if tools:
            kwargs["tools"] = tools

        start = time.perf_counter()
        if self.refusal_fallback:
            resp = await self.client.beta.messages.create(
                betas=[FALLBACK_BETA], fallbacks="default", **kwargs
            )
        else:
            resp = await self.client.messages.create(**kwargs)
        latency_ms = (time.perf_counter() - start) * 1000

        usage = {
            "input_tokens": resp.usage.input_tokens or 0,
            "output_tokens": resp.usage.output_tokens or 0,
        }
        # Blocks go back into the history unchanged (thinking blocks included), as the API expects.
        content = [b.model_dump(mode="json", exclude_none=True) for b in resp.content]
        return LLMReply(
            content=content,
            stop_reason=resp.stop_reason or "",
            latency_ms=latency_ms,
            model=resp.model,
            usage=usage,
        )


class ScriptedLLM:
    """Replays a fixed list of replies. Used by the offline tests and the dry run."""

    def __init__(self, replies: list[list[dict[str, Any]] | str], *, latency_ms: float = 1.0):
        self.replies = list(replies)
        self.latency_ms = latency_ms
        self.calls: list[dict[str, Any]] = []

    async def create(self, *, system, messages, tools=None, json_schema=None) -> LLMReply:
        self.calls.append({"system": system, "messages": list(messages), "tools": tools})
        if not self.replies:
            raise RuntimeError("ScriptedLLM ran out of replies")
        reply = self.replies.pop(0)
        content = [{"type": "text", "text": reply}] if isinstance(reply, str) else reply
        stop = "tool_use" if any(b["type"] == "tool_use" for b in content) else "end_turn"
        return LLMReply(content=content, stop_reason=stop, latency_ms=self.latency_ms, model="scripted")


def text_block(text: str) -> dict[str, Any]:
    return {"type": "text", "text": text}


def tool_use_block(id_: str, name: str, input_: dict[str, Any]) -> dict[str, Any]:
    return {"type": "tool_use", "id": id_, "name": name, "input": input_}


class DryRunLLM:
    """A stand-in with random latency, for testing the runner's plumbing without API calls.

    As a caller it says one line and then hangs up; as an agent it gives a fixed reply."""

    def __init__(self, role: str, *, seed: int = 0, min_ms: float = 50, max_ms: float = 400):
        import random

        self.role = role
        self.rng = random.Random(seed)
        self.min_ms, self.max_ms = min_ms, max_ms
        self.turn = 0

    async def create(self, *, system, messages, tools=None, json_schema=None) -> LLMReply:
        import asyncio

        delay = self.rng.uniform(self.min_ms, self.max_ms)
        await asyncio.sleep(delay / 1000)
        self.turn += 1
        if self.role == "caller":
            text = "Haan ji, mujhe Dr. Sharma ka appointment chahiye." if self.turn == 1 else "Theek hai, thank you. <hangup>"
        else:
            text = "Ji zaroor, aap kis din aana chahenge?"
        return LLMReply(content=[text_block(text)], stop_reason="end_turn", latency_ms=delay, model="dry-run")
