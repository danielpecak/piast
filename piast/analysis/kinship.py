"""Shared ancestry: who two people descend from, how much, and where.

Two kinds of question live here. *Who* two people descend from —
``common_ancestors`` and ``most_recent_common_ancestors`` — is a set
operation on ``Individual.ancestors()``, which keeps it on the library's
one directional walk rather than introducing a second. Under pedigree
collapse the answer is genuinely a *set* rather than a single person, so
that is what comes back.

*How much* they share — ``kinship_coefficient``,
``relationship_coefficient``, ``inbreeding_coefficient`` — is the
population-genetics side, and a different computation entirely: it has
to account for **every** path between two people rather than the
shortest, since double first cousins are twice as related as ordinary
ones by virtue of a second, equally long route. The recursive kinship
identity used here does that by construction.

All three coefficients follow **birth links only** by default. Adoption
transfers no alleles, so counting an adoptive parent would not be a
different convention but a wrong number; pass ``pedigree=None`` to walk
every link anyway.
"""

from __future__ import annotations

import math
from collections.abc import Collection

from piast.analysis.sets import IndividualSet
from piast.analysis.subset import direct_ancestors
from piast.model.family import Family
from piast.model.individual import Individual

_BIRTH_ONLY: tuple[str, ...] = ("birth",)
"""The default lineage filter for the genetic coefficients.

Not the library's usual "follow every link" default, and deliberately so
— see this module's docstring.
"""


def common_ancestors(
    first: Individual,
    second: Individual,
    generations: int | None = None,
    *,
    pedigree: Collection[str] | None = None,
) -> IndividualSet:
    """Everyone both people descend from.

    Each person counts as one of their own ancestors here — the
    convention that makes the shared ancestry of a parent and their child
    come out as the parent, rather than skipping a generation to the
    grandparent. It follows that ``common_ancestors(x, x)`` is ``x``'s
    own ancestry including ``x``.

    Args:
        first: One of the two people.
        second: The other.
        generations: Maximum number of generations to walk up from each
            of them, or ``None`` (the default) for the full ancestry.
        pedigree: Which ``PEDI`` linkage types to walk through, e.g.
            ``{"birth"}`` to ignore adoptive and foster links; ``None``
            (the default) follows every link. See
            ``Individual.ancestors``.

    Returns:
        The shared ancestors, in ``first``'s breadth-first order —
        closest generation first. Empty when the two are unrelated.
    """
    return direct_ancestors(first, generations, pedigree=pedigree) & direct_ancestors(
        second, generations, pedigree=pedigree
    )


def most_recent_common_ancestors(
    first: Individual,
    second: Individual,
    generations: int | None = None,
    *,
    pedigree: Collection[str] | None = None,
) -> IndividualSet:
    """The closest shared ancestors — where the two lines actually meet.

    A common ancestor is *most recent* when none of their children is
    also a common ancestor: if a child of theirs were, the meeting point
    would be that child, one generation nearer. Checking the children
    alone is enough, and stays cheap — a grandchild can only be a common
    ancestor if the child in between is one too, since it lies on both
    descent paths.

    Expect more than one answer more often than not: a married couple are
    equally recent common ancestors of everyone below them, and pedigree
    collapse can add lines that meet at unrelated points.

    Args:
        first: One of the two people.
        second: The other.
        generations: Maximum number of generations to walk up from each
            of them, or ``None`` (the default) for the full ancestry.
        pedigree: Which ``PEDI`` linkage types to walk through, as in
            ``common_ancestors``.

    Returns:
        The most recent common ancestors, in ``first``'s breadth-first
        order. Empty when the two are unrelated.
    """
    shared = common_ancestors(first, second, generations, pedigree=pedigree)
    return IndividualSet(
        candidate
        for candidate in shared
        if not any(child in shared for child in _children_of(candidate, pedigree))
    )


def _children_of(person: Individual, pedigree: Collection[str] | None) -> list[Individual]:
    """The person's children, one generation down, honouring ``pedigree``."""
    return person.descendants(1, pedigree=pedigree)


def kinship_coefficient(
    first: Individual,
    second: Individual,
    *,
    pedigree: Collection[str] | None = _BIRTH_ONLY,
) -> float:
    """The kinship coefficient φ: the chance two alleles are shared by descent.

    Formally, the probability that an allele drawn at random from
    ``first`` and one drawn at random from ``second``, at the same locus,
    are identical by descent. ``1/4`` for a parent and child or for full
    siblings, ``1/8`` for half siblings or a grandparent, ``1/16`` for
    first cousins, ``0`` for spouses (marriage moves no genes).

    Computed from the standard recursion rather than by enumerating
    paths::

        φ(x, x) = (1 + F(x)) / 2
        φ(a, b) = (φ(father(a), b) + φ(mother(a), b)) / 2

    where ``a`` is whichever of the two is not an ancestor of the other.
    Every route between the two is therefore counted, including the
    second one that makes double first cousins twice as related as
    ordinary first cousins, and inbred ancestors are counted at their
    true weight.

    Only the **first** ``FAMC`` that passes ``pedigree`` is taken as
    somebody's parentage: everyone has exactly two biological parents,
    and a second birth family in the data is a contradiction, not a
    third parent.

    The recursion costs one stack frame per generation, so it holds to
    roughly 900 generations — an order of magnitude past the deepest
    pedigree ever documented, but not unbounded. Generation depths and
    the ancestor walks around it are iterative and have no such limit.

    Args:
        first: One of the two people.
        second: The other. May be the same person, which gives
            ``(1 + F) / 2``.
        pedigree: Which ``PEDI`` linkage types count as descent —
            ``("birth",)`` by default, see this module's docstring.

    Returns:
        A probability between ``0`` and ``1``. ``0`` when the two share
        no recorded ancestor, which is a statement about the file, not
        about the people.
    """
    return _Relatedness(pedigree).kinship(first, second)


def inbreeding_coefficient(
    person: Individual, *, pedigree: Collection[str] | None = _BIRTH_ONLY
) -> float:
    """Wright's inbreeding coefficient F: how related this person's parents are.

    Identically, the probability that the two alleles at a locus are
    identical by descent — ``F(x) = φ(father(x), mother(x))``. ``1/4``
    for the child of full siblings, ``1/8`` for the child of half
    siblings, ``1/16`` for the child of first cousins.

    Args:
        person: The individual to measure.
        pedigree: Which ``PEDI`` linkage types count as descent.

    Returns:
        A probability between ``0`` and ``1``. ``0`` when either parent
        is unrecorded — an absence of evidence, not evidence of
        outbreeding.
    """
    return _Relatedness(pedigree).inbreeding(person)


def relationship_coefficient(
    first: Individual,
    second: Individual,
    *,
    pedigree: Collection[str] | None = _BIRTH_ONLY,
) -> float:
    """The coefficient of relationship r — the familiar "share of genes".

    ``r = 2φ / sqrt((1 + F_first)(1 + F_second))``: ``1/2`` between a
    parent and child or between full siblings, ``1/4`` for half siblings
    or a grandparent, ``1/8`` for first cousins, ``1`` for a person with
    themselves. The correction by each person's own inbreeding is what
    keeps it a proper correlation rather than simply twice ``φ``.

    Args:
        first: One of the two people.
        second: The other.
        pedigree: Which ``PEDI`` linkage types count as descent.

    Returns:
        Normally between ``0`` and ``1``.
    """
    calculator = _Relatedness(pedigree)
    numerator = 2 * calculator.kinship(first, second)
    scale = (1 + calculator.inbreeding(first)) * (1 + calculator.inbreeding(second))
    return numerator / math.sqrt(scale)


class _Relatedness:
    """One relatedness computation, with the memos it needs.

    Kept as an object rather than a pile of functions because the two
    memo tables (kinship values, generation depths) are shared across
    every recursive step of a single query and worthless afterwards.
    """

    def __init__(self, pedigree: Collection[str] | None) -> None:
        self._pedigree = pedigree
        self._kinship: dict[tuple[str, str], float] = {}
        self._depth: dict[str, int] = {}
        self._parents: dict[str, tuple[Individual | None, Individual | None]] = {}

    def kinship(self, first: Individual, second: Individual) -> float:
        """φ(first, second), memoized over the whole query."""
        key = (
            (first.xref_id, second.xref_id)
            if first.xref_id <= second.xref_id
            else (second.xref_id, first.xref_id)
        )
        cached = self._kinship.get(key)
        if cached is not None:
            return cached

        if first.xref_id == second.xref_id:
            value = (1 + self.inbreeding(first)) / 2
        else:
            # Recurse on whoever is further from the founders: an
            # ancestor always sits at a strictly smaller depth, so this
            # both picks the right one and guarantees the recursion ends.
            younger, older = first, second
            if self._generation(younger) < self._generation(older):
                younger, older = older, younger
            value = 0.0
            for parent in self._parents_of(younger):
                if parent is None:
                    continue
                if self._generation(parent) >= self._generation(younger):
                    continue  # only reachable through a cycle in corrupt data
                value += self.kinship(parent, older) / 2
        self._kinship[key] = value
        return value

    def inbreeding(self, person: Individual) -> float:
        """F(person) = φ between their two parents."""
        father, mother = self._parents_of(person)
        if father is None or mother is None:
            return 0.0
        return self.kinship(father, mother)

    def _parents_of(self, person: Individual) -> tuple[Individual | None, Individual | None]:
        """The husband and wife of the first family ``person`` is a child in."""
        cached = self._parents.get(person.xref_id)
        if cached is not None:
            return cached
        parents: tuple[Individual | None, Individual | None] = (None, None)
        for family in person.families_as_child:
            if self._descends_through(person, family):
                parents = (family.husband, family.wife)
                break
        self._parents[person.xref_id] = parents
        return parents

    def _descends_through(self, person: Individual, family: Family) -> bool:
        """Whether ``person``'s link to ``family`` counts as descent."""
        if self._pedigree is None:
            return True
        linkage = person.pedigree(family)
        return linkage is not None and linkage.casefold() in {
            value.casefold() for value in self._pedigree
        }

    def _generation(self, person: Individual) -> int:
        """How far below the earliest known ancestor this person sits.

        Iterative rather than recursive so that a deep lineage cannot
        exhaust the stack, and cycle-safe: a person reachable from
        themselves gets whatever depth the acyclic part of their
        ancestry supports, which is enough to keep ``kinship`` finite.
        """
        cached = self._depth.get(person.xref_id)
        if cached is not None:
            return cached

        stack = [(person, False)]
        in_progress: set[str] = set()
        while stack:
            current, children_done = stack.pop()
            if current.xref_id in self._depth:
                continue
            parents = [p for p in self._parents_of(current) if p is not None]
            if children_done:
                known = [self._depth[p.xref_id] for p in parents if p.xref_id in self._depth]
                self._depth[current.xref_id] = 1 + max(known) if known else 0
                in_progress.discard(current.xref_id)
                continue
            in_progress.add(current.xref_id)
            stack.append((current, True))
            for parent in parents:
                if parent.xref_id not in self._depth and parent.xref_id not in in_progress:
                    stack.append((parent, False))
        return self._depth[person.xref_id]
