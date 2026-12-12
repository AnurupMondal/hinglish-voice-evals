"""Put what the caller wrote and what the transcriber heard into one form before comparing.

The caller writes "6 baje" and "9845012345"; a Hindi transcriber in Roman-script mode
writes the same speech as "chhah baje" and "nau aath chaar ...". Counted word by word, a
perfectly heard phone number scores a 500% word error rate. So before scoring, both sides:

- say every number as digits, one token per digit ("9845012345" and "nau aath ..." both
  become 9 8 4 5 0 1 2 3 4 5);
- use one spelling for a few words that have several common Roman spellings ("jee", "ji").

Both sides go through the same steps, so a word that is also a number word ("kar do")
changes the same way on each side and can't count as an error. The lists are short on
purpose: every entry is a spelling choice, not a hearing mistake, and widening them would
hide real errors."""

from __future__ import annotations

import re

NUMBER_WORDS: dict[str, str] = {
    # Hindi, with the Roman spellings transcribers and callers use
    "shoonya": "0", "shunya": "0", "sunya": "0", "zero": "0",
    "ek": "1", "one": "1",
    "do": "2", "two": "2",
    "teen": "3", "three": "3",
    "chaar": "4", "char": "4", "four": "4",
    "paanch": "5", "panch": "5", "five": "5",
    "chhah": "6", "chhe": "6", "chheh": "6", "chah": "6", "chha": "6", "che": "6", "six": "6",
    "saat": "7", "seven": "7",
    "aath": "8", "eight": "8",
    "nau": "9", "nav": "9", "nine": "9",
    "das": "10", "ten": "10",
    "gyarah": "11", "gyaarah": "11", "eleven": "11",
    "barah": "12", "baarah": "12", "twelve": "12",
    "terah": "13", "chaudah": "14", "pandrah": "15", "solah": "16",
    "satrah": "17", "atharah": "18", "athaarah": "18", "attharah": "18", "unnis": "19", "unnees": "19",
    "bees": "20", "ikkees": "21", "baees": "22", "teis": "23", "chaubees": "24", "pachchees": "25",
    "chabbis": "26", "chhabbees": "26", "sattaees": "27", "atthaees": "28", "untees": "29",
    "tees": "30", "ikattis": "31",
    # English tens and the ordinals used for dates ("the 16th", "the sixteenth")
    "twenty": "20", "thirty": "30", "forty": "40", "fifty": "50",
    "first": "1", "second": "2", "third": "3", "fourth": "4", "fifth": "5", "sixth": "6",
    "seventh": "7", "eighth": "8", "ninth": "9", "tenth": "10", "eleventh": "11",
    "twelfth": "12", "thirteenth": "13", "fourteenth": "14", "fifteenth": "15",
    "sixteenth": "16", "seventeenth": "17", "eighteenth": "18", "nineteenth": "19",
    "twentieth": "20", "thirtieth": "30",
}

SPELLINGS: dict[str, str] = {
    "jee": "ji",
    "dr": "doctor",
    "nahin": "nahi",
    "haanji": "haan ji",
}


def normalize(text: str) -> list[str]:
    """Lower-case word tokens with numbers as single digits and spellings unified."""
    out: list[str] = []
    for w in re.findall(r"\w+", text.lower()):
        w = re.sub(r"^(\d+)(st|nd|rd|th)$", r"\1", w)  # "16th" is the number 16
        w = SPELLINGS.get(w, w)
        w = NUMBER_WORDS.get(w, w)
        for part in w.split():
            out.extend(list(part) if part.isdigit() else [part])
    return out


def digits(text: str) -> str:
    """Every number in the text, written as one string of digits."""
    return "".join(t for t in normalize(text) if t.isdigit())
