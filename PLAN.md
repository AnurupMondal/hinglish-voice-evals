# Build plan

Twelve evenings, about two hours each. Each day ends with something that runs and a commit.
"Learn" is the skill the day is really about, so you can talk about it in an interview from
having done it, not from reading about it.

The goal is a public repo you can link in a Cekura application: an open Hinglish test suite
for voice agents, with measured results and a short write-up of where the agent breaks.

## What you need to set up yourself

| What | When | Notes |
|---|---|---|
| Claude API credentials | Day 2 | `ant auth login`, or an `ANTHROPIC_API_KEY`. Runs cost money: start with 10 calls. |
| Speech-to-text account (Sarvam AI or Google Cloud Speech-to-Text) | Day 5 | Pick after comparing both on Hinglish numbers. Sarvam is built for Indian code-mixed speech. |
| Google Cloud Text-to-Speech | Day 5 | Already set up for the TTS bot (Chirp 3 HD, `hi-IN`). |
| GitHub Actions secret `ANTHROPIC_API_KEY` | Day 4 | Only if you want regression runs in CI. |

## Week 1: text mode, end to end

### Day 1: foundations (done, 12 Dec 2026)
- Clinic database with doctors, weekly hours and 30-minute slots, one in-memory copy per call.
- Receptionist agent: Hinglish system prompt, six tools, a manual tool-use loop.
- Seven personas, ten scenarios with expected end states, seeded line noise.
- Parallel runner, hard checks, LLM judge, labelling tool, Cohen's kappa, report, run comparison.
- 19 offline tests with scripted model replies; a 100-call dry run with fake models.
- Learn: why the agent is tested through its database, not its words.

### Day 2: first live run
- `hve run --limit 10`, then read all ten transcripts with `hve show`. Fix caller-prompt
  problems first (a simulator that breaks character makes every score meaningless).
- Then the full matrix: `hve run --repeats 2` (128 calls). Note pass rates per check.
- Sort failures into a short list of kinds (wrong date maths, booked without confirming,
  misheard number accepted, etc.). This list becomes the write-up's skeleton.
- Learn: reading transcripts is most of evaluation work; a failure taxonomy.

### Day 3: calibrate the judge
- `hve label <run> --n 30`: hand-score 30 calls on the five judge criteria.
- `hve score <run> --judge`, then `hve agreement <run>`. Kappa below about 0.6 on a
  criterion means its definition is vague: rewrite it, re-judge, measure again.
- Learn: LLM-as-judge, why raw agreement misleads when most calls pass, Cohen's kappa.

### Day 4: regressions
- Make a deliberately worse prompt (drop "check availability before you offer a time"),
  run, and check that `hve compare` flags the scenarios it should.
- Add a GitHub Action that runs a 20-call subset when the prompt or tools change, and fails
  on a regression. Keep the subset fixed so runs are comparable.
- Learn: evals as CI, noise between runs, why repeats matter.

## Week 2: voice

### Day 5: the agent speaks
- Put the same agent behind a Pipecat pipeline: transport, voice activity detection,
  speech-to-text, Claude with the same tools, Google Chirp 3 HD `hi-IN`.
- Talk to it from your browser with Pipecat's WebRTC client. Try your own Hinglish.
- Learn: a voice pipeline's parts, turn-taking, where latency comes from.

### Day 6: Hinglish text-to-speech front end
- The agent writes Roman-script Hinglish. A Hindi voice reads that badly; your TTS bot's
  pipeline (`processMessage` in AnurupMondal/tts) turns it into Devanagari Hindi with English
  words kept in Latin. Expose it as a small HTTP endpoint and put it in front of TTS for both
  the agent and the callers.
- Measure: with and without it, on the same 20 agent lines (listen, then a speech-to-text
  round trip as a rough automatic check).
- Learn: reuse across services and languages (Node and Python), text normalisation for TTS.

### Day 7: the caller calls
- A second Pipecat bot plays the persona: caller LLM, TTS, then audio into the agent over a
  WebSocket. Mix in recorded noise (traffic, fan, crowd) at set signal-to-noise ratios.
- Interrupter persona barges in: starts speaking while the agent is still talking.
- Learn: audio frames and sample rates, SNR, simulating a real phone line.

### Day 8: voice metrics and 100 calls at once
- Measure per turn: caller stops speaking to agent's first audio (p50, p95); barge-in to
  agent going quiet; numbers misheard by speech-to-text.
- Run 100 voice calls in parallel. Your proxy load-testing work applies: watch rate limits,
  connection limits and where latency grows with load.
- Learn: latency budgets in voice, load testing a real-time system.

### Day 9: one comparison that teaches something
- Pick one: speech-to-text provider A vs B on Hinglish numbers, or agent effort low vs
  medium (quality against reply time). Same scenarios, `hve compare`, a short note.
- Learn: running a fair experiment, separating noise from a real difference.

### Day 10: package the benchmark
- Version the scenarios and personas as a dataset with a data card (what's in it, how it
  was made, its limits). Add an adapter so anyone can test their own agent: any object with
  `respond(text)`, or a WebSocket voice endpoint.
- Learn: benchmark design, leakage, why fixed "today" dates and seeds matter.

### Day 11: the write-up
- "Where a Hinglish voice agent breaks": the failure kinds from Day 2 with real counts,
  short transcript excerpts, latency numbers, judge agreement. Only measured numbers.

### Day 12: publish
- Final README with results, a two-minute demo video, make the repo public (your call),
  and link it in the Cekura application.
