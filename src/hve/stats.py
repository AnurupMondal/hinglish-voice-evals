"""Small statistics helpers, kept dependency-free."""

from __future__ import annotations


def percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    vs = sorted(values)
    k = (len(vs) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(vs) - 1)
    return vs[lo] + (vs[hi] - vs[lo]) * (k - lo)


def cohens_kappa(a: list[bool], b: list[bool]) -> float | None:
    """Agreement between two raters beyond what chance would give. 1 = perfect, 0 = chance.

    Returns None when kappa is undefined (both raters gave one label to everything)."""
    if len(a) != len(b) or not a:
        raise ValueError("need two equal-length, non-empty label lists")
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    expected = pa * pb + (1 - pa) * (1 - pb)
    if expected == 1:
        return None
    return (observed - expected) / (1 - expected)


def word_error_rate(reference: str | list[str], hypothesis: str | list[str]) -> float:
    """Word-level edit distance / reference length. Strings are lower-cased and stripped of
    punctuation; pass lists of tokens to compare text you have normalised yourself."""
    import re

    ref = re.findall(r"\w+", reference.lower()) if isinstance(reference, str) else reference
    hyp = re.findall(r"\w+", hypothesis.lower()) if isinstance(hypothesis, str) else hypothesis
    if not ref:
        return 0.0 if not hyp else 1.0
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i] + [0] * len(hyp)
        for j, h in enumerate(hyp, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h))
        prev = cur
    return prev[-1] / len(ref)
