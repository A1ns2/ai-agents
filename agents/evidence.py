"""Checks what the model wrote against the real text.

A small model makes mistakes and sometimes invents things. So every finding needs
an exact quote, and code looks for that quote. What cannot be found is removed.
"""

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

MIN_QUOTE = 6
LONG = 320
PART = 40  # a long quote may also be proven by one exact part of this length
ALMOST = 0.85  # how much a quote with a small copying mistake must look like the real line
ADDRESS = r"\b\d{1,3}(?:\.\d{1,3}){3}\b"
# Things that are easy to check and harmful when wrong: addresses, web domains, vulnerability numbers, and counts from 10
NAMES = rf"{ADDRESS}|\bCVE-\d{{4}}-\d+\b|\b(?:[a-z0-9-]+\.)+(?:com|net|org|nl|io|info|biz|xyz|top|ru|eu|co|uk)\b"
NUMBER = r"(?<![\w.,:/-])\d+(?:[.,:]\d+)*(?!\w)"
FACT = re.compile(rf"{NAMES}|{NUMBER}", re.IGNORECASE)
FACT_WITHOUT_NUMBERS = re.compile(NAMES, re.IGNORECASE)


@dataclass
class Place:
    source: str
    line: int
    text: str  # the complete line, or the sentence if the line is very long


def _flat(text: str) -> tuple[str, list[int]]:
    """Lower case with single spaces, and for every character its position in the original."""
    out, places, space = [], [], True
    for position, character in enumerate(text):
        if character.isspace():
            if not space:
                out.append(" ")
                places.append(position)
            space = True
            continue
        space = False
        character = {"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-"}.get(character, character)
        for part in character.lower():
            out.append(part)
            places.append(position)
    return "".join(out), places


def find_quote(quote: str, sources: dict[str, str], preferred: str = "") -> Place | None:
    wanted = _flat(quote.strip().strip("\"'`").removesuffix("...").removesuffix("\u2026"))[0].strip()
    wanted = re.sub(r"^(line )?\d+(: | \| )", "", wanted)  # the line number that our own tools put in front
    if len(wanted) < MIN_QUOTE:
        return None
    for name in sorted(sources, key=lambda n: n != preferred):
        text = sources[name]
        flat, places = _flat(text)
        found = flat.find(wanted)
        if found >= 0:
            return _place(name, text, places[found])
    return _almost_the_same(wanted, sources, preferred) or _one_part(wanted, sources, preferred)


def _place(name: str, text: str, start: int) -> Place:
    number = text.count("\n", 0, start) + 1
    line = text.split("\n")[number - 1]
    if len(line) > LONG:  # a paragraph: show the sentence and not everything
        inside = start - (text.rfind("\n", 0, start) + 1)
        first = max(line.rfind(end, 0, inside) + 2 for end in (". ", "? ", "! ")) if inside else 0
        first = 0 if first == 1 else first
        ends = [e for e in (line.find(end, inside + PART) for end in (". ", "? ", "! ")) if e >= 0]
        line = line[first:min(ends) + 1 if ends else len(line)][:600]
    return Place(name, number, line.strip())


def _one_part(wanted: str, sources: dict[str, str], preferred: str) -> Place | None:
    """For a quote that was glued together from a list: is one long part of it exactly right?"""
    for part in sorted(re.split(r"[.:;,]\s", wanted), key=len, reverse=True):
        if len(part) < PART:
            return None
        for name in sorted(sources, key=lambda n: n != preferred):
            flat, places = _flat(sources[name])
            if (found := flat.find(part)) >= 0:
                return _place(name, sources[name], places[found])
    return None


def _almost_the_same(wanted: str, sources: dict[str, str], preferred: str) -> Place | None:
    """Models often change a quote mark or a space. The page shows the real line, so that is no problem.

    Addresses and numbers must still be exactly right.
    """
    best, best_score = None, ALMOST
    facts = [_plain(fact) for fact in FACT.findall(wanted)]
    if len(wanted) < 15:
        return None
    for name in sorted(sources, key=lambda n: n != preferred):
        for number, line in enumerate(sources[name].split("\n"), 1):
            flat = _flat(line)[0].strip()
            if abs(len(flat) - len(wanted)) > len(wanted) * 0.35 or any(fact not in _plain(flat) for fact in facts):
                continue
            score = SequenceMatcher(None, wanted, flat, autojunk=False).ratio()
            if score > best_score:
                best, best_score = Place(name, number, line.strip()), score
    return best


def _plain(fact: str) -> str:
    return re.sub(r"(?<=\d),(?=\d)", "", fact.lower())


def unknown_facts(text: str, seen: str, numbers: bool = True) -> list[str]:
    """Numbers, addresses and domains in the text that no tool ever showed."""
    known, missing = _plain(seen), []
    for fact in (FACT if numbers else FACT_WITHOUT_NUMBERS).findall(text):
        plain = _plain(fact)
        if len(plain) < 2 or fact in missing:  # small numbers are often counted in the text itself
            continue
        if not re.search(rf"(?<![\w]){re.escape(plain)}(?!\w)", known):
            missing.append(fact)
    return missing
