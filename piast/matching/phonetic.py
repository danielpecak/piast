"""Daitch-Mokotoff Soundex: phonetic coding for Slavic/Yiddish/German surnames.

Standard Soundex is tuned for English and performs poorly on the surname
spellings found in Central/Eastern European genealogical records (per the
project's own design notes) — Daitch-Mokotoff was designed specifically
for that case: six-digit codes (versus four), context-sensitive digraphs/
trigraphs (``SCH``, ``TSCH``, ``ZH``...), and *branching* — a name can
legitimately code to more than one value when a letter combination is
phonetically ambiguous (e.g. ``CH`` as a German "kh" sound vs. a Slavic
"ch" sound).

The coding table and algorithm below are transcribed from the published
JewishGen rules and cross-checked digit-for-digit against the Apache
Commons Codec reference implementation's rule table (the de facto
industry-standard implementation) — see the tests for worked examples.
"""

from __future__ import annotations

_VOWELS = frozenset("aeiouyęą")


def _rule(
    start: str, before_vowel: str, other: str
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """Builds one coding-table row from its three ``"alt1|alt2"`` columns."""
    return (tuple(start.split("|")), tuple(before_vowel.split("|")), tuple(other.split("|")))


_RULES: dict[str, tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]] = {
    # Vowels: coded only at the very start of the name.
    "a": _rule("0", "", ""),
    "e": _rule("0", "", ""),
    "i": _rule("0", "", ""),
    "o": _rule("0", "", ""),
    "u": _rule("0", "", ""),
    "y": _rule("1", "", ""),
    # Plain consonants.
    "b": _rule("7", "7", "7"),
    "d": _rule("3", "3", "3"),
    "f": _rule("7", "7", "7"),
    "g": _rule("5", "5", "5"),
    "h": _rule("5", "5", ""),
    "k": _rule("5", "5", "5"),
    "l": _rule("8", "8", "8"),
    "m": _rule("6", "6", "6"),
    "n": _rule("6", "6", "6"),
    "p": _rule("7", "7", "7"),
    "q": _rule("5", "5", "5"),
    "r": _rule("9", "9", "9"),
    "s": _rule("4", "4", "4"),
    "t": _rule("3", "3", "3"),
    "v": _rule("7", "7", "7"),
    "w": _rule("7", "7", "7"),
    "x": _rule("5", "54", "54"),
    "z": _rule("4", "4", "4"),
    # Polish nasal vowels: JewishGen's own extension — coded as an "n"-like
    # 6 only in the "elsewhere" position, or not at all.
    "ę": _rule("", "", "|6"),
    "ą": _rule("", "", "|6"),
    # Romanian t-cedilla/t-comma, equivalent to plain "t" or affricate "ts".
    "ţ": _rule("3|4", "3|4", "3|4"),
    "ț": _rule("3|4", "3|4", "3|4"),
    # Vowel diphthongs.
    "ai": _rule("0", "1", ""),
    "aj": _rule("0", "1", ""),
    "ay": _rule("0", "1", ""),
    "au": _rule("0", "7", ""),
    "ei": _rule("0", "1", ""),
    "ej": _rule("0", "1", ""),
    "ey": _rule("0", "1", ""),
    "eu": _rule("1", "1", ""),
    "ia": _rule("1", "", ""),
    "ie": _rule("1", "", ""),
    "io": _rule("1", "", ""),
    "iu": _rule("1", "", ""),
    "oi": _rule("0", "1", ""),
    "oj": _rule("0", "1", ""),
    "oy": _rule("0", "1", ""),
    "ui": _rule("0", "1", ""),
    "uj": _rule("0", "1", ""),
    "uy": _rule("0", "1", ""),
    "ue": _rule("0", "1", ""),
    # Two-letter consonant combinations that always code as one unit.
    "cz": _rule("4", "4", "4"),
    "cs": _rule("4", "4", "4"),
    "ds": _rule("4", "4", "4"),
    "dz": _rule("4", "4", "4"),
    "dt": _rule("3", "3", "3"),
    "fb": _rule("7", "7", "7"),
    "ks": _rule("5", "54", "54"),
    "kh": _rule("5", "5", "5"),
    "mn": _rule("66", "66", "66"),
    "nm": _rule("66", "66", "66"),
    "pf": _rule("7", "7", "7"),
    "ph": _rule("7", "7", "7"),
    "sh": _rule("4", "4", "4"),
    "sc": _rule("2", "4", "4"),
    "st": _rule("2", "43", "43"),
    "sd": _rule("2", "43", "43"),
    "sz": _rule("4", "4", "4"),
    "th": _rule("3", "3", "3"),
    "ts": _rule("4", "4", "4"),
    "tc": _rule("4", "4", "4"),
    "tz": _rule("4", "4", "4"),
    "zd": _rule("2", "43", "43"),
    "zh": _rule("4", "4", "4"),
    "zs": _rule("4", "4", "4"),
    # Three-letter (and longer) consonant combinations.
    "chs": _rule("5", "54", "54"),
    "csz": _rule("4", "4", "4"),
    "czs": _rule("4", "4", "4"),
    "drz": _rule("4", "4", "4"),
    "drs": _rule("4", "4", "4"),
    "dsh": _rule("4", "4", "4"),
    "dsz": _rule("4", "4", "4"),
    "dzh": _rule("4", "4", "4"),
    "dzs": _rule("4", "4", "4"),
    "sch": _rule("4", "4", "4"),
    "sht": _rule("2", "43", "43"),
    "szt": _rule("2", "43", "43"),
    "shd": _rule("2", "43", "43"),
    "szd": _rule("2", "43", "43"),
    "tch": _rule("4", "4", "4"),
    "trz": _rule("4", "4", "4"),
    "trs": _rule("4", "4", "4"),
    "tsh": _rule("4", "4", "4"),
    "tts": _rule("4", "4", "4"),
    "ttz": _rule("4", "4", "4"),
    "tzs": _rule("4", "4", "4"),
    "tsz": _rule("4", "4", "4"),
    "zdz": _rule("2", "4", "4"),
    "zhd": _rule("2", "43", "43"),
    "zsh": _rule("4", "4", "4"),
    "shch": _rule("2", "4", "4"),
    "shtch": _rule("2", "4", "4"),
    "shtsh": _rule("2", "4", "4"),
    "stch": _rule("2", "4", "4"),
    "strz": _rule("2", "4", "4"),
    "strs": _rule("2", "4", "4"),
    "stsh": _rule("2", "4", "4"),
    "szcz": _rule("2", "4", "4"),
    "szcs": _rule("2", "4", "4"),
    "ttch": _rule("4", "4", "4"),
    "tsch": _rule("4", "4", "4"),
    "ttsz": _rule("4", "4", "4"),
    "zdzh": _rule("2", "4", "4"),
    "zsch": _rule("4", "4", "4"),
    "ttsch": _rule("4", "4", "4"),
    "schtsch": _rule("2", "4", "4"),
    "schtsh": _rule("2", "4", "4"),
    "schtch": _rule("2", "4", "4"),
    # Branching cases: genuinely ambiguous sounds with two valid codings.
    "c": _rule("4|5", "4|5", "4|5"),
    "ch": _rule("4|5", "4|5", "4|5"),
    "ck": _rule("5|45", "5|45", "5|45"),
    "rs": _rule("4|94", "4|94", "4|94"),
    "rz": _rule("4|94", "4|94", "4|94"),
    "j": _rule("1|4", "|4", "|4"),
}

_MAX_PATTERN_LENGTH = max(len(pattern) for pattern in _RULES)

_FOLDING = {
    "ß": "s",
    "à": "a",
    "á": "a",
    "â": "a",
    "ã": "a",
    "ä": "a",
    "å": "a",
    "æ": "a",
    "ç": "c",
    "è": "e",
    "é": "e",
    "ê": "e",
    "ë": "e",
    "ì": "i",
    "í": "i",
    "î": "i",
    "ï": "i",
    "ð": "d",
    "ñ": "n",
    "ò": "o",
    "ó": "o",
    "ô": "o",
    "õ": "o",
    "ö": "o",
    "ø": "o",
    "ù": "u",
    "ú": "u",
    "û": "u",
    "ý": "y",
    "þ": "b",
    "ÿ": "y",
    "ć": "c",
    "ł": "l",
    "ś": "s",
    "ż": "z",
    "ź": "z",
}
"""Diacritic -> base-Latin-letter foldings, applied before table lookup.
Polish ``ę``/``ą`` are deliberately excluded — they have their own coding
rule above (a nasal vowel is not phonetically equivalent to plain e/a)."""


def _clean(name: str) -> str:
    """Lowercases, folds diacritics, strips separators/unknown characters.

    Whitespace and hyphens are dropped rather than treated as boundaries —
    per the spec, a multi-word name (``"Ben Aron"``) codes as a single
    word (``"Benaron"``). Any character that isn't a letter this module's
    coding table recognizes (digits, punctuation, unhandled accents) is
    silently dropped rather than raising, since real GEDCOM name fields
    routinely contain such noise.
    """
    result = []
    for char in name.lower():
        if char.isspace() or char == "-" or char == "'":
            continue
        folded = _FOLDING.get(char, char)
        if folded in _RULES:
            result.append(folded)
    return "".join(result)


def _longest_match(word: str, index: int) -> str:
    """The longest coding-table pattern matching ``word`` at ``index``.

    Every character surviving ``_clean`` has its own single-character
    rule, so a match of length 1 always exists as the final fallback.
    """
    limit = min(_MAX_PATTERN_LENGTH, len(word) - index)
    for length in range(limit, 0, -1):
        candidate = word[index : index + length]
        if candidate in _RULES:
            return candidate
    raise AssertionError(f"no Daitch-Mokotoff rule for character {word[index]!r}")


def _encode(
    word: str, index: int, digits: list[str], last_digit: str | None, results: set[str]
) -> None:
    """Recursively walks ``word`` from ``index``, branching on ambiguous codes."""
    if index >= len(word):
        results.add("".join(digits)[:6].ljust(6, "0"))
        return

    pattern = _longest_match(word, index)
    start, before_vowel, other = _RULES[pattern]
    next_index = index + len(pattern)

    if index == 0:
        alternatives = start
    else:
        next_char = word[next_index] if next_index < len(word) else ""
        alternatives = before_vowel if next_char in _VOWELS else other

    for alt in alternatives:
        new_digits = list(digits)
        if alt:
            first, rest = alt[0], alt[1:]
            if first != last_digit:
                new_digits.append(first)
            new_digits.extend(rest)
            new_last_digit = alt[-1]
        else:
            new_last_digit = None
        _encode(word, next_index, new_digits, new_last_digit, results)


def daitch_mokotoff(name: str) -> set[str]:
    """Encodes ``name`` as its Daitch-Mokotoff Soundex code(s).

    Unlike traditional Soundex, this can legitimately return more than one
    code for a single name: some letter combinations (``C``, ``CH``,
    ``CK``, ``J``, ``RS``/``RZ``) are phonetically ambiguous, and every
    valid reading is returned rather than picking one arbitrarily.

    Args:
        name: A name (given name, surname, or full name). Case-
            insensitive; Polish diacritics and the common Western
            European accented letters are folded to their base form.
            Whitespace/hyphens are dropped, so a multi-word name is coded
            as a single word.

    Returns:
        The set of six-digit code strings (e.g. ``{"739400", "734000"}``
        for "Peters"). Always at least one element; ``{"000000"}`` if
        ``name`` contains no recognizable letters.
    """
    cleaned = _clean(name)
    if not cleaned:
        return {"000000"}
    results: set[str] = set()
    _encode(cleaned, 0, [], None, results)
    return results
