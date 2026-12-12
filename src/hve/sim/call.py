"""One simulated call, from greeting to hang-up, recorded turn by turn."""

from __future__ import annotations

import random
import time
import traceback
from dataclasses import asdict
from typing import TYPE_CHECKING, Any

from ..clinic.agent import ClinicAgent
from ..clinic.db import ClinicDB
from ..llm import LLM
from .caller import Caller
from .scenario import Persona, Scenario

if TYPE_CHECKING:
    from ..voice.channel import Channel

MAX_TURNS = 16


async def run_call(
    *,
    call_id: str,
    scenario: Scenario,
    persona: Persona,
    agent_llm: LLM,
    caller_llm: LLM,
    seed: int = 0,
    max_turns: int = MAX_TURNS,
    channel: "Channel | None" = None,
) -> dict[str, Any]:
    if channel is None:
        from ..voice.channel import TextChannel
        channel = TextChannel()
    db = ClinicDB(today=scenario.today)
    db.seed(scenario.seed_bookings)
    agent = ClinicAgent(agent_llm, db, scenario.today)
    caller = Caller(caller_llm, persona, scenario)
    rng = random.Random(f"{call_id}:{seed}")

    turns: list[dict[str, Any]] = [{"role": "agent", "text": agent.greeting, "tool_calls": [], "latency_ms": 0.0}]
    usage = {"agent": {"input_tokens": 0, "output_tokens": 0}, "caller": {"input_tokens": 0, "output_tokens": 0}}
    end_reason = "max_turns"
    error = None
    started = time.time()
    agent_text = agent.greeting

    try:
        voice = await channel.agent_out(agent.greeting, f"{call_id}_t00_agent")
        if voice:
            turns[0]["voice"] = voice
        for _ in range(max_turns):
            said, hung_up, caller_ms, caller_usage = await caller.speak(agent_text)
            for k, v in caller_usage.items():
                usage["caller"][k] = usage["caller"].get(k, 0) + v
            heard, voice = await channel.caller_to_agent(said, persona, rng, f"{call_id}_t{len(turns):02d}_caller")
            turns.append({"role": "caller", "text": said, "heard": heard, "latency_ms": caller_ms,
                          **({"voice": voice} if voice else {})})
            if hung_up:
                end_reason = "caller_hangup"
                break
            reply = await agent.respond(heard)
            for k, v in reply.usage.items():
                usage["agent"][k] = usage["agent"].get(k, 0) + v
            turns.append({
                "role": "agent",
                "text": reply.text,
                "tool_calls": [asdict(tc) for tc in reply.tool_calls],
                "latency_ms": reply.latency_ms,
                "llm_latencies_ms": reply.llm_latencies_ms,
                "stop_reason": reply.stop_reason,
            })
            if reply.text:
                voice = await channel.agent_out(reply.text, f"{call_id}_t{len(turns) - 1:02d}_agent")
                if voice:
                    turns[-1]["voice"] = voice
            agent_text = reply.text
            if any(tc.name == "transfer_to_human" and not tc.is_error for tc in reply.tool_calls):
                end_reason = "transferred"
                break
    except Exception as e:  # a failed call is a result, not a crash of the whole run
        end_reason = "error"
        error = f"{type(e).__name__}: {e}\n{traceback.format_exc(limit=3)}"

    return {
        "call_id": call_id,
        "scenario_id": scenario.id,
        "persona_id": persona.id,
        "seed": seed,
        "turns": turns,
        "end_reason": end_reason,
        "error": error,
        "final_bookings": db.snapshot(),
        "duration_s": round(time.time() - started, 3),
        "usage": usage,
    }
