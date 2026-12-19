"""English names for a relationship structure."""

from __future__ import annotations

from piast.analysis.relationship import Relationship, Side

_ORDINALS = ["zeroth", "first", "second", "third", "fourth", "fifth", "sixth", "seventh"]
_TIMES = ["", "once", "twice", "three times", "four times", "five times"]


def name_of(
    relationship: Relationship,
    *,
    sex: str | None = None,
    side: Side | None = None,
    link_sex: str | None = None,
) -> str:
    """Names ``relationship`` in English.

    Args:
        relationship: The structure to name.
        sex: The ``SEX`` value of the person being named — ``"M"``,
            ``"F"``, or ``None`` for the sexless form ("parent",
            "sibling").
        side: Ignored. English has one word for an uncle whichever
            parent he belongs to; the argument exists so every language
            module takes the same call.
        link_sex: Ignored, for the same reason — a nephew is a nephew
            whether he is a brother's or a sister's son.

    Returns:
        The relationship in words, e.g. ``"great-grandmother"`` or
        ``"first cousin twice removed"``.
    """
    del side, link_sex  # English asks for neither.

    if relationship.kind == "self":
        return "self"
    if relationship.kind == "ancestor":
        if relationship.up == 1:
            return _by_sex(sex, "father", "mother", "parent")
        grandparent = _by_sex(sex, "grandfather", "grandmother", "grandparent")
        return _greats(relationship.up - 2) + grandparent
    if relationship.kind == "descendant":
        if relationship.down == 1:
            return _by_sex(sex, "son", "daughter", "child")
        grandchild = _by_sex(sex, "grandson", "granddaughter", "grandchild")
        return _greats(relationship.down - 2) + grandchild
    if relationship.kind == "sibling":
        return _by_sex(sex, "brother", "sister", "sibling")
    if relationship.kind == "avuncular":
        return _greats(relationship.up - 2) + _by_sex(sex, "uncle", "aunt", "uncle or aunt")
    if relationship.kind == "nibling":
        return _greats(relationship.down - 2) + _by_sex(sex, "nephew", "niece", "nephew or niece")
    return _cousin(relationship)


def _by_sex(sex: str | None, male: str, female: str, neutral: str) -> str:
    """Picks the form matching ``sex``, falling back to the sexless one."""
    if sex == "M":
        return male
    if sex == "F":
        return female
    return neutral


def _greats(count: int) -> str:
    """``"great-"`` repeated ``count`` times, empty when ``count`` is below one."""
    return "great-" * max(0, count)


def _cousin(relationship: Relationship) -> str:
    """``"second cousin once removed"`` and its relatives."""
    degree = relationship.cousin_degree
    ordinal = _ORDINALS[degree] if degree < len(_ORDINALS) else f"{degree}th"
    name = f"{ordinal} cousin"
    removed = relationship.removed
    if removed == 0:
        return name
    times = _TIMES[removed] if removed < len(_TIMES) else f"{removed} times"
    return f"{name} {times} removed"
