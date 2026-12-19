"""Polish names for a relationship structure.

Polish kinship terms carry information English drops, which is the whole
reason for a per-language module rather than a lookup table:

- a father's brother is a ``stryj``, a mother's a ``wuj`` (their sisters
  are both ``ciotka``);
- a brother's children are ``bratanek``/``bratanica``, a sister's
  ``siostrzeniec``/``siostrzenica``;
- cousins take an adjective from the same distinction — ``brat
  stryjeczny`` on the father's side, ``brat cioteczny`` on the mother's.

Where the file does not say which side a relative comes from, this module
says so descriptively (``brat rodzica``) instead of picking a word. Both
``stryj`` and ``wuj`` would be claims the data does not support.
"""

from __future__ import annotations

from piast.analysis.relationship import Relationship, Side

_GENERATIONS_PLURAL_FEW = {2, 3, 4}
"""Polish counts 2-4 differently from 5 and up: "2 pokolenia", "5 pokoleń"."""


def name_of(
    relationship: Relationship,
    *,
    sex: str | None = None,
    side: Side | None = None,
    link_sex: str | None = None,
) -> str:
    """Names ``relationship`` in Polish.

    Args:
        relationship: The structure to name.
        sex: The ``SEX`` value of the person being named — ``"M"``,
            ``"F"``, or ``None`` for a sexless form where Polish has one
            (``rodzic``, ``rodzeństwo``).
        side: Which parent of the person the relationship is read *from*
            the connection runs through. Turns ``brat rodzica`` into
            ``stryj`` or ``wuj``, and a ``kuzyn`` into a ``brat
            stryjeczny`` or ``brat cioteczny``.
        link_sex: The sex of the sibling a nephew or niece is reached
            through, which is what separates ``bratanek`` from
            ``siostrzeniec``.

    Returns:
        The relationship in Polish.
    """
    if relationship.kind == "self":
        return "ta sama osoba"
    if relationship.kind == "ancestor":
        return _ancestor(relationship.up, sex)
    if relationship.kind == "descendant":
        return _descendant(relationship.down, sex)
    if relationship.kind == "sibling":
        return _by_sex(sex, "brat", "siostra", "rodzeństwo")
    if relationship.kind == "avuncular":
        return _avuncular(relationship.up, sex, side)
    if relationship.kind == "nibling":
        return _nibling(relationship.down, sex, link_sex)
    return _cousin(relationship, sex, side)


def _by_sex(sex: str | None, male: str, female: str, neutral: str) -> str:
    """Picks the form matching ``sex``, falling back to the sexless one."""
    if sex == "M":
        return male
    if sex == "F":
        return female
    return neutral


def _pra(count: int) -> str:
    """``"pra"`` repeated ``count`` times — Polish writes it as one word."""
    return "pra" * max(0, count)


def _ancestor(up: int, sex: str | None) -> str:
    """``ojciec``, ``dziadek``, ``pradziadek``, ``prapradziadek``, ..."""
    if up == 1:
        return _by_sex(sex, "ojciec", "matka", "rodzic")
    return _pra(up - 2) + _by_sex(sex, "dziadek", "babcia", "dziadek lub babcia")


def _descendant(down: int, sex: str | None) -> str:
    """``syn``, ``wnuk``, ``prawnuk``, ``praprawnuk``, ..."""
    if down == 1:
        return _by_sex(sex, "syn", "córka", "dziecko")
    return _pra(down - 2) + _by_sex(sex, "wnuk", "wnuczka", "wnuk lub wnuczka")


def _avuncular(up: int, sex: str | None, side: Side | None) -> str:
    """``stryj``/``wuj``/``ciotka``, and their adjectival forms further up."""
    if up == 2:
        if sex == "F":
            return "ciotka"
        if sex != "M":
            return "rodzeństwo rodzica"
        if side == "paternal":
            return "stryj"
        if side == "maternal":
            return "wuj"
        return "brat rodzica"
    # Further up, Polish switches to "<adjective> dziadek/babcia".
    adjective = _collateral_adjective(sex, side)
    return f"{adjective} {_ancestor(up - 1, sex)}"


def _collateral_adjective(sex: str | None, side: Side | None) -> str:
    """``stryjeczny``/``wujeczny``/``cioteczny``, agreeing with ``sex``."""
    if sex == "F":
        stem = "cioteczn"
    elif side == "paternal":
        stem = "stryjeczn"
    elif side == "maternal":
        stem = "wujeczn"
    else:
        stem = "cioteczn"
    return stem + ("a" if sex == "F" else "y")


def _nibling(down: int, sex: str | None, link_sex: str | None) -> str:
    """``bratanek``/``siostrzeniec`` and their descendants."""
    if down == 2:
        if link_sex == "M":
            return _by_sex(sex, "bratanek", "bratanica", "dziecko brata")
        if link_sex == "F":
            return _by_sex(sex, "siostrzeniec", "siostrzenica", "dziecko siostry")
        return _by_sex(sex, "syn rodzeństwa", "córka rodzeństwa", "dziecko rodzeństwa")
    # Deeper down, name them as a descendant of the nephew or niece.
    through = _nibling(2, "M" if link_sex != "F" else "F", link_sex)
    return f"{_descendant(down - 2, sex)} {_genitive_of_nibling(through)}"


def _genitive_of_nibling(word: str) -> str:
    """The genitive of the four nephew/niece nouns, for "wnuk bratanka"."""
    return {
        "bratanek": "bratanka",
        "bratanica": "bratanicy",
        "siostrzeniec": "siostrzeńca",
        "siostrzenica": "siostrzenicy",
    }.get(word, "rodzeństwa")


def _cousin(relationship: Relationship, sex: str | None, side: Side | None) -> str:
    """``brat stryjeczny``, ``kuzyn 2. stopnia``, ``... o 2 pokolenia dalej``."""
    degree = relationship.cousin_degree
    removed = relationship.removed

    if degree == 1 and removed == 0 and side is not None and sex in ("M", "F"):
        sibling = _by_sex(sex, "brat", "siostra", "rodzeństwo")
        return f"{sibling} {_collateral_adjective(sex, side)}"

    name = _by_sex(sex, "kuzyn", "kuzynka", "kuzyn lub kuzynka")
    if degree > 1:
        name = f"{name} {degree}. stopnia"
    elif removed:
        name = f"{name} 1. stopnia"
    if removed == 0:
        return name
    return f"{name}, o {removed} {_generations(removed)} dalej"


def _generations(count: int) -> str:
    """``pokolenie``/``pokolenia``/``pokoleń``, per Polish number agreement."""
    if count == 1:
        return "pokolenie"
    if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
        return "pokolenia"
    return "pokoleń"
