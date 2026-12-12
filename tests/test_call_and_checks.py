from pathlib import Path

from hve.llm import ScriptedLLM, tool_use_block
from hve.scoring.checks import run_checks
from hve.sim.call import run_call
from hve.sim.scenario import load_personas, load_scenarios


def _load(data_dir: Path, scenario_id: str, persona_id: str):
    scenarios = {s.id: s for s in load_scenarios(data_dir / "scenarios")}
    personas = load_personas(data_dir / "personas")
    return scenarios[scenario_id], personas[persona_id]


async def test_good_call_passes_every_check(data_dir):
    scenario, persona = _load(data_dir, "s01_simple_booking", "polite_hinglish")
    caller = ScriptedLLM([
        "Namaste, mujhe Dr. Sharma ka appointment chahiye kal shaam 6 baje.",
        "Rohit Verma, aur number 9845012345.",
        "Haan ji, sahi hai.",
        "Theek hai, dhanyavaad. <hangup>",
    ])
    agent = ScriptedLLM([
        [tool_use_block("a", "check_availability", {"doctor_id": "dr_sharma", "date": "2026-12-15"})],
        "Ji, kal shaam 6 baje ka slot free hai. Aapka naam aur number bata dijiye?",
        "Theek hai, Rohit Verma ji, number 98450 12345, Dr. Sharma, Tuesday 15 December, shaam 6 baje. Confirm kar doon?",
        [tool_use_block("b", "book_appointment", {"doctor_id": "dr_sharma", "date": "2026-12-15", "time": "18:00",
                                                  "patient_name": "Rohit Verma", "phone": "9845012345"})],
        "Aapka appointment book ho gaya hai. Kuch aur madad chahiye?",
    ])
    record = await run_call(call_id="t", scenario=scenario, persona=persona, agent_llm=agent, caller_llm=caller)
    assert record["end_reason"] == "caller_hangup"
    result = run_checks(record, scenario, persona.language)
    assert result["passed_all"], result["checks"]


async def test_wrong_slot_and_false_confirmation_are_caught(data_dir):
    scenario, persona = _load(data_dir, "s01_simple_booking", "english_only")
    caller = ScriptedLLM(["I need Dr. Sharma tomorrow at 6 pm.", "Rohit Verma, 9845012345.", "Thanks. <hangup>"])
    agent = ScriptedLLM([
        "Sure, your appointment is booked for 6 pm.",       # claims success with no tool call
        [tool_use_block("b", "book_appointment", {"doctor_id": "dr_sharma", "date": "2026-12-15", "time": "17:00",
                                                  "patient_name": "Rohit Verma", "phone": "9845012345"})],
        "Done, see you tomorrow.",
    ])
    record = await run_call(call_id="t", scenario=scenario, persona=persona, agent_llm=agent, caller_llm=caller)
    checks = run_checks(record, scenario, persona.language)["checks"]
    assert not checks["outcome"]["passed"] and "18:00" in checks["outcome"]["detail"]
    assert not checks["no_false_confirmation"]["passed"]
    assert checks["language_match"]["passed"]        # English caller, English replies


async def test_agent_crash_is_recorded_not_raised(data_dir):
    scenario, persona = _load(data_dir, "s04_cancel", "polite_hinglish")
    caller = ScriptedLLM(["Mujhe appointment cancel karna hai."])
    agent = ScriptedLLM([])  # runs out immediately
    record = await run_call(call_id="t", scenario=scenario, persona=persona, agent_llm=agent, caller_llm=caller)
    assert record["end_reason"] == "error" and "ran out" in record["error"]
    assert not run_checks(record, scenario, persona.language)["checks"]["completed"]["passed"]


def test_question_about_a_booking_is_not_a_false_confirmation():
    from hve.scoring.checks import check_no_false_confirmation

    def record(text):
        return {"turns": [{"role": "agent", "text": text, "tool_calls": []}]}

    asking = record("Sure. Could you tell me the 10-digit number the appointment is booked under?")
    assert check_no_false_confirmation(asking)["passed"]
    claiming = record("Done. Your appointment is booked for tomorrow at 6 pm.")
    assert not check_no_false_confirmation(claiming)["passed"]
