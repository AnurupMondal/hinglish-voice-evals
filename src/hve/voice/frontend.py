"""Text-to-speech front end: Roman Hinglish in, text a Hindi voice reads well out.

The agent writes Hinglish in Roman script ("Ji, kal shaam 5 baje slot free hai"). A Hindi
voice reads Devanagari Hindi well and Roman Hindi badly, so the front end:

- writes known Hindi words in Devanagari and keeps everything else (English words, names it
  doesn't know) in Latin script, as in Sarvam's own code-mixed examples;
- leaves English-only sentences alone, so "Is the slot free?" isn't turned into Hindi;
- spaces out phone numbers so they're read digit by digit, in the groups the agent said;
- expands "Dr." so it isn't read as "drive" or "D R".

It is deliberately a word list, not a model: every change it makes can be read and tested,
and `unmapped_words()` shows which Hindi words in a run it missed, to grow the list from data."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable

from .lexicon import AMBIGUOUS, HINDI, NAMES

_TOKEN = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?|\d+|\s+|.", re.DOTALL)
_PHONE = re.compile(r"(?<!\d)(\d{5})[\s-]?(\d{5})(?!\d)|(?<!\d)(\d{3,4})[\s-](\d{3})[\s-](\d{3,4})(?!\d)")
_DR = re.compile(r"\bDr\.?\s", re.IGNORECASE)


def is_hinglish(text: str) -> bool:
    """True when the sentence has at least one Hindi word that isn't also an English word or a name."""
    return any(w in HINDI and w not in AMBIGUOUS and w not in NAMES for w in re.findall(r"[a-z]+", text.lower()))


def _space_digits(m: re.Match) -> str:
    groups = [g for g in m.groups() if g]
    return ", ".join(" ".join(g) for g in groups)


def to_speakable(text: str) -> str:
    text = _DR.sub("Doctor ", text)
    text = _PHONE.sub(_space_digits, text)
    if not is_hinglish(text):
        return text
    out = []
    for tok in _TOKEN.findall(text):
        low = tok.lower()
        out.append(HINDI.get(low, tok) if tok[:1].isalpha() else tok)
    return "".join(out)


def unmapped_words(texts: Iterable[str]) -> Counter:
    """Latin-script words left in Hinglish sentences. Hindi words among them are gaps in the list."""
    counts: Counter = Counter()
    for t in texts:
        if is_hinglish(t):
            counts.update(w for w in re.findall(r"[A-Za-z]+", to_speakable(t)) if w.lower() not in HINDI)
    return counts


_ROMAN: dict[str, str] = {}
for _roman, _deva in HINDI.items():
    _ROMAN.setdefault(_deva, _roman)  # first spelling in the list wins


def to_roman(text: str) -> str:
    """Undo to_speakable() for words in the list, so a Devanagari transcript can be compared
    word by word with what the caller wrote. Words outside the list are left as they are."""
    return re.sub(r"[\u0900-\u097F]+", lambda m: _ROMAN.get(m.group(0), m.group(0)), text)
