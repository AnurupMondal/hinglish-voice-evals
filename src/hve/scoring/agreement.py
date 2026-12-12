"""How far to trust the judge: compare its labels with hand labels on the same calls."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..stats import cohens_kappa


def load_labels(path: Path) -> dict[str, dict[str, bool]]:
    """Hand labels as JSONL: {"call_id": ..., "labels": {"task_handled": true, ...}}"""
    out: dict[str, dict[str, bool]] = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            out[row["call_id"]] = row["labels"]
    return out


def agreement(judged: dict[str, dict[str, bool]], human: dict[str, dict[str, bool]]) -> dict[str, Any]:
    """Per criterion: how many calls both labelled, raw agreement, and Cohen's kappa."""
    shared = sorted(set(judged) & set(human))
    criteria = sorted({c for cid in shared for c in human[cid]})
    result: dict[str, Any] = {"n_calls": len(shared), "criteria": {}}
    for c in criteria:
        pairs = [(judged[cid][c], human[cid][c]) for cid in shared if c in judged[cid] and c in human[cid]]
        if not pairs:
            continue
        a, b = [p[0] for p in pairs], [p[1] for p in pairs]
        result["criteria"][c] = {
            "n": len(pairs),
            "agreement": round(sum(x == y for x, y in pairs) / len(pairs), 3),
            "kappa": None if (k := cohens_kappa(a, b)) is None else round(k, 3),
            "judge_pass_rate": round(sum(a) / len(a), 3),
            "human_pass_rate": round(sum(b) / len(b), 3),
        }
    return result
