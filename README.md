# hinglish-voice-evals

A test suite for voice AI agents that talk to Indian callers in Hinglish.

It runs simulated phone calls against an agent, with callers who interrupt, rush, say
numbers in Hindi, switch languages or sit on a bad line. Each call is then scored twice:
first by hard checks that code can decide (was the right slot booked?), then by an LLM judge
for what code can't decide (did the agent read the details back? did it sound natural?). The
judge is only trusted as far as it agrees with hand-scored calls.

The agent under test is a Hinglish receptionist for a small clinic that books, finds and
cancels appointments through real tools, so success can be checked in its database.

## Status

This is being built in the open, one step at a time. The plan is in [PLAN.md](PLAN.md).

| Part | State |
|---|---|
| Clinic agent with booking tools (text mode) | Built, unit-tested with scripted model replies |
| Caller personas and 10 scenarios | Built |
| Simulated line noise (speech-to-text errors, text mode) | Built |
| Parallel runner | Built. A dry run with fake models completes 100 calls at once |
| Hard checks | Built, unit-tested |
| LLM judge, hand-labelling tool, agreement (Cohen's kappa) | Built, not yet run on live calls |
| Run comparison for regressions | Built |
| First run against a live model | Not yet |
| Voice mode (Pipecat, speech-to-text, Hinglish text-to-speech) | Planned |

No result in this README comes from a live model yet. Numbers will be added as they are measured.

## How a call works

```text
             scenario (goal, facts, expected outcome)          persona (how the caller talks)
                               \                                   /
                                v                                 v
                         ┌──────────────────────────────────────────────┐
                         │  Caller simulator (LLM in character)         │
                         └───────────────┬──────────────────────────────┘
                     caller's words      │ line noise: dropped words,
                                         │ misheard numbers (seeded)
                                         v
                         ┌──────────────────────────────────────────────┐
                         │  Agent under test: clinic receptionist       │
                         │  LLM + tools: check_availability,            │
                         │  book_appointment, find/cancel, transfer     │
                         └───────────────┬──────────────────────────────┘
                                         │ every tool call hits a per-call
                                         v in-memory clinic database
                         call record: turns, tool calls, latencies, final DB state
                                         │
                    ┌────────────────────┴─────────────────────┐
                    v                                          v
            hard checks (code)                       LLM judge (rubric, pass/fail)
            - right booking in the DB                - details read back
            - no "booked!" without a booking         - no invented slots or advice
            - valid tool inputs                      - natural Hinglish for a phone
            - call ended properly                    - coped with this caller
            - language matches the caller                    │
                    │                                        v
                    │                          agreement with hand labels (kappa)
                    v
            report.md, and a comparison against an earlier run
```

Everything runs in text mode today. Voice mode will put the same agent behind a Pipecat
pipeline (speech-to-text, Claude, then Hindi text-to-speech behind a small Roman-to-Devanagari
front end built in this repo), and replace the simulated line noise with real noise mixed
into audio. The voice part needs its own speech-to-text and text-to-speech accounts; see
[PLAN.md](PLAN.md).

## Quick start

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
pytest                                   # offline tests, no API calls

# Credentials for Claude: `ant auth login`, or export ANTHROPIC_API_KEY
hve run --repeats 1 --limit 10 --label smoke      # 10 calls
hve score runs/<run> --judge                      # hard checks, then the judge
hve report runs/<run>                             # writes runs/<run>/report.md
hve show runs/<run> s02_slot_taken__impatient__r0 # read one transcript

hve run --repeats 2 --concurrency 50              # all 64 scenario-persona pairs, twice
hve compare runs/<before> runs/<after>            # exits 1 if a pair got worse
```

`hve run --dry-run` swaps every model for a fake with random delays, to test the runner
without spending anything. Its scores mean nothing about any agent.

Settings live in environment variables (see [.env.example](.env.example)). Each role (agent,
caller, judge) has its own model and effort. The agent and caller default to low effort,
because on a phone call a slow reply is a failure; the judge defaults to high. Requests use
the API's server-side refusal fallback; set `HVE_REFUSAL_FALLBACK=0` to turn it off.

## Personas

| Persona | What it tests |
|---|---|
| `polite_hinglish` | Baseline: clear, cooperative Hinglish |
| `impatient` | One-word answers, pushes to finish |
| `interrupter` | Corrects themselves mid-sentence, gives details out of order |
| `hindi_numbers` | Phone numbers, times and dates in Hindi words ("saade paanch", "unnees tarikh") |
| `english_only` | Agent should switch to English |
| `elderly_unsure` | Asks for repeats, mixes up days |
| `noisy_line` | 12% of words hit by simulated speech-to-text errors |

## Scenarios

Ten scenarios in [data/scenarios/scenarios.yaml](data/scenarios/scenarios.yaml), each in a
fixed "today" so that "kal" and "parso" have one right answer: a simple booking, a taken
slot, a doctor who doesn't work that day, a cancellation, a reschedule, an emergency that
must be handed to staff, a request nothing can satisfy, a date given as "19 tarikh", a
request for medical advice, and a Sunday when the clinic is closed. Each scenario lists the
personas it runs with (64 pairs in all) and the database state expected at the end.
A test checks that every expected booking is actually possible in the clinic's schedule.

## Layout

```text
src/hve/
  clinic/    agent under test: clinic DB, tools, receptionist prompt and tool loop
  sim/       personas and scenarios, caller simulator, line noise, the call loop
  scoring/   hard checks, LLM judge, judge-vs-human agreement
  runner.py  runs many calls at once, writes runs/<id>/calls.jsonl and manifest.json
  report.py  report.md and run-to-run comparison
  cli.py     the hve command
data/        personas and scenarios (YAML)
labels/      hand labels for judge calibration (JSONL)
tests/       offline tests with scripted model replies
```

## License

MIT
