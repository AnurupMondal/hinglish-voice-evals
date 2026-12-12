"""What carries words between the caller and the agent.

TextChannel is the text-mode line: the caller's words reach the agent with simulated
transcription errors. VoiceChannel is the real thing: the caller's words are spoken by a
voice, noise is mixed into the audio, and the agent gets whatever the transcriber heard. The
agent's replies are spoken too (for timing and for listening), but the simulated caller reads
the agent's text directly, so a transcription error on the way back is never blamed on the
agent."""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any, Protocol

from ..sim.noise import add_line_noise
from ..sim.scenario import Persona
from .audio import Audio, mix_noise, to_wav
from .frontend import is_hinglish, to_speakable
from .providers import STT, TTS


class Channel(Protocol):
    async def caller_to_agent(self, text: str, persona: Persona, rng: random.Random, tag: str) -> tuple[str, dict[str, Any]]: ...
    async def agent_out(self, text: str, tag: str) -> dict[str, Any]: ...


class TextChannel:
    async def caller_to_agent(self, text, persona, rng, tag):
        return add_line_noise(text, persona.line_noise, rng), {}

    async def agent_out(self, text, tag):
        return {}


def _language(text: str, persona_language: str | None = None) -> str:
    if persona_language == "english":
        return "en-IN"
    return "hi-IN" if persona_language in ("hinglish", "hindi_heavy") or is_hinglish(text) else "en-IN"


class VoiceChannel:
    def __init__(self, *, stt: STT, agent_tts: TTS, caller_tts: TTS, frontend: bool = True,
                 noise: Audio | None = None, audio_dir: Path | None = None, default_snr_db: float | None = 20.0):
        """default_snr_db applies to personas that don't set their own; 20 dB is a decent mobile line."""
        self.stt, self.agent_tts, self.caller_tts = stt, agent_tts, caller_tts
        self.frontend, self.noise, self.audio_dir = frontend, noise, audio_dir
        self.default_snr_db = default_snr_db

    def _speakable(self, text: str) -> str:
        return to_speakable(text) if self.frontend else text

    def _save(self, tag: str, audio: Audio) -> None:
        if self.audio_dir is not None:
            self.audio_dir.mkdir(parents=True, exist_ok=True)
            (self.audio_dir / f"{tag}.wav").write_bytes(to_wav(audio))

    async def caller_to_agent(self, text, persona, rng, tag):
        spoken = self._speakable(text)
        audio, tts_ms = await self.caller_tts.synthesize(spoken, _language(text, persona.language))
        audio.meta.setdefault("source_text", text)  # only the fake transcriber reads this
        snr = persona.snr_db if persona.snr_db is not None else self.default_snr_db
        noisy = mix_noise(audio, snr, rng, self.noise)
        self._save(tag, noisy)
        heard, stt_ms = await self.stt.transcribe(noisy)
        return heard, {"spoken": spoken, "tts_ms": round(tts_ms, 1), "stt_ms": round(stt_ms, 1),
                       "audio_s": round(audio.seconds, 2), "snr_db": snr}

    async def agent_out(self, text, tag):
        spoken = self._speakable(text)
        audio, tts_ms = await self.agent_tts.synthesize(spoken, _language(text))
        self._save(tag, audio)
        return {"spoken": spoken, "tts_ms": round(tts_ms, 1), "audio_s": round(audio.seconds, 2)}
