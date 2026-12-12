"""Simulated speech-to-text errors for text-mode runs.

A noisy phone line mostly hurts an agent through what the transcriber writes down: dropped
words, a number heard as a different number, Hindi words spelt as English ones. This module
applies those errors to the caller's words, with a seeded RNG so a run can be repeated exactly.
Audio-mode runs replace this with real noise mixed into real audio."""

from __future__ import annotations

import random
import re

# Confusions a Hindi/English transcriber plausibly makes on a phone line.
CONFUSIONS: dict[str, list[str]] = {
    "kal": ["call", "kaal"],
    "parso": ["parson", "per so"],
    "paanch": ["panch", "punch"],
    "saade": ["sade", "sare"],
    "baje": ["bajay", "badge"],
    "nahi": ["nai", "na"],
    "theek": ["thik", "tick"],
    "chaar": ["char", "chair"],
    "aath": ["aat", "art"],
    "saat": ["sath", "sat"],
    "nau": ["now", "no"],
    "do": ["to", "two"],
    "teen": ["tin", "ten"],
    "chhe": ["che", "chay"],
    "shaam": ["sham", "shame"],
    "subah": ["suba", "sube"],
    "doctor": ["doctor", "daktar"],
    "five": ["nine", "fine"],
    "fifteen": ["fifty"],
    "sixteen": ["sixty"],
    "thirty": ["thirteen"],
}

DIGIT_CONFUSIONS = {"5": "9", "9": "5", "1": "7", "7": "1", "3": "8", "8": "3", "0": "6", "6": "0"}


def add_line_noise(text: str, rate: float, rng: random.Random) -> str:
    if rate <= 0:
        return text
    words = text.split()
    out: list[str] = []
    for w in words:
        if rng.random() >= rate:
            out.append(w)
            continue
        core = re.sub(r"[^\w]", "", w).lower()
        roll = rng.random()
        if core in CONFUSIONS and roll < 0.6:
            out.append(rng.choice(CONFUSIONS[core]))
        elif any(ch.isdigit() for ch in w) and roll < 0.6:
            i = rng.choice([i for i, ch in enumerate(w) if ch.isdigit()])
            out.append(w[:i] + DIGIT_CONFUSIONS.get(w[i], w[i]) + w[i + 1:])
        elif roll < 0.85:
            continue  # the word was lost
        else:
            out.append(w + "-")  # cut off mid-word
    return " ".join(out) if out else "..."
