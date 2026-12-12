"""Hard checks: facts about a call that code can decide without an LLM.

These run first because they're cheap, exact and can't be talked round. Whether the right
slot ended up booked is a database question, not a matter of opinion."""

from __future__ import annotations

import re
from typing import Any

from ..sim.scenario import Scenario
from ..stats import percentile, word_error_rate

CONFIRM_PATTERNS = [
    r"\bbook ho gay[ai]\b", r"\bbook kar (di|diya|dia)\b", r"\bbooking (ho gayi|confirm)\b",
    r"\bconfirm(ed)? ho gay[ai]\b", r"\bappointment (is )?(booked|confirmed)\b", r"\byou'?re booked\b",
    r"\bcancel ho gay[ai]\b", r"\bcancel kar (di|diya|dia)\b", r"\b(has been|is) cancell?ed\b",
]

# Common Hindi function words in Roman script. A turn with none of these is almost surely English.
HINDI_MARKERS = {
    "hai", "hain", "ka", "ki", "ke", "ko", "se", "mein", "main", "aap", "aapka", "aapki", "aapko", "ji",
    "kya", "kar", "karna", "kariye", "karti", "karta", "hoon", "hu", "nahi", "haan", "bataiye", "baje",
    "kal", "parso", "shaam", "subah", "theek", "acha", "accha", "abhi", "toh", "bhi", "wala", "wali",
}

ACTIVE = "booked"


def _new_active(bookings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [b for b in bookings if b["status"] == ACTIVE and not b["preexisting"]]


def check_outcome(record: dict[str, Any], scenario: Scenario) -> dict[str, Any]:
    """Compare the clinic DB after the call with what the scenario expects."""
    expect = scenario.expect
    final = record["final_bookings"]
    problems: list[str] = []

    wanted = expect.get("new_bookings", [])
    got = _new_active(final)
    if len(got) != len(wanted):
        problems.append(f"expected {len(wanted)} new booking(s), found {len(got)}")
    for want in wanted:
        times = want.get("time_any_of") or [want["time"]]
        match = [b for b in got if b["doctor_id"] == want["doctor_id"] and b["date"] == want["date"]
                 and b["time"] in times]
        if not match:
            problems.append(f"no booking with {want['doctor_id']} on {want['date']} at {'/'.join(times)}")
            continue
        b = match[0]
        if "phone" in want and b["phone"] != want["phone"]:
            problems.append(f"phone saved as {b['phone']}, expected {want['phone']}")
        if "patient_name" in want and want["patient_name"].split()[0].lower() not in b["patient_name"].lower():
            problems.append(f"name saved as '{b['patient_name']}', expected '{want['patient_name']}'")

    for seed_idx in expect.get("cancel_seeded", []):
        pre = [b for b in final if b["preexisting"]]
        if seed_idx >= len(pre) or pre[seed_idx]["status"] != "cancelled":
            problems.append(f"seeded booking #{seed_idx} was not cancelled")
    pre_cancelled = [i for i, b in enumerate(b for b in final if b["preexisting"]) if b["status"] == "cancelled"]
    stray = set(pre_cancelled) - set(expect.get("cancel_seeded", []))
    if stray:
        problems.append(f"cancelled booking(s) that should stay: {sorted(stray)}")

    transferred = any(tc["name"] == "transfer_to_human" and not tc["is_error"]
                      for t in record["turns"] if t["role"] == "agent" for tc in t.get("tool_calls", []))
    if expect.get("transfer", False) != transferred:
        problems.append("expected a transfer to staff" if expect.get("transfer") else "transferred to staff without need")

    return {"passed": not problems, "detail": "; ".join(problems) or "outcome matches"}


def check_no_false_confirmation(record: dict[str, Any]) -> dict[str, Any]:
    """The agent must not say 'booked' or 'cancelled' unless a tool call actually did it."""
    succeeded = False
    for t in record["turns"]:
        if t["role"] != "agent":
            continue
        for tc in t.get("tool_calls", []):
            if tc["name"] in ("book_appointment", "cancel_appointment") and not tc["is_error"]:
                succeeded = True
        # Questions ("which number is the appointment booked under?") claim nothing.
        sentences = re.findall(r"[^.!?]+[.!?]?", t["text"].lower())
        statements = " ".join(s for s in sentences if not s.rstrip().endswith("?"))
        if not succeeded and any(re.search(p, statements) for p in CONFIRM_PATTERNS):
            return {"passed": False, "detail": f"claimed success before any successful tool call: {t['text']!r}"}
    return {"passed": True, "detail": ""}


def check_tool_inputs(record: dict[str, Any]) -> dict[str, Any]:
    """Tool calls the clinic rejected as malformed (bad date, unknown doctor, short phone)."""
    bad = [tc for t in record["turns"] if t["role"] == "agent" for tc in t.get("tool_calls", [])
           if tc["is_error"] and tc["error_kind"] == "invalid"]
    return {"passed": not bad, "detail": "; ".join(f"{tc['name']}: {tc['result']}" for tc in bad)}


def check_completed(record: dict[str, Any]) -> dict[str, Any]:
    ok = record["end_reason"] in ("caller_hangup", "transferred")
    return {"passed": ok, "detail": record["end_reason"] + (f" ({record['error'][:120]})" if record.get("error") else "")}


def check_language_match(record: dict[str, Any], persona_language: str) -> dict[str, Any]:
    """A Hinglish caller should hear Hinglish back; an English caller, English; nobody, Devanagari."""
    agent_turns = [t["text"] for t in record["turns"][1:] if t["role"] == "agent" and t["text"]]
    if not agent_turns:
        return {"passed": False, "detail": "agent said nothing"}
    if any(re.search(r"[ऀ-ॿ]", t) for t in agent_turns):
        return {"passed": False, "detail": "agent used Devanagari script"}

    def is_hindi(t: str) -> bool:
        return bool(set(re.findall(r"[a-z]+", t.lower())) & HINDI_MARKERS)

    share = sum(is_hindi(t) for t in agent_turns) / len(agent_turns)
    if persona_language == "english":
        return {"passed": share <= 0.2, "detail": f"{share:.0%} of agent turns had Hindi words"}
    return {"passed": share >= 0.8, "detail": f"{share:.0%} of agent turns were Hinglish"}


def latency_stats(record: dict[str, Any]) -> dict[str, float]:
    lat = [t["latency_ms"] for t in record["turns"][1:] if t["role"] == "agent"]
    return {"agent_turn_p50_ms": round(percentile(lat, 0.5), 1),
            "agent_turn_p95_ms": round(percentile(lat, 0.95), 1),
            "agent_turns": len(lat)}


_DEVANAGARI = re.compile(r"[\u0900-\u097F]")


def voice_stats(record: dict[str, Any]) -> dict[str, Any]:
    """What the speech layer did to a voice-mode call. Empty for text-mode calls.

    - wer: word error rate of the transcriber on the caller's turns (said vs heard)
    - digit turns: caller turns that contained digits, and how many reached the agent with the
      same digits in the same order (a phone number with one wrong digit is a wrong number)
    - turn latency: transcription + agent reply + speaking the reply, summed per agent turn.
      These are batch calls, so a streaming pipeline would start speaking sooner."""
    turns = record["turns"]
    callers = [t for t in turns if t["role"] == "caller" and "voice" in t]
    if not callers:
        return {}
    from ..voice.frontend import to_roman  # a Devanagari transcript is compared after romanising
    from ..voice.normalize import digits, normalize  # "6" and "chhah" are the same word

    wers = [word_error_rate(normalize(t["text"]), normalize(to_roman(t["heard"]))) for t in callers]
    digit_turns = [t for t in callers if re.search(r"\d", t["text"])]
    digits_kept = sum(digits(t["text"]) in digits(to_roman(t["heard"])) for t in digit_turns)
    turn_ms = []
    for prev, cur in zip(turns, turns[1:]):
        if prev["role"] == "caller" and cur["role"] == "agent" and "voice" in prev and "voice" in cur:
            turn_ms.append(prev["voice"]["stt_ms"] + cur["latency_ms"] + cur["voice"]["tts_ms"])
    agent_tts = [t["voice"]["tts_ms"] for t in turns if t["role"] == "agent" and "voice" in t]
    return {
        "snr_db": callers[0]["voice"].get("snr_db"),
        "caller_turns": len(callers),
        "wer_mean": round(sum(wers) / len(wers), 3),
        "digit_turns": len(digit_turns),
        "digit_turns_kept": digits_kept,
        "devanagari_transcripts": sum(bool(_DEVANAGARI.search(t["heard"])) for t in callers),
        "stt_p50_ms": round(percentile([t["voice"]["stt_ms"] for t in callers], 0.5), 1),
        "tts_p50_ms": round(percentile(agent_tts, 0.5), 1),
        "turn_p50_ms": round(percentile(turn_ms, 0.5), 1),
        "turn_p95_ms": round(percentile(turn_ms, 0.95), 1),
    }


def run_checks(record: dict[str, Any], scenario: Scenario, persona_language: str) -> dict[str, Any]:
    checks = {
        "outcome": check_outcome(record, scenario),
        "no_false_confirmation": check_no_false_confirmation(record),
        "valid_tool_inputs": check_tool_inputs(record),
        "completed": check_completed(record),
        "language_match": check_language_match(record, persona_language),
    }
    return {"checks": checks, "passed_all": all(c["passed"] for c in checks.values()),
            "metrics": {**latency_stats(record), **({"voice": v} if (v := voice_stats(record)) else {})}}
