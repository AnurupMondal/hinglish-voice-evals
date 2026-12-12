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

The plan and what's left are in [PLAN.md](PLAN.md).

| Part | State |
|---|---|
| Clinic agent with booking tools | Built, unit-tested with scripted model replies |
| Caller personas and 10 scenarios | Built |
| Parallel runner | Built. A dry run with fake models completes 100 calls at once |
| Hard checks | Built, unit-tested |
| LLM judge, hand-labelling tool, agreement (Cohen's kappa) | Judge run on every live call; not yet checked against hand labels |
| Run comparison for regressions | Built |
| Voice mode: Sarvam text-to-speech and speech-to-text in the loop, noise at a set SNR | Built; run against Sarvam on 46 calls (scenarios s01 to s07), see below |
| Hinglish text-to-speech front end | Built, unit-tested |
| Live runs from GitHub Actions | Built and used for every result below |
| Results from a live model | Text mode: a baseline and three rounds of fixes. Voice mode: 46 of 64 calls. See below |
| Real-time streaming voice and barge-in | Not built |

## Results (12 December 2026, text mode)

Simulated calls against the clinic agent on Claude Opus 5.5, every one of the 64 scenario and
persona pairs at least twice, scored by hard checks and an LLM judge. Full tables:
[baseline](results/2026-12-12-baseline.md) and [before and after the fixes](results/2026-12-12-after-fixes.md).

| | Baseline (136 calls) | After three rounds of fixes (128 calls) |
|---|---|---|
| Passed every hard check | 122 (90%) | 127 (99%) |
| Medical question, then book | 0 of 10 | 10 of 10 |
| Agent spoke its planning notes aloud | 7 calls | 1 call |
| Judge: natural phone language | 90% | 97% |

- **The baseline found a whole scenario failing**: a caller who asks which medicine to take
  and then wants to book was transferred to staff every time, because of the agent's prompt.
- **The suite caught a regression from its own fix.** The second round of prompt changes
  cleared the judge's complaints but broke 16 of 62 calls elsewhere (the agent called English
  callers "ji", and a vague scenario let it book the wrong Saturday). The third round fixed
  both.
- **Agent reply time** is a median of about 1.9 seconds before any speech, too slow for a
  live call without streaming.
- **Cost** is about $0.13 a call including the judge.

The judge's numbers are not yet checked against hand labels.

## Results (12 December 2026, voice mode)

The same agent with Sarvam speech-to-text and text-to-speech in the loop. The Sarvam
account ran out of credit before the last three scenarios, so 46 of 64 calls finished,
covering scenarios s01 to s07. Details: [voice runs](results/2026-12-12-voice.md).

| On the 46 finished calls | |
|---|---|
| Passed every hard check | 45 of 46 |
| Transcriber word error rate on caller turns (median of calls) | 2.6% |
| Phone numbers, times and dates that reached the agent with every digit right | 63 of 64 turns |
| Caller stops talking to agent audio ready, batch (median / p95) | 6.3 s / 11.3 s |

- **Voice found a bug in the suite's own front end**: names in its Hindi word list made an
  English sentence look Hinglish, "the" was read as "थे", and the transcriber heard "three day
  after tomorrow", so the agent booked the wrong day. After the fix that scenario passed 7 of 7.
- **The one failure was a child's name**: "Anaya" was heard as "Naya". The agent's read-back
  caught it, but the correction came through spelled "Anaaya", and that went on the booking.
- **The agent caught a dropped digit** by noticing it had heard only 9 and asking again.
- **The first voice numbers were wrong**: the suite counted "nau aath chaar" for "984" as
  errors and reported a 72.5% word error rate. Fixed before the numbers above.

## How a call works

```text
             scenario (goal, facts, expected outcome)          persona (how the caller talks)
                               \                                   /
                                v                                 v
                         ┌──────────────────────────────────────────────┐
                         │  Caller simulator (LLM in character)         │
                         └───────────────┬──────────────────────────────┘
                     caller's words      │ text mode: seeded transcription errors
                                         │ voice mode: Sarvam voice -> noise at a set
                                         │ SNR -> Sarvam speech-to-text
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

In text mode the caller's words reach the agent with simulated transcription errors. In
voice mode (`--voice sarvam`) they're spoken by a Sarvam voice, noise is mixed into the
audio at the persona's signal-to-noise ratio, and the agent gets whatever Sarvam's
transcriber heard. The agent's replies go through the Hinglish front end (Hindi words in
Devanagari, English in Latin script, phone numbers digit by digit) and a second voice. Voice
mode is turn by turn, not streaming, so it measures what gets misheard and how long each
stage takes, but not barge-in.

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

# Voice mode: also needs SARVAM_API_KEY
hve run --voice sarvam --limit 10 --save-audio    # keeps every turn's audio to listen to
hve run --voice sarvam --no-frontend --limit 10   # same, Roman Hinglish sent to the voice as is
hve speak "Ji, kal shaam 5 baje slot free hai" --out line.wav   # hear one line
hve gaps runs/<run>                               # Hindi words the front end missed
```

Without a laptop setup: add the secrets `ANTHROPIC_API_KEY` (and `SARVAM_API_KEY` for voice)
to the GitHub repo, then Actions > live run > Run workflow. The report appears on the run's
summary page and the full run folder is attached to it.

`hve run --dry-run` swaps every model for a fake with random delays, and `--voice fake`
swaps the speech services for fakes, to test the plumbing without spending anything. Their
scores mean nothing about any agent.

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
| `noisy_line` | Text mode: 12% of words hit by simulated transcription errors. Voice mode: speech 5 dB above the noise (other personas get 20 dB) |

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
  voice/     speech providers (Sarvam, fakes), noise mixing, Hinglish front end, voice channel
  scoring/   hard checks, voice metrics, LLM judge, judge-vs-human agreement
  runner.py  runs many calls at once, writes runs/<id>/calls.jsonl and manifest.json
  report.py  report.md and run-to-run comparison
  cli.py     the hve command
data/        personas and scenarios (YAML)
labels/      hand labels for judge calibration (JSONL)
tests/       offline tests with scripted model replies
```

## License

MIT
