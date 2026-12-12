"""Runs many calls at once and writes them to a run folder.

Each call is independent (own clinic DB, own conversation), so concurrency is limited only by
the API's rate limits. A semaphore caps how many calls are in flight; results stream to
calls.jsonl as they finish, so a run that dies halfway still leaves usable data."""

from __future__ import annotations

import asyncio
import hashlib
import json
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .clinic.agent import SYSTEM_PROMPT
from .llm import LLM
from .sim.call import run_call
from .sim.scenario import Persona, Scenario


@dataclass(frozen=True)
class CallSpec:
    call_id: str
    scenario: Scenario
    persona: Persona
    seed: int


def plan_calls(scenarios: list[Scenario], personas: dict[str, Persona], repeats: int,
               only_personas: list[str] | None = None) -> list[CallSpec]:
    specs = []
    for s in scenarios:
        for pid in s.personas:
            if only_personas and pid not in only_personas:
                continue
            if pid not in personas:
                raise KeyError(f"Scenario {s.id} names unknown persona '{pid}'")
            for r in range(repeats):
                specs.append(CallSpec(f"{s.id}__{pid}__r{r}", s, personas[pid], r))
    return specs


def _git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


async def run_suite(
    specs: list[CallSpec],
    *,
    agent_llm_factory: Callable[[], LLM],
    caller_llm_factory: Callable[[], LLM],
    out_dir: Path,
    concurrency: int,
    meta: dict[str, Any],
    on_done: Callable[[dict[str, Any], int, int], None] | None = None,
    channel: Any = None,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "git_commit": _git_commit(),
        "agent_prompt_sha": hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest()[:12],
        "n_calls": len(specs),
        "concurrency": concurrency,
        **meta,
    }
    sem = asyncio.Semaphore(concurrency)
    lock = asyncio.Lock()
    done = 0
    in_flight = 0
    peak_in_flight = 0
    calls_path = out_dir / "calls.jsonl"
    calls_path.write_text("")
    started = time.perf_counter()

    async def one(spec: CallSpec) -> None:
        nonlocal done, in_flight, peak_in_flight
        async with sem:
            in_flight += 1
            peak_in_flight = max(peak_in_flight, in_flight)
            try:
                record = await run_call(
                    call_id=spec.call_id, scenario=spec.scenario, persona=spec.persona,
                    agent_llm=agent_llm_factory(), caller_llm=caller_llm_factory(), seed=spec.seed,
                    channel=channel,
                )
            finally:
                in_flight -= 1
        async with lock:
            with calls_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
            done += 1
            if on_done:
                on_done(record, done, len(specs))

    await asyncio.gather(*(one(s) for s in specs))
    wall = time.perf_counter() - started
    manifest["wall_time_s"] = round(wall, 2)
    manifest["peak_in_flight"] = peak_in_flight
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return out_dir


def load_calls(run_dir: Path) -> list[dict[str, Any]]:
    path = run_dir / "calls.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
