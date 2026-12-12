"""Personas (how a caller talks) and scenarios (what the caller wants), loaded from YAML."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class Persona:
    id: str
    name: str
    language: str          # "hinglish" | "english" | "hindi_heavy"
    style: str             # how they talk, written for the caller LLM
    line_noise: float = 0.0  # text mode: chance per word of a simulated speech-to-text error
    snr_db: float | None = None  # voice mode: signal-to-noise ratio of the line; None is clean


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    today: date
    goal: str                       # what the caller wants, written for the caller LLM
    facts: dict[str, Any]           # what the caller knows: name, phone, preferences
    personas: list[str]             # personas this scenario is run with
    expect: dict[str, Any]          # outcome the hard checks compare against
    seed_bookings: list[dict[str, Any]] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


def _load_yaml_dir(path: Path) -> list[dict[str, Any]]:
    files = [path] if path.is_file() else sorted(path.glob("*.yaml"))
    items: list[dict[str, Any]] = []
    for f in files:
        data = yaml.safe_load(f.read_text(encoding="utf-8"))
        items.extend(data if isinstance(data, list) else [data])
    return items


def load_personas(path: Path) -> dict[str, Persona]:
    return {p["id"]: Persona(**p) for p in _load_yaml_dir(path)}


def _dates_to_str(value: Any) -> Any:
    """YAML reads 2026-12-15 as a date; the clinic DB and checks work with ISO strings."""
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _dates_to_str(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_dates_to_str(v) for v in value]
    return value


def load_scenarios(path: Path) -> list[Scenario]:
    out = []
    for raw in _load_yaml_dir(path):
        today = raw["today"]
        s = _dates_to_str({k: v for k, v in raw.items() if k != "today"})
        s["today"] = today if isinstance(today, date) else date.fromisoformat(str(today))
        out.append(Scenario(**s))
    ids = [s.id for s in out]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate scenario ids")
    return out
