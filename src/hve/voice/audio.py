"""Mono 16-bit audio, WAV in and out, and noise mixed in at a chosen signal-to-noise ratio.

Standard library only, so voice runs need no audio packages. Speech-to-text works best at 16 kHz, so that's the rate everything uses."""

from __future__ import annotations

import io
import math
import random
import wave
from array import array
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

RATE = 16_000


@dataclass
class Audio:
    samples: array            # signed 16-bit mono samples ('h')
    rate: int = RATE
    meta: dict[str, Any] = field(default_factory=dict)  # used by the fake providers in tests

    @property
    def seconds(self) -> float:
        return len(self.samples) / self.rate if self.rate else 0.0


def from_wav(data: bytes) -> Audio:
    with wave.open(io.BytesIO(data)) as w:
        if w.getsampwidth() != 2:
            raise ValueError(f"expected 16-bit audio, got {8 * w.getsampwidth()}-bit")
        frames = w.readframes(w.getnframes())
        channels, rate = w.getnchannels(), w.getframerate()
    pcm = array("h")
    pcm.frombytes(frames)
    if channels > 1:  # average to mono
        pcm = array("h", (int(sum(pcm[i:i + channels]) / channels) for i in range(0, len(pcm), channels)))
    return Audio(pcm, rate)


def to_wav(audio: Audio) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(audio.rate)
        w.writeframes(audio.samples.tobytes())
    return buf.getvalue()


def rms(samples: array) -> float:
    return math.sqrt(sum(s * s for s in samples) / len(samples)) if samples else 0.0


def load_noise(path: Path) -> Audio:
    return from_wav(path.read_bytes())


def mix_noise(speech: Audio, snr_db: float | None, rng: random.Random, noise: Audio | None = None) -> Audio:
    """Add noise so that speech power / noise power = snr_db. None means a clean line.

    With no noise recording, the noise is white (a hiss); with one, a random stretch of it
    is looped under the speech (traffic, a fan, a crowd)."""
    if snr_db is None or not speech.samples:
        return Audio(array("h", speech.samples), speech.rate, dict(speech.meta))
    n = len(speech.samples)
    if noise is not None and noise.samples:
        start = rng.randrange(len(noise.samples))
        raw = [noise.samples[(start + i) % len(noise.samples)] for i in range(n)]
    else:
        raw = [rng.gauss(0.0, 1.0) for _ in range(n)]
    s_rms = rms(speech.samples) or 1.0
    n_rms = math.sqrt(sum(x * x for x in raw) / n) or 1.0
    gain = s_rms / (n_rms * 10 ** (snr_db / 20))
    mixed = array("h", (max(-32768, min(32767, int(s + gain * x))) for s, x in zip(speech.samples, raw)))
    return Audio(mixed, speech.rate, {**speech.meta, "snr_db": snr_db})
