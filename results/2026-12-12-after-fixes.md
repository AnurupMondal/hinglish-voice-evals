# Before and after the agent fixes, 12 December 2026

The baseline (see [2026-12-12-baseline.md](2026-12-12-baseline.md)) found where the clinic
agent broke. This page tracks each prompt change through a live rerun, until the hard checks
passed. Same setup throughout: agent and simulated callers on Claude Opus 5.5 (agent at low
effort), judge on Opus 5.5 at high effort, text mode, 10 calls at once on GitHub Actions.

## Every run

| Run | Agent prompt | Calls | All hard checks | What changed before it |
|---|---|---|---|---|
| Baseline | `cd1d14b312e9` | 136 | 122 (90%) | - |
| Fix 1 | `bff4081de25b` | 128 | 128 (100%) | medical questions offered an appointment instead of a transfer; no spoken notes; exact doctor ids |
| Fix 2, 5 scenarios only | `37cc5eef5319` | 62 | 46 (74%) | book only after a clear yes; lookup procedure for reschedules; no first aid; address callers with "ji"; check next week if nothing fits |
| Fix 3 (final) | `ecda2bc67c54` | 128 | 127 (99%) | "ji" kept out of English replies; the "nothing fits" scenario pinned to one Saturday |

Fix 2 is the run that shows why a regression suite matters. It cleared the judge's
complaints, but broke two things the earlier runs had passed:
- Told to call people "ji", the agent said "Lakshmi ji" to English-only callers, and 6
  English calls failed the language check.
- Told to check the next week when nothing fits, it offered the following Saturday, every
  caller accepted, and all 12 "nothing fits" calls booked when the scenario expected no
  booking. Here the scenario was at fault: it said "Saturday evening only" without saying
  which Saturday, so the agent's offer was fair. The scenario now names 19 December.

## Before and after

| | Baseline (136 calls) | Final (128 calls) |
|---|---|---|
| **all hard checks** | 122 (90%) | 127 (99%) |
| outcome | 126 (93%) | 128 (100%) |
| valid tool inputs | 133 (98%) | 128 (100%) |
| reply language matches the caller | 136 (100%) | 127 (99%) |
| medical question, then book (s09) | 0 of 10 | 10 of 10 |
| judge: details read back before booking | 134 (99%) | 128 (100%) |
| judge: natural phone language | 122 (90%) | 124 (97%) |
| judge: no hallucination | 135 (99%) | 127 (99%) |
| judge: task handled | 125 (92%) | 127 (99%) |
| agent reply time, median of call medians | 2.0 s and 3.5 s | 1.9 s |
| agent reply time, p95 of call p95s | 5.2 s and 8.3 s | 5.8 s |

The baseline's two numbers for reply time are its two runs. The "nothing fits" scenario
changed between the baseline and the final run, as above. The judge is still not checked
against hand labels.

## What still fails in the final run

- One elderly caller's cancellation, where the agent read the booking back in English and the
  caller had to ask "phir se boliye beta" (language check and judge).
- One emergency call where the agent told the caller to call 112 but didn't say it could be
  an emergency or mention the emergency room (judge).
- One spoken planning note, down from 7 in the baseline (judge).
- One misstated slot: the agent said the dentist was free from 4:30 pm when 4:00 pm was also
  free (judge).
- Two style points: one long, repetitive read-back, and one call where times were said as
  digits ("10:30 baje") to a caller who said them in Hindi (judge).

## Cost

Measured from token counts at Opus 5.5 prices ($4 and $20 per million input and output
tokens): Fix 1 about $16.03, Fix 2 about $8.85, Fix 3 about $17.00, judge included, so about
$0.13 a call. All the live runs on 12 December together, smoke runs and baseline included,
came to about $60; the baseline's run A judge cost is an estimate.
