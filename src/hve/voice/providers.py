"""Speech-to-text and text-to-speech providers.

Sarvam AI is the real provider (REST API, `api-subscription-key` header): Bulbul for
text-to-speech, Saaras for speech-to-text. The fake providers let the whole voice path run in
tests and CI with no account: the fake voice carries its text along with the audio, and the
fake transcriber reads it back with errors that grow as the line gets noisier."""

from __future__ import annotations

import asyncio
import base64
import os
import random
import time
from array import array
from dataclasses import dataclass
from typing import Protocol

import httpx

from ..sim.noise import add_line_noise
from .audio import RATE, Audio, from_wav, to_wav

SARVAM_URL = "https://api.sarvam.ai"


class TTS(Protocol):
    async def synthesize(self, text: str, language: str) -> tuple[Audio, float]: ...


class STT(Protocol):
    async def transcribe(self, audio: Audio) -> tuple[str, float]: ...


@dataclass(frozen=True)
class SarvamConfig:
    api_key: str
    tts_model: str = "bulbul:v3"
    agent_voice: str = "ishita"
    caller_voice: str = "shubh"
    stt_model: str = "saaras:v4"
    stt_mode: str = "translit"        # Roman-script transcripts, like the agent writes
    stt_language: str = "unknown"     # auto-detect, as a real line would have to
    pace: float = 1.0

    @classmethod
    def from_env(cls) -> "SarvamConfig":
        key = os.getenv("SARVAM_API_KEY", "")
        if not key:
            raise RuntimeError("Voice runs need SARVAM_API_KEY (see .env.example).")
        return cls(
            api_key=key,
            tts_model=os.getenv("HVE_TTS_MODEL", cls.tts_model),
            agent_voice=os.getenv("HVE_AGENT_VOICE", cls.agent_voice),
            caller_voice=os.getenv("HVE_CALLER_VOICE", cls.caller_voice),
            stt_model=os.getenv("HVE_STT_MODEL", cls.stt_model),
            stt_mode=os.getenv("HVE_STT_MODE", cls.stt_mode),
            stt_language=os.getenv("HVE_STT_LANGUAGE", cls.stt_language),
        )


async def _post(client: httpx.AsyncClient, path: str, **kwargs) -> dict:
    """POST with a few retries on rate limits and server errors."""
    for attempt in range(4):
        resp = await client.post(f"{SARVAM_URL}{path}", **kwargs)
        if resp.status_code not in (429, 500, 502, 503, 504) or attempt == 3:
            resp.raise_for_status()
            return resp.json()
        await asyncio.sleep(float(resp.headers.get("retry-after", 2 ** attempt)))
    raise AssertionError("unreachable")


class SarvamTTS:
    def __init__(self, cfg: SarvamConfig, voice: str, client: httpx.AsyncClient | None = None):
        self.cfg, self.voice = cfg, voice
        self.client = client or httpx.AsyncClient(timeout=60, headers={"api-subscription-key": cfg.api_key})

    async def synthesize(self, text: str, language: str) -> tuple[Audio, float]:
        t0 = time.perf_counter()
        body = {
            "text": text[:2500],
            "language_code": language,
            "speaker": self.voice,
            "model": self.cfg.tts_model,
            "pace": self.cfg.pace,
            "speech_sample_rate": RATE,
            "output_audio_codec": "wav",
            "enable_preprocessing": True,  # lets the voice say digits and times naturally
        }
        data = await _post(self.client, "/text-to-speech", json=body)
        audio = from_wav(base64.b64decode(data["audios"][0]))
        return audio, (time.perf_counter() - t0) * 1000


class SarvamSTT:
    def __init__(self, cfg: SarvamConfig, client: httpx.AsyncClient | None = None):
        self.cfg = cfg
        self.client = client or httpx.AsyncClient(timeout=60, headers={"api-subscription-key": cfg.api_key})

    async def transcribe(self, audio: Audio) -> tuple[str, float]:
        t0 = time.perf_counter()
        data = await _post(
            self.client, "/speech-to-text",
            files={"file": ("turn.wav", to_wav(audio), "audio/wav")},
            data={"model": self.cfg.stt_model, "mode": self.cfg.stt_mode, "language_code": self.cfg.stt_language},
        )
        return data.get("transcript", ""), (time.perf_counter() - t0) * 1000


class FakeTTS:
    """Short silent audio that carries its text in `meta`. No network, no account."""

    def __init__(self, seconds_per_word: float = 0.02):
        self.seconds_per_word = seconds_per_word

    async def synthesize(self, text: str, language: str) -> tuple[Audio, float]:
        n = max(1, int(len(text.split()) * self.seconds_per_word * RATE))
        return Audio(array("h", bytes(2 * n)), RATE, {"text": text, "language": language}), 0.0


class FakeSTT:
    """Reads the fake voice's text back, with more errors on a noisier line.

    It returns the caller's original Roman-script words, as a transcriber in Roman-script
    (translit) mode is meant to."""

    def __init__(self, seed: int | str = 0):
        self.seed = seed

    @staticmethod
    def error_rate(snr_db: float | None) -> float:
        return 0.0 if snr_db is None else max(0.0, min(0.5, (25 - snr_db) / 50))

    async def transcribe(self, audio: Audio) -> tuple[str, float]:
        text, snr = audio.meta.get("source_text", audio.meta.get("text", "")), audio.meta.get("snr_db")
        rng = random.Random(f"{self.seed}:{snr}:{text}")  # same audio, same mistakes, in any order
        return add_line_noise(text, self.error_rate(snr), rng), 0.0
