"""Command line: hve run | score | report | compare | label | agreement | show"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path

from .config import Settings
from .llm import ClaudeLLM, DryRunLLM
from .runner import load_calls, plan_calls, run_suite
from .sim.scenario import load_personas, load_scenarios


def _progress(record, done, total):
    status = record["end_reason"]
    print(f"[{done:>3}/{total}] {record['call_id']:<48} {status}", flush=True)


def _make_channel(args, out: Path):
    """None for text mode; otherwise a VoiceChannel with fake or Sarvam speech."""
    if not args.voice:
        return None
    from .voice.audio import load_noise
    from .voice.channel import VoiceChannel
    from .voice.providers import FakeSTT, FakeTTS, SarvamConfig, SarvamSTT, SarvamTTS

    if args.voice == "fake":
        stt, agent_tts, caller_tts = FakeSTT(), FakeTTS(), FakeTTS()
    else:
        cfg = SarvamConfig.from_env()
        stt, agent_tts, caller_tts = SarvamSTT(cfg), SarvamTTS(cfg, cfg.agent_voice), SarvamTTS(cfg, cfg.caller_voice)
    return VoiceChannel(
        stt=stt, agent_tts=agent_tts, caller_tts=caller_tts, frontend=not args.no_frontend,
        noise=load_noise(Path(args.noise)) if args.noise else None,
        audio_dir=out / "audio" if args.save_audio else None,
        default_snr_db=args.snr_db,
    )


def cmd_speak(args) -> int:
    """Show what the text-to-speech front end does to a line, and optionally say it."""
    from .voice.frontend import is_hinglish, to_speakable

    text = to_speakable(args.text) if not args.no_frontend else args.text
    print(text)
    if args.out:
        from .voice.audio import to_wav
        from .voice.providers import SarvamConfig, SarvamTTS

        cfg = SarvamConfig.from_env()

        async def say():
            audio, ms = await SarvamTTS(cfg, args.voice or cfg.agent_voice).synthesize(
                text, "hi-IN" if is_hinglish(args.text) else "en-IN")
            Path(args.out).write_bytes(to_wav(audio))
            print(f"Wrote {args.out} ({audio.seconds:.1f} s of audio, {ms:.0f} ms)")

        asyncio.run(say())
    return 0


def cmd_gaps(args) -> int:
    """Latin-script words the front end left in a run's Hinglish lines, most common first."""
    from .voice.frontend import unmapped_words

    texts = [t["text"] for rec in load_calls(Path(args.run)) for t in rec["turns"] if t.get("text")]
    for word, n in unmapped_words(texts).most_common(args.top):
        print(f"{n:>5}  {word}")
    return 0


def cmd_run(args) -> int:
    personas = load_personas(Path(args.personas))
    scenarios = load_scenarios(Path(args.scenarios))
    if args.only_scenarios:
        scenarios = [s for s in scenarios if s.id in args.only_scenarios]
    specs = plan_calls(scenarios, personas, args.repeats, args.only_personas)
    if args.limit:
        specs = specs[: args.limit]
    settings = Settings.from_env()
    if args.dry_run:
        counter = iter(range(10**9))
        agent_f = lambda: DryRunLLM("agent", seed=next(counter))
        caller_f = lambda: DryRunLLM("caller", seed=next(counter))
    else:
        agent_f = lambda: ClaudeLLM(settings.agent, refusal_fallback=settings.refusal_fallback)
        caller_f = lambda: ClaudeLLM(settings.caller, refusal_fallback=settings.refusal_fallback)
    name = datetime.now().strftime("%Y%m%d-%H%M%S") + (f"-{args.label}" if args.label else "")
    out = Path(args.out) / name
    channel = _make_channel(args, out)
    meta = {
        "dry_run": args.dry_run,
        "agent_model": "dry-run" if args.dry_run else settings.agent.model,
        "agent_effort": settings.agent.effort,
        "caller_model": "dry-run" if args.dry_run else settings.caller.model,
        "scenarios_path": str(Path(args.scenarios).resolve()),
        "personas_path": str(Path(args.personas).resolve()),
        "label": args.label,
        "voice": args.voice or "off (text mode)",
        "frontend": bool(args.voice) and not args.no_frontend,
        "default_snr_db": args.snr_db if args.voice else None,
    }
    print(f"Running {len(specs)} calls, {args.concurrency} at a time -> {out}")
    asyncio.run(run_suite(specs, agent_llm_factory=agent_f, caller_llm_factory=caller_f, out_dir=out,
                          concurrency=args.concurrency, meta=meta, on_done=_progress,
                          channel=channel))
    print(f"Done. Next: hve score {out}")
    return 0


def cmd_score(args) -> int:
    from .scoring.checks import run_checks
    from .scoring.judge import judge_call

    run_dir = Path(args.run)
    manifest = json.loads((run_dir / "manifest.json").read_text())
    scenarios = {s.id: s for s in load_scenarios(Path(manifest["scenarios_path"]))}
    personas = load_personas(Path(manifest["personas_path"]))
    calls = load_calls(run_dir)
    rows = []
    for rec in calls:
        persona = personas[rec["persona_id"]]
        result = run_checks(rec, scenarios[rec["scenario_id"]], persona.language)
        rows.append({"call_id": rec["call_id"], "scenario_id": rec["scenario_id"],
                     "persona_id": rec["persona_id"], **result})

    if args.judge:
        settings = Settings.from_env()
        sem = asyncio.Semaphore(args.concurrency)

        async def judge_all():
            async def one(row, rec):
                async with sem:
                    llm = ClaudeLLM(settings.judge, refusal_fallback=settings.refusal_fallback)
                    try:
                        row["judge"] = await judge_call(llm, rec, scenarios[rec["scenario_id"]],
                                                        personas[rec["persona_id"]].style)
                    except Exception as e:  # keep the hard-check scores even if one judgement fails
                        row["judge"] = {"error": f"{type(e).__name__}: {e}", "criteria": {}}
            await asyncio.gather(*(one(r, c) for r, c in zip(rows, calls)))

        asyncio.run(judge_all())

    with (run_dir / "scores.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    passed = sum(r["passed_all"] for r in rows)
    print(f"{passed}/{len(rows)} calls passed every hard check. Next: hve report {run_dir}")
    return 0


def cmd_report(args) -> int:
    from .report import build_report

    run_dir = Path(args.run)
    text = build_report(run_dir)
    (run_dir / "report.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


def cmd_compare(args) -> int:
    from .report import compare_runs

    text, regressions = compare_runs(Path(args.base), Path(args.new), args.threshold)
    print(text)
    return 1 if regressions else 0


def cmd_show(args) -> int:
    from .scoring.judge import render_transcript

    for rec in load_calls(Path(args.run)):
        if rec["call_id"] == args.call_id:
            print(render_transcript(rec))
            return 0
    print(f"No call {args.call_id}", file=sys.stderr)
    return 1


def cmd_label(args) -> int:
    """Hand-label calls with the judge's criteria, to measure how far the judge can be trusted."""
    import random

    from .scoring.agreement import load_labels
    from .scoring.judge import CRITERIA, render_transcript

    labels_path = Path(args.labels)
    done = load_labels(labels_path)
    calls = [c for c in load_calls(Path(args.run)) if c["call_id"] not in done]
    random.Random(args.seed).shuffle(calls)
    for rec in calls[: args.n]:
        print("\n" + "=" * 80 + f"\n{rec['call_id']}\n" + "=" * 80)
        print(render_transcript(rec))
        labels = {}
        for name, definition in CRITERIA.items():
            while True:
                ans = input(f"\n{name}: {definition}\n  pass? [y/n/q] ").strip().lower()
                if ans in ("y", "n"):
                    labels[name] = ans == "y"
                    break
                if ans == "q":
                    return 0
        with labels_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"call_id": rec["call_id"], "labels": labels}) + "\n")
    return 0


def cmd_agreement(args) -> int:
    from .report import load_scores
    from .scoring.agreement import agreement, load_labels

    judged = {s["call_id"]: {k: v["passed"] for k, v in s.get("judge", {}).get("criteria", {}).items()}
              for s in load_scores(Path(args.run))}
    result = agreement(judged, load_labels(Path(args.labels)))
    print(json.dumps(result, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="hve", description="Hinglish voice-agent evals")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="run simulated calls")
    r.add_argument("--scenarios", default="data/scenarios")
    r.add_argument("--personas", default="data/personas")
    r.add_argument("--repeats", type=int, default=1)
    r.add_argument("--concurrency", type=int, default=20)
    r.add_argument("--only-scenarios", nargs="*")
    r.add_argument("--only-personas", nargs="*")
    r.add_argument("--limit", type=int, help="run only the first N planned calls")
    r.add_argument("--label", default="")
    r.add_argument("--out", default="runs")
    r.add_argument("--dry-run", action="store_true", help="scripted fakes, no API calls")
    r.add_argument("--voice", choices=["fake", "sarvam"],
                   help="put speech in the loop: 'sarvam' for real text-to-speech and speech-to-text, "
                        "'fake' to test the voice path offline")
    r.add_argument("--no-frontend", action="store_true", help="send Roman Hinglish to the voice as is")
    r.add_argument("--snr-db", type=float, default=20.0,
                   help="line quality for personas that don't set their own (default 20 dB)")
    r.add_argument("--noise", help="WAV of background noise to mix in (default: white noise)")
    r.add_argument("--save-audio", action="store_true", help="keep every turn's audio in the run folder")
    r.set_defaults(func=cmd_run)

    sp = sub.add_parser("speak", help="show the text-to-speech front end's output for a line")
    sp.add_argument("text")
    sp.add_argument("--out", help="also say it with Sarvam and write this WAV file")
    sp.add_argument("--voice", help="Sarvam speaker id (default: the agent's voice)")
    sp.add_argument("--no-frontend", action="store_true")
    sp.set_defaults(func=cmd_speak)

    g = sub.add_parser("gaps", help="words the front end left in Latin script in a run's Hinglish")
    g.add_argument("run")
    g.add_argument("--top", type=int, default=40)
    g.set_defaults(func=cmd_gaps)

    s = sub.add_parser("score", help="run hard checks (and the LLM judge with --judge)")
    s.add_argument("run")
    s.add_argument("--judge", action="store_true")
    s.add_argument("--concurrency", type=int, default=10)
    s.set_defaults(func=cmd_score)

    rep = sub.add_parser("report", help="write report.md for a scored run")
    rep.add_argument("run")
    rep.set_defaults(func=cmd_report)

    c = sub.add_parser("compare", help="flag what got worse between two scored runs")
    c.add_argument("base")
    c.add_argument("new")
    c.add_argument("--threshold", type=float, default=0.34)
    c.set_defaults(func=cmd_compare)

    sh = sub.add_parser("show", help="print one call's transcript")
    sh.add_argument("run")
    sh.add_argument("call_id")
    sh.set_defaults(func=cmd_show)

    lb = sub.add_parser("label", help="hand-label calls for judge calibration")
    lb.add_argument("run")
    lb.add_argument("--labels", default="labels/human.jsonl")
    lb.add_argument("--n", type=int, default=30)
    lb.add_argument("--seed", type=int, default=0)
    lb.set_defaults(func=cmd_label)

    ag = sub.add_parser("agreement", help="judge vs hand labels: agreement and Cohen's kappa")
    ag.add_argument("run")
    ag.add_argument("--labels", default="labels/human.jsonl")
    ag.set_defaults(func=cmd_agreement)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
