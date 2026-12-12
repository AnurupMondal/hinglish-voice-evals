from datetime import date

from hve.clinic.agent import ClinicAgent
from hve.clinic.db import ClinicDB
from hve.llm import ScriptedLLM, text_block, tool_use_block

MON = date(2026, 12, 14)


async def test_tool_loop_books_and_replies():
    llm = ScriptedLLM([
        [text_block("Ek second."), tool_use_block("t1", "check_availability", {"doctor_id": "dr_sharma", "date": "2026-12-15"})],
        [tool_use_block("t2", "book_appointment", {"doctor_id": "dr_sharma", "date": "2026-12-15", "time": "18:00",
                                                   "patient_name": "Rohit Verma", "phone": "9845012345"})],
        "Ji, aapka appointment kal shaam 6 baje book ho gaya hai.",
    ])
    db = ClinicDB(MON)
    agent = ClinicAgent(llm, db, MON)
    turn = await agent.respond("Haan, booking kar dijiye")

    assert turn.text.startswith("Ji, aapka appointment")
    assert [tc.name for tc in turn.tool_calls] == ["check_availability", "book_appointment"]
    assert not any(tc.is_error for tc in turn.tool_calls)
    assert len(turn.llm_latencies_ms) == 3
    assert db.snapshot()[0]["time"] == "18:00"

    # History alternates correctly and tool results come back in one user message per round.
    roles = [m["role"] for m in agent.messages]
    assert roles == ["user", "assistant", "user", "assistant", "user", "assistant"]
    assert agent.messages[2]["content"][0]["type"] == "tool_result"
    assert "Monday, 14 December 2026" in agent.system


async def test_tool_error_is_returned_to_the_model():
    llm = ScriptedLLM([
        [tool_use_block("t1", "check_availability", {"doctor_id": "dr_sharma", "date": "kal"})],
        "Maaf kijiye, kaunsi date?",
    ])
    agent = ClinicAgent(llm, ClinicDB(MON), MON)
    turn = await agent.respond("kal ka slot")
    assert turn.tool_calls[0].is_error and turn.tool_calls[0].error_kind == "invalid"
    assert agent.messages[2]["content"][0]["is_error"] is True
