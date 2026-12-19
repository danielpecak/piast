"""Ahnentafel numbering: the whole table, in one walk.

The Ahnentafel (Sosa-Stradonitz, Kekule) scheme numbers a person's direct
ancestors and **nothing else**: the proband is 1, and the father and
mother of number *k* are *2k* and *2k+1*. There is no slot for a sibling,
an uncle or a cousin, and no way to make one — the numbering is an index
into a binary tree of ancestry, so a collateral relative simply has no
number. That is a property of the scheme, not a limitation here. Schemes
that *do* number descendants (d'Aboville, Register/NGSQ) are different
systems and would be different functions.

Which is why this is a table-producing function rather than a
per-person method. Asking "what number does this person have" one
individual at a time re-walks the pedigree for every question, and worse,
cannot express the interesting answer: under pedigree collapse a single
ancestor legitimately holds *several* numbers, and a report that hides
that hides the intermarriage that caused it.
"""

from __future__ import annotations

from collections.abc import Collection

from piast.model.family import Family
from piast.model.individual import Individual


def ahnentafel(
    root: Individual,
    generations: int | None = None,
    *,
    pedigree: Collection[str] | None = None,
) -> dict[int, Individual]:
    """Numbers ``root`` and every direct ancestor reachable from them.

    Args:
        root: The proband, who becomes number 1.
        generations: Maximum number of steps to walk upward (``1`` =
            parents only, ``2`` = parents + grandparents, ...). ``0``
            yields just the proband. ``None`` (the default) walks the
            full ancestry.
        pedigree: Which ``PEDI`` linkage types to walk through, e.g.
            ``{"birth"}`` for the blood line only. Compared
            case-insensitively; a ``FAMC`` with no ``PEDI`` counts as
            ``"birth"``, per spec. ``None`` (the default) accepts any
            link; an empty collection accepts none. Where a person has
            several qualifying ``FAMC`` links, the first is used — a
            number has room for one father and one mother, so one family
            has to be chosen.

    Returns:
        ``number -> individual``, in increasing numeric order. Numbers
        with nobody recorded are absent rather than present-and-empty, so
        the table is sparse: a missing mother leaves 3 unused without
        disturbing 4 and 5. The same individual may appear under more
        than one number (pedigree collapse), so the table can hold fewer
        distinct people than entries.

    Note:
        Because collapse is expanded rather than folded away, a pedigree
        with many intermarriages can produce far more entries than it has
        people — every distinct path from ``root`` earns its own number,
        which is what the scheme means. Pass ``generations`` to bound it.
        Corrupt data recording someone as their own ancestor is safe: a
        lineage never revisits a person already on it.
    """
    table: dict[int, Individual] = {}
    lineage: set[str] = set()
    # (person, number, leaving) - the leaving frame pops the person back
    # off the current lineage, so the guard is "already on *this* path",
    # not "seen anywhere", which is what lets collapse produce several
    # numbers for one person.
    stack: list[tuple[Individual, int, bool]] = [(root, 1, False)]

    while stack:
        person, number, leaving = stack.pop()
        if leaving:
            lineage.discard(person.xref_id)
            continue
        if person.xref_id in lineage:
            continue
        if generations is not None and number >= 2 ** (generations + 1):
            continue

        table[number] = person
        lineage.add(person.xref_id)
        stack.append((person, number, True))

        family = _parent_family(person, pedigree)
        if family is None:
            continue
        # Push order does not affect the result — every number is decided
        # by the path that reaches it, and the table is sorted on the way
        # out — so the mother goes on first purely to make the father pop
        # first, which is the order a person reads the walk in.
        for parent, parent_number in (
            (family.wife, 2 * number + 1),
            (family.husband, 2 * number),
        ):
            if parent is not None:
                stack.append((parent, parent_number, False))

    return dict(sorted(table.items()))


def _parent_family(person: Individual, pedigree: Collection[str] | None) -> Family | None:
    """The ``FAMC`` supplying this person's numbered parents, if any.

    The *first* family whose linkage type qualifies — not "the first
    family, discarded if it does not qualify", which would lose the blood
    line for anyone whose file lists an adoptive family first.
    """
    for family in person.families_as_child:
        if pedigree is None:
            return family
        linkage = person.pedigree(family)
        if linkage is not None and linkage.casefold() in {
            wanted.casefold() for wanted in pedigree
        }:
            return family
    return None
