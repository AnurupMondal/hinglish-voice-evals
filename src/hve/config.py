"""Settings read from the environment, one model and effort per role."""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_MODEL = "claude-opus-5-5"


@dataclass(frozen=True)
class RoleConfig:
    model: str
    effort: str
    max_tokens: int


@dataclass(frozen=True)
class Settings:
    agent: RoleConfig
    caller: RoleConfig
    judge: RoleConfig
    refusal_fallback: bool

    @classmethod
    def from_env(cls) -> "Settings":
        def role(name: str, effort: str, max_tokens: int) -> RoleConfig:
            return RoleConfig(
                model=os.getenv(f"HVE_{name}_MODEL", DEFAULT_MODEL),
                effort=os.getenv(f"HVE_{name}_EFFORT", effort),
                max_tokens=max_tokens,
            )

        return cls(
            # The agent and caller run at low effort: on a phone call, a slow reply is a failure.
            agent=role("AGENT", "low", 4096),
            caller=role("CALLER", "low", 2048),
            judge=role("JUDGE", "high", 16000),
            refusal_fallback=os.getenv("HVE_REFUSAL_FALLBACK", "1") == "1",
        )
