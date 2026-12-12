import json
import random

from hve.llm import DryRunLLM
from hve.runner import plan_calls, run_suite
from hve.scoring.agreement import agreement
from hve.sim.noise import add_line_noise
from hve.sim.scenario import load_personas, load_scenarios
from hve.stats import cohens_kappa, percentile


def test_noise_is_deterministic_and_off_at_zero():
    text = "kal shaam paanch baje Dr. Sharma ka slot chahiye, number 9845012345"
    assert add_line_noise(text, 0.0, random.Random(1)) == text
    a = add_line_noise(text, 0.5, random.Random("call-1"))
    b = add_line_noise(text, 0.5, random.Random("call-1"))
    assert a == b and a != text


def test_kappa_and_percentile():
    assert cohens_kappa([True, False, True, False], [True, False, True, False]) == 1.0
    assert cohens_kappa([True, True, False, False], [True, False, True, False]) == 0.0
    assert cohens_kappa([True, True], [True, True]) is None
    assert percentile([1, 2, 3, 4], 0.5) == 2.5


def test_agreement_report():
    judged = {"a": {"x": True}, "b": {"x": False}, "c": {"x": True}}
    human = {"a": {"x": True}, "b": {"x": True}, "c": {"x": True}, "d": {"x": False}}
    r = agreement(judged, human)
    assert r["n_calls"] == 3 and r["criteria"]["x"]["agreement"] == round(2 / 3, 3)


async def test_hundred_calls_run_at_once(tmp_path, data_dir):
    scenarios = load_scenarios(data_dir / "scenarios")
    personas = load_personas(data_dir / "personas")
    specs = plan_calls(scenarios, personas, repeats=2)[:100]
    seeds = iter(range(10**6))
    out = await run_suite(
        specs,
        agent_llm_factory=lambda: DryRunLLM("agent", seed=next(seeds), min_ms=20, max_ms=60),
        caller_llm_factory=lambda: DryRunLLM("caller", seed=next(seeds), min_ms=20, max_ms=60),
        out_dir=tmp_path / "run", concurrency=100, meta={"dry_run": True},
    )
    lines = (out / "calls.jsonl").read_text().splitlines()
    manifest = json.loads((out / "manifest.json").read_text())
    assert len(lines) == 100 and manifest["peak_in_flight"] == 100
    # 100 calls of ~3 LLM turns at 20-60 ms each finish far faster than running them one by one.
    assert manifest["wall_time_s"] < 2.0
