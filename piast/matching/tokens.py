"""Name-token subset matching: e.g. "Judyta Salicka" ⊂ "Judyta Maria Salicka".

A deliberately different mechanism from edit distance/phonetics: it
catches the case of a middle name being present in one record and absent
in another, which a character-level comparison of the full strings
wouldn't recognize as a near-match at all.
"""

from __future__ import annotations

from piast.matching.normalize import strip_polish_diacritics


def _tokenize(name: str, fold_diacritics: bool) -> list[str]:
    """Splits a name into lowercase comparison tokens.

    Slashes are turned into separators rather than stripped in place, so
    a GEDCOM ``NAME`` value (``"Judyta Maria /Salicka/"``, where the slashes
    delimit the surname) tokenizes the same as the plain text form —
    without ever fusing two adjacent tokens into one.
    """
    text = name.replace("/", " ").lower()
    if fold_diacritics:
        text = strip_polish_diacritics(text)
    return text.split()


def is_name_subset(query: str, candidate: str, fold_diacritics: bool = True) -> bool:
    """Checks whether ``query``'s tokens are an ordered subsequence of ``candidate``'s.

    Splits both strings on whitespace and checks that every token in
    ``query`` appears in ``candidate``, in the same relative order,
    allowing ``candidate`` to have extra tokens interspersed (but not
    reordered). This is exactly the "subset of names" relation, not a
    plain set/multiset comparison — ``"Salicka Judyta"`` is not a subset of
    ``"Judyta Maria Salicka"`` even though both words appear, because the
    order doesn't match.

    Accepts raw GEDCOM ``NAME`` values on either side: the slashes that
    delimit a surname (``"Judyta Maria /Salicka/"``) are treated as token
    separators, so they neither block a match nor fuse adjacent tokens.

    Args:
        query: The (typically shorter) name to test, e.g. ``"Judyta
            Salicka"``.
        candidate: The (typically fuller) name to test against, e.g.
            ``"Judyta Maria /Salicka/"``.
        fold_diacritics: Whether to fold Polish diacritics on both sides
            before comparing, so ``"Wladyslaw"`` matches ``"Władysław"``
            (records transcribed without Polish letters are common).
            Comparison is case-insensitive either way.

    Returns:
        ``True`` if every token of ``query`` can be matched to a token of
        ``candidate`` in order; ``True`` vacuously if ``query`` has no
        tokens; ``False`` otherwise.
    """
    query_tokens = _tokenize(query, fold_diacritics)
    candidate_tokens = _tokenize(candidate, fold_diacritics)

    position = 0
    for token in query_tokens:
        while position < len(candidate_tokens) and candidate_tokens[position] != token:
            position += 1
        if position >= len(candidate_tokens):
            return False
        position += 1
    return True
