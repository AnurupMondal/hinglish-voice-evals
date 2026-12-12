# Plan: fastest path to an application-ready version

The goal is a repo you can link in a Cekura application: an open Hinglish test suite for
voice agents, with measured results and a short write-up of where the agent breaks. Nothing
goes into the README that hasn't been run and measured.

## Built (12 Dec 2026)

- Clinic receptionist agent with a real booking database and six tools.
- Seven caller personas, ten scenarios, simulated callers, many calls at once.
- Hard checks against the database, an LLM judge, hand-labelling and Cohen's kappa for the
  judge, reports, and a run-to-run comparison that flags regressions.
- Voice mode: Sarvam text-to-speech and speech-to-text in the loop, noise mixed into the
  audio at a set signal-to-noise ratio, and voice metrics (transcriber word error rate,
  phone numbers that reach the agent intact, turn latency).
- A Hinglish text-to-speech front end: Hindi words in Devanagari, English kept in Latin
  script, phone numbers read digit by digit.
- A one-click "live run" in GitHub Actions, so runs happen without keys on any laptop.
- 29 offline tests, plus text and voice dry runs on every push.

## What's left, in order

| Step | Needs from you | Time |
|---|---|---|
| 1. Smoke run: 10 calls, read every transcript, fix the caller prompt if it breaks character | done 12 Dec: 9/10 passed; the one failure was the simulated caller hanging up before the booking, now fixed | done |
| 2. Full text run: 64 pairs x 2 repeats = 128 calls, with the judge | done 12 Dec: 136 calls in two runs, 122 passed every hard check; see results/2026-12-12-baseline.md | done |
| 3. Hand-label 30 calls (`hve label`), measure judge agreement (`hve agreement`) | about an hour of your time | 1 hour |
| 4. Voice run: 64 calls through Sarvam, then the same with the front end off | partly done 12 Dec: 29 of 64 calls finished before the Sarvam account ran out of credit, 28 passed; see results/2026-12-12-voice.md. The rest and the front-end-off run need Sarvam credit | about 15 minutes once there is credit |
| 5. Write-up: failure kinds with counts, transcript excerpts, voice numbers, judge agreement; results into the README | nothing; the text-mode part is in results/ and the README | a few hours |
| 5a. Rerun after the agent fixes and compare, to show the suite catching and confirming a fix | done 12 Dec: three rounds, 127 of 128 in the final run; see results/2026-12-12-after-fixes.md | done |
| 6. Make the repo public and link it in the application | your call | minutes |

Step 3 makes the text-mode result trustworthy; step 4 adds the voice result. If time is
tight, steps 1, 2 and 5 alone are enough for a first link, with voice added after.

Measured cost (smoke run, 12 Dec): 10 calls on Opus 5.5 used 225,766 input and 7,897 output
tokens in total, about $1.06, or about $0.11 a call. Step 2 is then about $14 for the calls;
the judge runs at high effort and hasn't been measured yet, so the step's total is a guess
of $20 to $25. Sonnet 5.5 or Haiku 5.5 would cost a fraction of that; the live-run workflow
lets you pick the model each time.

## Keys to set up

| Key | Where | Used for |
|---|---|---|
| `ANTHROPIC_API_KEY` | GitHub repo > Settings > Secrets and variables > Actions | every live run |
| `SARVAM_API_KEY` | same place; the key comes from the Sarvam AI dashboard | voice runs only |

On your own machine, `ant auth login` works instead of the Claude key, and the Sarvam key
goes in your environment (see `.env.example`).

## Not built yet (after the application, if useful)

- Real-time streaming voice (Pipecat): today's voice mode is turn by turn, so it measures
  what the transcriber hears and how long each stage takes, but not barge-in or the delay
  before the first word of a streamed reply.
- Recorded background noise (traffic, crowd); today's noise is white noise unless you pass
  a WAV with `--noise`.
- A regression check in CI on every prompt change (the `hve compare` command exists; it
  needs a stored baseline run first).

## What you can talk about in an interview

- Why the agent is scored through its database, not its words, and where an LLM judge is
  still needed.
- Why raw agreement with a judge misleads when most calls pass, and what kappa fixes.
- What a transcriber does to numbers on a noisy line, measured, and why Hinglish text needs
  a front end before a Hindi voice reads it.
- Running 100 calls at once: rate limits, retries, and why every call gets its own database.
