"""Putting a word to a relationship, in a particular language.

Split off from ``piast.analysis.relationship`` on purpose: that module
works out the *structure* (how many generations up to the shared
ancestor, how many back down), which is the same everywhere, while the
word for it is not. Polish alone needs three facts English never asks
for — a father's brother is a ``stryj`` and a mother's is a ``wuj``, a
brother's son is a ``bratanek`` and a sister's a ``siostrzeniec``.

Each language module exposes the same ``name_of(relationship, *, sex,
side, link_sex)``, a pure function of data with no document behind it.
``describe`` is the convenience that starts from two people, works out
the structure and the extra facts a language may want, and hands both to
the namer.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Literal, Protocol

from piast.analysis.relationship import Relationship, Side, relationship
from piast.analysis.subset import direct_ancestors
from piast.model.individual import Individual
from piast.naming import english, polish


class Namer(Protocol):
    """What every language module here implements."""

    def __call__(
        self,
        relationship: Relationship,
        *,
        sex: str | None = None,
        side: Side | None = None,
        link_sex: str | None = None,
    ) -> str:
        """Names ``relationship`` in one language."""


LANGUAGES: dict[str, Namer] = {"en": english.name_of, "pl": polish.name_of}
"""The language modules, by ISO 639-1 code."""


def describe(
    first: Individual,
    second: Individual,
    *,
    language: Literal["en", "pl"] | str = "en",
    pedigree: Collection[str] | None = None,
) -> str | None:
    """Says what ``second`` is to ``first``, in words.

    Works out the relationship, then the two extra facts a language may
    need: which side of ``first``'s family the connection runs through
    (``stryj`` or ``wuj``), and the sex of the sibling a nephew or niece
    comes through (``bratanek`` or ``siostrzeniec``). A language that
    does not need them ignores them.

    Args:
        first: The person the relationship is read from ("X is my ...").
        second: The person it is read to.
        language: An ISO 639-1 code present in ``LANGUAGES`` —
            ``"en"`` or ``"pl"``.
        pedigree: Which ``PEDI`` linkage types count, as in
            ``piast.analysis.relationship.relationship``.

    Returns:
        The name of the relationship, or ``None`` when the two are not
        blood relatives — including when they are married to each other,
        which is a relationship this scheme has no word for.

    Raises:
        KeyError: If ``language`` is not one of ``LANGUAGES``.
    """
    found = relationship(first, second, pedigree=pedigree)
    if found is None:
        return None
    namer = LANGUAGES[language]
    return namer(
        found,
        sex=second.sex,
        side=_side(first, second, found, pedigree),
        link_sex=_link_sex(first, second, found, pedigree),
    )


def _side(
    first: Individual,
    second: Individual,
    found: Relationship,
    pedigree: Collection[str] | None,
) -> Side | None:
    """Which of ``first``'s parents the connection runs through.

    Args:
        first: The person the relationship is read from.
        second: The person it is read to.
        found: Their relationship, used to check the route really is one
            generation shorter through the parent in question.
        pedigree: Which ``PEDI`` linkage types count.

    Returns:
        ``"paternal"``, ``"maternal"``, or ``None`` when the route runs
        through neither parent (a descendant), through both (a full
        sibling), or through a parent the file does not record.
    """
    if found.up < 1:
        return None
    father, mother = _parents(first, pedigree)
    through_father = _runs_through(father, second, found, pedigree)
    through_mother = _runs_through(mother, second, found, pedigree)
    if through_father and not through_mother:
        return "paternal"
    if through_mother and not through_father:
        return "maternal"
    return None


def _runs_through(
    parent: Individual | None,
    second: Individual,
    found: Relationship,
    pedigree: Collection[str] | None,
) -> bool:
    """Whether the route to ``second`` is one generation shorter via ``parent``."""
    if parent is None:
        return False
    from_parent = relationship(parent, second, pedigree=pedigree)
    return from_parent is not None and from_parent.up == found.up - 1


def _link_sex(
    first: Individual,
    second: Individual,
    found: Relationship,
    pedigree: Collection[str] | None,
) -> str | None:
    """The sex of the sibling a nephew or niece is reached through.

    Args:
        first: The person the relationship is read from.
        second: The person it is read to.
        found: Their relationship; only a nephew or niece one generation
            down has a single unambiguous linking sibling.
        pedigree: Which ``PEDI`` linkage types count.

    Returns:
        ``"M"``, ``"F"``, or ``None`` when there is no single linking
        sibling or their sex is unrecorded.
    """
    if found.kind != "nibling" or found.down != 2:
        return None
    for parent in _parents(second, pedigree):
        if parent is None:
            continue
        between = relationship(first, parent, pedigree=pedigree)
        if between is not None and between.kind == "sibling":
            return parent.sex
    return None


def _parents(
    person: Individual, pedigree: Collection[str] | None
) -> tuple[Individual | None, Individual | None]:
    """``person``'s father and mother, following ``pedigree``."""
    for family in person.families_as_child:
        if pedigree is None:
            return family.husband, family.wife
        linkage = person.pedigree(family)
        if linkage is not None and linkage.casefold() in {v.casefold() for v in pedigree}:
            return family.husband, family.wife
    return None, None


__all__ = ["LANGUAGES", "Namer", "describe", "direct_ancestors", "english", "polish"]
