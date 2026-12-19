"""String similarity: difflib-based ratio, plus Jaro/Jaro-Winkler.

Per the project's design notes: ``difflib.SequenceMatcher`` (stdlib) is
sufficient for a general edit-distance-style ratio, so it's wrapped rather
than reimplemented; Jaro-Winkler has no stdlib equivalent and is small
enough (~50 lines) to implement directly rather than pulling in a
third-party dependency like ``jellyfish``/``rapidfuzz`` for it.
"""

from __future__ import annotations

from difflib import SequenceMatcher


def sequence_ratio(a: str, b: str) -> float:
    """A similarity ratio between ``a`` and ``b`` in ``[0.0, 1.0]``.

    Thin wrapper around ``difflib.SequenceMatcher.ratio()`` (longest
    matching blocks, not a true edit distance, but a good enough proxy for
    spelling variants per the project's design notes).

    Args:
        a: First string.
        b: Second string.

    Returns:
        ``1.0`` for identical strings (including both empty), ``0.0`` for
        strings with no characters in common.
    """
    return SequenceMatcher(None, a, b).ratio()


def jaro_similarity(s1: str, s2: str) -> float:
    """The Jaro similarity between ``s1`` and ``s2``, in ``[0.0, 1.0]``.

    Counts matching characters within a bounded window (half the length
    of the longer string, minus one) and half-transpositions among them,
    per the standard Jaro formula. Case-sensitive — compose with
    ``str.lower()`` or ``piast.matching.normalize`` if case-insensitive
    comparison is wanted.

    Args:
        s1: First string.
        s2: Second string.

    Returns:
        ``1.0`` if both strings are empty or identical; ``0.0`` if either
        is empty (but not both) or the two share no matching characters
        within the window.
    """
    len1, len2 = len(s1), len(s2)
    if len1 == 0 and len2 == 0:
        return 1.0
    if len1 == 0 or len2 == 0:
        return 0.0

    match_window = max(0, max(len1, len2) // 2 - 1)

    s1_matched = [False] * len1
    s2_matched = [False] * len2
    matches = 0
    for i, char in enumerate(s1):
        lo = max(0, i - match_window)
        hi = min(len2 - 1, i + match_window)
        for j in range(lo, hi + 1):
            if s2_matched[j] or s2[j] != char:
                continue
            s1_matched[i] = True
            s2_matched[j] = True
            matches += 1
            break

    if matches == 0:
        return 0.0

    matched_s1 = (char for char, is_matched in zip(s1, s1_matched, strict=True) if is_matched)
    matched_s2 = (char for char, is_matched in zip(s2, s2_matched, strict=True) if is_matched)
    mismatches = sum(1 for c1, c2 in zip(matched_s1, matched_s2, strict=True) if c1 != c2)
    transpositions = mismatches // 2

    return (matches / len1 + matches / len2 + (matches - transpositions) / matches) / 3


def jaro_winkler(s1: str, s2: str, prefix_scale: float = 0.1) -> float:
    """The Jaro-Winkler similarity between ``s1`` and ``s2``, in ``[0.0, 1.0]``.

    Boosts ``jaro_similarity`` for strings that share a common prefix —
    appropriate for surname variants, which more often diverge near the
    end (suffixes, transliteration of endings) than at the start.

    Args:
        s1: First string.
        s2: Second string.
        prefix_scale: Weight given to the common-prefix bonus. The
            standard value (and default) is ``0.1``. Winkler's guidance is
            to keep it at or below ``0.25``, above which the raw formula
            would overshoot ``1.0``; larger values are accepted but the
            result is clamped, so the return value is always a valid
            similarity.

    Returns:
        ``jaro_similarity(s1, s2)`` boosted by up to the first 4
        characters of common prefix, never exceeding ``1.0``.

    Raises:
        ValueError: If ``prefix_scale`` is negative, which would turn the
            prefix bonus into a penalty and could drive the result below
            ``0.0``.
    """
    if prefix_scale < 0:
        raise ValueError("prefix_scale must be non-negative")

    jaro = jaro_similarity(s1, s2)
    prefix_length = 0
    for c1, c2 in zip(s1, s2, strict=False):
        if c1 != c2:
            break
        prefix_length += 1
        if prefix_length == 4:
            break
    return min(1.0, jaro + prefix_length * prefix_scale * (1 - jaro))
