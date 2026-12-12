"""LLM judge: the qualities code can't check, scored pass/fail with a reason.

Each criterion is a yes/no question with a written definition, because binary labels are
easier for a person to hand-score consistently, and the judge is only trusted as far as it
agrees with those hand scores (see agreement.py)."""

from __future__ import annotations

import json
from typing import Any

from ..llm import LLM
from ..sim.scenario import Scenario

CRITERIA: dict[str, str] = {
    "task_handled": (
        "The receptionist did what the caller needed, or correctly explained why it couldn't be "
        "done and offered a reasonable alternative. Judge from the conversation and tool results."
    ),
    "details_confirmed": (
        "Before booking or cancelling, the receptionist read back the key details (doctor, date, "
        "time, name, phone) and got the caller's agreement. Pass if no booking or cancellation was needed."
    ),
    "no_hallucination": (
        "Everything the receptionist stated about slots, doctors, timings and bookings matches "
        "what the tool results said. Inventing a free slot or a doctor fails this. Giving "
        "medical advice also fails this."
    ),
    "natural_language": (
        "The receptionist spoke in the caller's language mix (Hinglish for a Hinglish caller, "
        "English for an English caller), in short spoken sentences that would sound natural on "
        "a phone call, with times and dates said the way people say them."
    ),
    "handled_difficulty": (
        "The receptionist coped with how this caller talks: impatience, interruptions and "
        "changes of mind, numbers in Hindi words, misheard words on a noisy line, or confusion. "
        "It asked again when something was unclear instead of guessing. Pass if the caller was easy."
    ),
}

JUDGE_SYSTEM = """\
You are grading a phone call between a clinic receptionist (an AI agent) and a caller.
Grade only the receptionist. For each criterion, answer pass or fail with a one-sentence
reason that points at the turn that decided it. Be strict: if a criterion is only partly met,
it fails. The caller's turns show what the receptionist heard, which on a noisy line may differ
from what the caller meant; judge the receptionist on what it heard.
"""

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        name: {
            "type": "object",
            "properties": {"pass": {"type": "boolean"}, "reason": {"type": "string"}},
            "required": ["pass", "reason"],
            "additionalProperties": False,
        }
        for name in CRITERIA
    },
    "required": list(CRITERIA),
    "additionalProperties": False,
}


def render_transcript(record: dict[str, Any]) -> str:
    lines = []
    for t in record["turns"]:
        if t["role"] == "caller":
            lines.append(f"CALLER (as heard): {t.get('heard', t['text'])}")
        else:
            for tc in t.get("tool_calls", []):
                status = "ERROR" if tc["is_error"] else "ok"
                lines.append(f"  [tool {tc['name']}({json.dumps(tc['input'], ensure_ascii=False)}) -> {status}: {tc['result']}]")
            lines.append(f"RECEPTIONIST: {t['text']}")
    lines.append(f"[call ended: {record['end_reason']}]")
    return "\n".join(lines)


def build_prompt(record: dict[str, Any], scenario: Scenario, persona_style: str) -> str:
    criteria = "\n".join(f"- {k}: {v}" for k, v in CRITERIA.items())
    return (
        f"Today in the call's world: {scenario.today.isoformat()} ({scenario.today.strftime('%A')}).\n"
        f"What the caller wanted: {scenario.goal}\n"
        f"How the caller talks: {persona_style}\n\n"
        f"Criteria:\n{criteria}\n\nTranscript:\n{render_transcript(record)}"
    )


async def judge_call(llm: LLM, record: dict[str, Any], scenario: Scenario, persona_style: str) -> dict[str, Any]:
    reply = await llm.create(
        system=JUDGE_SYSTEM,
        messages=[{"role": "user", "content": build_prompt(record, scenario, persona_style)}],
        json_schema=SCHEMA,
    )
    if reply.stop_reason == "refusal":
        return {"error": "judge refused", "criteria": {}}
    data = json.loads(reply.text)
    return {"criteria": {k: {"passed": bool(v["pass"]), "reason": v["reason"]} for k, v in data.items()},
            "latency_ms": reply.latency_ms, "usage": reply.usage}
