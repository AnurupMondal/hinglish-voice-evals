"""The simulated caller: an LLM playing a persona with a goal."""

from __future__ import annotations

import json
from typing import Any

from ..llm import LLM
from .scenario import Persona, Scenario

HANGUP = "<hangup>"

LANGUAGE_NOTES = {
    "hinglish": "You speak Hinglish: Hindi and English mixed the way people in Bengaluru or Delhi do, in Roman script.",
    "hindi_heavy": "You speak mostly Hindi with a few English words (doctor, appointment, slot), in Roman script.",
    "english": "You speak Indian English only. You understand Hindi but you reply in English.",
}

CALLER_PROMPT = """\
You are role-playing a person phoning a clinic's receptionist. This is a test of the
receptionist, so stay fully in character and never mention that you are simulated.

Who you are and how you talk: {style}
Language: {language}

Your goal on this call: {goal}

Facts you know (use them when asked, in your own way of speaking):
{facts}

Rules:
- Reply with only the words you say aloud on the phone, in Roman script. No narration, no
  stage directions, no quotes, no emoji.
- Keep each turn short, like real speech: usually one sentence.
- Don't volunteer every fact at once; answer what the receptionist asks.
- Accept an offer only if it fits your goal. If the receptionist gets a detail wrong when
  reading it back (date, time, phone, name), correct them.
- Your goal is done only once the receptionist tells you it has actually been done (for
  example "booked ho gaya"). When she reads details back and asks you to confirm, just say
  yes or correct her, and stay on the line; don't say goodbye in that same turn.
- When your goal is done, or it clearly can't be done, say a short goodbye and end your
  final message with {hangup}.
"""


class Caller:
    def __init__(self, llm: LLM, persona: Persona, scenario: Scenario):
        self.llm = llm
        self.persona = persona
        self.scenario = scenario
        self.system = CALLER_PROMPT.format(
            style=persona.style,
            language=LANGUAGE_NOTES.get(persona.language, persona.language),
            goal=scenario.goal,
            facts=json.dumps(scenario.facts, ensure_ascii=False, indent=2),
            hangup=HANGUP,
        )
        # From the caller's side the receptionist is the "user".
        self.messages: list[dict[str, Any]] = []

    async def speak(self, agent_text: str) -> tuple[str, bool, float, dict[str, int]]:
        """Returns (what the caller says, whether they hung up, LLM latency, token usage)."""
        self.messages.append({"role": "user", "content": agent_text or "..."})
        reply = await self.llm.create(system=self.system, messages=self.messages)
        self.messages.append({"role": "assistant", "content": reply.content})
        text = reply.text
        hung_up = HANGUP in text
        return text.replace(HANGUP, "").strip(), hung_up, reply.latency_ms, reply.usage
