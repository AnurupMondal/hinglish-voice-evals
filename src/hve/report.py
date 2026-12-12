"""Turns scores.jsonl into a readable Markdown report, and compares two runs."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from .stats import percentile


def load_scores(run_dir: Path) -> list[dict[str, Any]]:
    path = run_dir / "scores.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _rate(rows: list[dict[str, Any]], pred) -> str:
    if not rows:
        return "-"
    n = sum(1 for r in rows if pred(r))
    return f"{n}/{len(rows)} ({n / len(rows):.0%})"


def build_report(run_dir: Path) -> str:
    scores = load_scores(run_dir)
    manifest = json.loads((run_dir / "manifest.json").read_text())
    check_names = list(scores[0]["checks"]) if scores else []
    judge_names = sorted({c for s in scores for c in (s.get("judge") or {}).get("criteria", {})})

    out = [f"# Run report: {run_dir.name}", ""]
    out.append(f"- Calls: {len(scores)}, at most {manifest.get('concurrency')} at once "
               f"(peak in flight {manifest.get('peak_in_flight')}), wall time {manifest.get('wall_time_s')} s")
    out.append(f"- Agent model: {manifest.get('agent_model')} (effort {manifest.get('agent_effort')}), "
               f"caller model: {manifest.get('caller_model')}, prompt {manifest.get('agent_prompt_sha')}, "
               f"commit {manifest.get('git_commit')}")
    if manifest.get("dry_run"):
        out.append("- **Dry run with scripted fakes: these numbers test the plumbing, not an agent.**")
    out += ["", "## Hard checks", "", "| Check | Passed |", "|---|---|"]
    out.append(f"| **all checks** | {_rate(scores, lambda r: r['passed_all'])} |")
    for c in check_names:
        out.append(f"| {c} | {_rate(scores, lambda r, c=c: r['checks'][c]['passed'])} |")

    if judge_names:
        judged = [s for s in scores if s.get("judge", {}).get("criteria")]
        out += ["", "## LLM judge", "", "| Criterion | Passed |", "|---|---|"]
        for c in judge_names:
            out.append(f"| {c} | {_rate(judged, lambda r, c=c: r['judge']['criteria'].get(c, {}).get('passed'))} |")

    lat = [s["metrics"]["agent_turn_p50_ms"] for s in scores if s["metrics"]["agent_turns"]]
    lat95 = [s["metrics"]["agent_turn_p95_ms"] for s in scores if s["metrics"]["agent_turns"]]
    out += ["", "## Agent reply time (LLM and tools only, no speech)", "",
            f"- Median of per-call medians: {percentile(lat, 0.5):.0f} ms",
            f"- p95 across calls of per-call p95: {percentile(lat95, 0.95):.0f} ms"]

    voiced = [s for s in scores if s["metrics"].get("voice")]
    if voiced:
        v = [s["metrics"]["voice"] for s in voiced]
        dt, dk = sum(x["digit_turns"] for x in v), sum(x["digit_turns_kept"] for x in v)
        out += ["", "## Voice (speech-to-text and text-to-speech in the loop)", "",
                f"- Voice: {manifest.get('voice')}, text-to-speech front end "
                f"{'on' if manifest.get('frontend') else 'off'}",
                f"- Transcriber word error rate on caller turns, median of calls: "
                f"{percentile([x['wer_mean'] for x in v], 0.5):.1%}",
                f"- Caller turns with digits that reached the agent intact: {dk}/{dt}"
                + (f" ({dk / dt:.0%})" if dt else ""),
                f"- Transcripts that came back in Devanagari: {sum(x['devanagari_transcripts'] for x in v)}"
                f"/{sum(x['caller_turns'] for x in v)} caller turns",
                f"- Speech-to-text, median per call: {percentile([x['stt_p50_ms'] for x in v], 0.5):.0f} ms; "
                f"text-to-speech: {percentile([x['tts_p50_ms'] for x in v], 0.5):.0f} ms",
                f"- Caller stops to agent audio ready (transcribe + reply + speak, batch): median "
                f"{percentile([x['turn_p50_ms'] for x in v], 0.5):.0f} ms, p95 "
                f"{percentile([x['turn_p95_ms'] for x in v], 0.95):.0f} ms",
                "", "| Line (SNR) | Calls | All checks | Word error rate | Digits intact |", "|---|---|---|---|---|"]
        by_snr: dict[Any, list] = defaultdict(list)
        for s in voiced:
            by_snr[s["metrics"]["voice"]["snr_db"]].append(s)
        for snr in sorted(by_snr, key=lambda x: (x is None, x if x is not None else 0)):
            rows = by_snr[snr]
            vv = [r["metrics"]["voice"] for r in rows]
            d_t, d_k = sum(x["digit_turns"] for x in vv), sum(x["digit_turns_kept"] for x in vv)
            label = "clean" if snr is None else f"{snr:g} dB"
            out.append(f"| {label} | {len(rows)} | {_rate(rows, lambda r: r['passed_all'])} | "
                       f"{percentile([x['wer_mean'] for x in vv], 0.5):.1%} | {d_k}/{d_t} |")

    for key, title in (("persona_id", "By persona"), ("scenario_id", "By scenario")):
        groups: dict[str, list] = defaultdict(list)
        for s in scores:
            groups[s[key]].append(s)
        out += ["", f"## {title}", "", "| | All checks | Outcome |", "|---|---|---|"]
        for g in sorted(groups):
            rows = groups[g]
            out.append(f"| {g} | {_rate(rows, lambda r: r['passed_all'])} | "
                       f"{_rate(rows, lambda r: r['checks']['outcome']['passed'])} |")

    failures = [s for s in scores if not s["passed_all"]]
    if failures:
        out += ["", "## Failed calls", ""]
        for s in failures[:40]:
            why = "; ".join(f"{c}: {v['detail']}" for c, v in s["checks"].items() if not v["passed"])
            out.append(f"- `{s['call_id']}`: {why}")
        if len(failures) > 40:
            out.append(f"- ...and {len(failures) - 40} more")
    return "\n".join(out) + "\n"


def compare_runs(base_dir: Path, new_dir: Path, threshold: float = 0.34) -> tuple[str, int]:
    """Flag scenario-persona pairs whose all-checks pass rate fell by at least `threshold`."""
    def by_group(scores):
        g: dict[tuple[str, str], list[bool]] = defaultdict(list)
        for s in scores:
            g[(s["scenario_id"], s["persona_id"])].append(s["passed_all"])
        return g

    base, new = by_group(load_scores(base_dir)), by_group(load_scores(new_dir))
    lines = [f"# {base_dir.name} -> {new_dir.name}", "",
             "| Scenario | Persona | Before | After | Change |", "|---|---|---|---|---|"]
    regressions = 0
    for key in sorted(set(base) | set(new)):
        b, n = base.get(key), new.get(key)
        if not b or not n:
            lines.append(f"| {key[0]} | {key[1]} | {'-' if not b else f'{sum(b)}/{len(b)}'} | "
                         f"{'-' if not n else f'{sum(n)}/{len(n)}'} | only in one run |")
            continue
        rb, rn = sum(b) / len(b), sum(n) / len(n)
        flag = ""
        if rb - rn >= threshold:
            regressions += 1
            flag = "**worse**"
        elif rn - rb >= threshold:
            flag = "better"
        lines.append(f"| {key[0]} | {key[1]} | {sum(b)}/{len(b)} | {sum(n)}/{len(n)} | {flag} |")
    all_b = [x for v in base.values() for x in v]
    all_n = [x for v in new.values() for x in v]
    lines += ["", f"Overall: {sum(all_b)}/{len(all_b)} -> {sum(all_n)}/{len(all_n)}. "
              f"Pairs that got worse: {regressions}."]
    return "\n".join(lines) + "\n", regressions
