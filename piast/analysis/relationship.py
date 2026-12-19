"""What two people are to each other, as structure rather than a word.

"Second cousin once removed" is two numbers in disguise: how many
generations each person stands below the ancestor they share. This module
computes that pair and classifies it; putting a *word* to it is a
separate job, and a localized one — Polish distinguishes a father's
brother (``stryj``) from a mother's (``wuj``) where English has only
"uncle" — so it lives in ``piast.naming``.

Keeping the two apart is what stops every language from having to
re-derive the genealogy, and what lets a caller sort or filter by
closeness without parsing prose.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from typing import Literal

from piast.analysis.kinship import most_recent_common_ancestors
from piast.analysis.subset import direct_ancestors
from piast.model.individual import Individual

Side = Literal["paternal", "maternal"]
"""Which parent a relationship runs through.

Not part of ``Relationship`` — it says nothing about the *shape* of the
connection, and only some languages need it (Polish tells a father's
brother from a mother's, English does not). ``piast.naming`` works it out
where it matters.
"""

Kind = Literal["self", "ancestor", "descendant", "sibling", "avuncular", "nibling", "cousin"]
"""The shape of a blood relationship, read from ``first`` to ``second``.

``"avuncular"`` is an uncle or aunt (or great-uncle, and so on);
``"nibling"`` is its mirror, a niece or nephew. Both are the standard
kinship terms for the pair, and both are deliberately sexless here — the
sex of the people involved matters to the *name*, not to the structure.
"""


@dataclass(frozen=True, slots=True)
class Relationship:
    """How two people are related, by generations to their shared ancestor.

    Read it as a route: from the first person go ``up`` generations to
    the nearest ancestor the two share, then ``down`` to the second.
    Sibling is ``(1, 1)``, first cousin ``(2, 2)``, a grandparent
    ``(2, 0)``, a nephew ``(1, 2)``.

    Attributes:
        kind: Which shape the pair of numbers falls into.
        up: Generations from the first person to the shared ancestor.
        down: Generations from that ancestor to the second person.
    """

    kind: Kind
    up: int
    down: int

    @property
    def cousin_degree(self) -> int:
        """First cousins are ``1``, second ``2``; ``0`` for anyone not a cousin.

        The smaller of the two distances, minus one — the usual
        definition, which is why a first cousin once removed
        (``up=3, down=2``) is still a *first* cousin.
        """
        if self.kind != "cousin":
            return 0
        return min(self.up, self.down) - 1

    @property
    def removed(self) -> int:
        """Generations of difference between the two, for cousins.

        ``0`` for cousins of the same generation, ``1`` for "once
        removed", and so on. ``0`` for every other kind, where the
        generation difference is already implied by the name.
        """
        if self.kind != "cousin":
            return 0
        return abs(self.up - self.down)

    @property
    def generation_gap(self) -> int:
        """How many generations above the second person the first stands.

        Positive when the second person is the elder (a grandparent is
        ``2``), negative when they are younger (a grandchild is ``-2``),
        zero between people of the same generation.
        """
        return self.up - self.down


def relationship(
    first: Individual,
    second: Individual,
    *,
    pedigree: Collection[str] | None = None,
) -> Relationship | None:
    """Works out how ``second`` is related to ``first`` by blood.

    Finds the nearest ancestor the two share and measures the distance
    down to each of them. Where several shared ancestors are equally
    near — a couple always are — the one giving the closest relationship
    wins, so people who are both siblings and (through a marriage
    upstream) cousins come back as siblings, the nearer truth.

    Args:
        first: The person the relationship is read from ("X is my ...").
        second: The person it is read to.
        pedigree: Which ``PEDI`` linkage types count, e.g.
            ``{"birth"}`` to ignore adoptive and foster links. ``None``
            (the default) follows every link, since an adoptive father
            is a father in every sense but the genetic one.

    Returns:
        The relationship, or ``None`` when the two share no recorded
        ancestor at all. Relations by marriage are not blood relations
        and come back ``None`` — a spouse, an in-law and a stranger are
        alike in having no place in this scheme.
    """
    shared = most_recent_common_ancestors(first, second, pedigree=pedigree)
    if not shared:
        return None

    first_distances = _generations_up(first, pedigree)
    second_distances = _generations_up(second, pedigree)

    best: tuple[int, int] | None = None
    for ancestor in shared:
        up = first_distances.get(ancestor.xref_id)
        down = second_distances.get(ancestor.xref_id)
        if up is None or down is None:
            continue
        if best is None or _closeness(up, down) < _closeness(*best):
            best = (up, down)
    if best is None:
        return None

    up, down = best
    return Relationship(_classify(up, down), up, down)


def _closeness(up: int, down: int) -> tuple[int, int]:
    """Sort key picking the nearest relationship: fewest steps, then evenest.

    Total distance first, so a sibling beats a cousin. The generation
    difference breaks ties, so a first cousin (2, 2) is reported ahead of
    an equally distant great-uncle (3, 1) — the reading a person expects.
    """
    return up + down, abs(up - down)


def _classify(up: int, down: int) -> Kind:
    """Names the shape of an ``(up, down)`` pair."""
    if up == 0 and down == 0:
        return "self"
    if down == 0:
        return "ancestor"
    if up == 0:
        return "descendant"
    if up == 1 and down == 1:
        return "sibling"
    if up == 1:
        return "nibling"
    if down == 1:
        return "avuncular"
    return "cousin"


def _generations_up(person: Individual, pedigree: Collection[str] | None) -> dict[str, int]:
    """How many generations up each of ``person``'s ancestors stands.

    Walks one generation at a time through ``direct_ancestors``, so the
    counting stays on the library's single ancestor walk. Under pedigree
    collapse an ancestor reachable by two routes of different lengths is
    recorded at the shorter one, which is what makes the nearest
    relationship the one reported.

    Args:
        person: The person to measure from; they are at distance ``0``.
        pedigree: Which ``PEDI`` linkage types to follow.

    Returns:
        Xref id to number of generations.
    """
    distances: dict[str, int] = {}
    generation = 0
    seen_count = 0
    while True:
        reached = direct_ancestors(person, generation, pedigree=pedigree)
        if len(reached) == seen_count:
            return distances
        for ancestor in reached:
            distances.setdefault(ancestor.xref_id, generation)
        seen_count = len(reached)
        generation += 1
