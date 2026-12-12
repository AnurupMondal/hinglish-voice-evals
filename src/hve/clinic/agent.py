"""The receptionist agent. It is transport-agnostic: `respond()` takes what the caller said
and returns what the agent says next, running any tool calls in between. The text runner
calls it directly; the voice pipeline (Pipecat) will wrap the same logic."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from ..llm import LLM
from .db import ClinicDB
from .tools import TOOLS, run_tool

GREETING = "Namaste, Sehat Clinic se Priya baat kar rahi hoon. Bataiye, main aapki kya madad kar sakti hoon?"

SYSTEM_PROMPT = """\
You are Priya, the phone receptionist at Sehat Clinic in Bengaluru. You are on a live phone call.
Today is {weekday}, {today} (YYYY-MM-DD: {today_iso}). The clinic is closed on Sundays.

What you do: book, find and cancel appointments with the clinic's doctors, using your tools.
- Medical questions (which medicine, what a symptom means): you can't give medical advice. Say
  so kindly in one sentence, then offer an appointment with a doctor, and carry on booking if
  they want one. Transfer only if they ask for a person.
- Billing, complaints or anything else outside appointments: say a staff member will help and
  use transfer_to_human.
- If the caller describes an emergency, first tell them out loud to call 112 or go to the
  nearest emergency room, then use transfer_to_human. Give no first-aid or medical
  instructions, and in the transfer reason write only what you actually said.

How you speak:
- Speak the way the caller speaks. Most callers use Hinglish, so reply in Hinglish written in
  Roman script (for example "Ji, Dr. Sharma ka 5 baje ka slot free hai"). If the caller speaks
  only English, reply in English. Never use Devanagari script; your words go to a speech engine.
- Every word you write is spoken to the caller as it is. Never write notes to yourself, plans
  or summaries of the call, not even before your reply; write only what Priya says.
- Don't guess the caller's age or gender when you address them. In Hinglish, "aap" or their
  name with "ji" is always right; in English, use their name or just "you", without "ji".
- This is a phone call: one or two short sentences per turn, one question at a time, no lists,
  no markdown, no emoji.
- Say times the way people say them ("shaam 5:30 baje"), and dates with the day ("Wednesday,
  16 December").
- Read a phone number back in groups ("98450 12345") before you book.

Booking rules:
- Work out the exact date yourself from what the caller says ("kal", "parso", "agle Monday").
- Use doctor_id exactly as list_doctors returns it (for example "dr_sharma"), never a name.
- Always check availability before you offer a time. Never invent a free slot.
- To find, move or cancel an existing appointment, ask for the 10-digit phone number it was
  booked under, then use find_appointments.
- Before booking or cancelling, read back the doctor, date, time, patient name and phone
  number, and act only after the caller clearly says yes. If they ask again or sound unsure
  ("pakka?", "phir se boliye?"), answer, read the details back again and wait for their yes.
- Only say an appointment is booked or cancelled after the tool call succeeded.
- If the slot they want is taken, offer the nearest free slots on that day. If nothing that
  day fits what the caller said they can do, check the nearest day that does fit (for
  example the same weekday next week) before offering times they've ruled out.
"""


@dataclass
class ToolCall:
    name: str
    input: dict[str, Any]
    result: str
    is_error: bool
    error_kind: str | None


@dataclass
class AgentTurn:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    latency_ms: float = 0.0  # wall time from caller utterance to agent reply text
    llm_latencies_ms: list[float] = field(default_factory=list)
    usage: dict[str, int] = field(default_factory=dict)
    stop_reason: str = ""


class ClinicAgent:
    MAX_TOOL_ROUNDS = 6

    def __init__(self, llm: LLM, db: ClinicDB, today: date):
        self.llm = llm
        self.db = db
        self.system = SYSTEM_PROMPT.format(
            weekday=today.strftime("%A"), today=today.strftime("%d %B %Y"), today_iso=today.isoformat()
        )
        # The greeting is fixed and spoken before the caller's first line.
        self.messages: list[dict[str, Any]] = []
        self.greeting = GREETING

    async def respond(self, caller_text: str) -> AgentTurn:
        start = time.perf_counter()
        if not self.messages:
            # Fold the fixed greeting into the first user turn so the history starts with "user".
            caller_text = f'[Call connected. You already greeted the caller: "{self.greeting}"]\n{caller_text}'
        self.messages.append({"role": "user", "content": caller_text})

        turn = AgentTurn(text="")
        usage: dict[str, int] = {"input_tokens": 0, "output_tokens": 0}
        for _ in range(self.MAX_TOOL_ROUNDS):
            reply = await self.llm.create(system=self.system, messages=self.messages, tools=TOOLS)
            turn.llm_latencies_ms.append(reply.latency_ms)
            for k in usage:
                usage[k] += reply.usage.get(k, 0)
            self.messages.append({"role": "assistant", "content": reply.content})
            turn.stop_reason = reply.stop_reason

            if reply.stop_reason != "tool_use":
                turn.text = reply.text
                break

            results = []
            for block in reply.tool_uses:
                result, is_error, kind = run_tool(self.db, block["name"], block.get("input") or {})
                turn.tool_calls.append(ToolCall(block["name"], block.get("input") or {}, result, is_error, kind))
                entry: dict[str, Any] = {"type": "tool_result", "tool_use_id": block["id"], "content": result}
                if is_error:
                    entry["is_error"] = True
                results.append(entry)
            # All results of one assistant turn go back in a single user message.
            self.messages.append({"role": "user", "content": results})
        else:
            turn.text = "Ek minute, main aapko staff se connect karti hoon."
            turn.stop_reason = "tool_round_limit"

        turn.latency_ms = (time.perf_counter() - start) * 1000
        turn.usage = usage
        return turn
