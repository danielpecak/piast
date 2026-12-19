"""How full a pedigree is, and how much of it folds back on itself.

Two measures, both read off the Ahnentafel table, and kept apart on
purpose because conflating them is the classic mistake:

- **completeness** — of the 2^n ancestor slots at generation *n*, how many
  are filled? This answers "how far has the research got", and its
  denominator is what the pedigree *could* hold, not what was found.
- **collapse** (implex) — of the slots that *are* filled, how many hold a
  different person? This answers "how intermarried is this family", and
  its denominator is what was found.

Sharing a denominator would smear the two together: a tree that is half
researched and a tree in which half the ancestors are the same handful of
people would score alike, though nothing about them is alike. Keeping the
denominators separate makes each ratio mean one thing.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass

from piast.analysis.numbering import ahnentafel
from piast.model.individual import Individual


@dataclass(frozen=True, slots=True)
class GenerationCompleteness:
    """One generation's worth of the pedigree-completeness table.

    Attributes:
        generation: Steps above the proband: ``0`` is the proband, ``1``
            the parents, ``2`` the grandparents.
        known: Ancestor slots filled at this generation. Slots, not
            people — a man standing in two of them counts twice, because
            two positions are accounted for.
        possible: ``2 ** generation``: how many slots the generation has.
        distinct: How many different people fill those ``known`` slots.
            Lower than ``known`` exactly when the lines intermarried.
    """

    generation: int
    known: int
    possible: int
    distinct: int

    @property
    def ratio(self) -> float:
        """``known / possible``, the fraction of this generation recovered.

        Sinks to ``0.0`` rather than raising on a preposterously deep
        pedigree, where ``possible`` outgrows every float.
        """
        return self.known / self.possible


@dataclass(frozen=True, slots=True)
class PedigreeCollapse:
    """How much a pedigree folds back on itself.

    Attributes:
        slots: Ancestor slots filled anywhere in the table.
        distinct: How many different people fill them.
        repeated: Each person holding more than one slot, with the
            numbers they hold, ordered by their first number. This is the
            evidence behind the index — usually a cousin marriage, and
            worth reading person by person rather than as a statistic.
    """

    slots: int
    distinct: int
    repeated: list[tuple[Individual, list[int]]]

    @property
    def index(self) -> float:
        """The fraction of filled slots that duplicate somebody already there.

        ``0.0`` when every slot holds a different person; approaches
        ``1.0`` as a few ancestors fill an ever larger pedigree. Unknown
        ancestors do not enter into it — they are ``completeness``'s
        business, and mixing them in is what makes published implex
        figures incomparable.
        """
        return 1 - self.distinct / self.slots if self.slots else 0.0


def pedigree_completeness(
    root: Individual,
    generations: int | None = None,
    *,
    pedigree: Collection[str] | None = None,
) -> list[GenerationCompleteness]:
    """Measures how much of each ancestral generation is known.

    Args:
        root: The proband whose pedigree is measured.
        generations: Maximum number of steps to walk upward, or ``None``
            (the default) for the whole pedigree.
        pedigree: Which ``PEDI`` linkage types to follow, e.g.
            ``{"birth"}`` for the blood line only. See
            ``piast.analysis.numbering.ahnentafel``.

    Returns:
        One row per generation, from the proband outward, stopping at the
        deepest generation that holds anybody. Generations beyond that
        are omitted rather than reported as empty: the table ends where
        the research does.
    """
    table = ahnentafel(root, generations, pedigree=pedigree)
    by_generation: dict[int, list[Individual]] = {}
    for number, person in table.items():
        by_generation.setdefault(_generation_of(number), []).append(person)

    return [
        GenerationCompleteness(
            generation=generation,
            known=len(people),
            possible=2**generation,
            distinct=len({person.xref_id for person in people}),
        )
        for generation, people in sorted(by_generation.items())
    ]


def pedigree_collapse(
    root: Individual,
    generations: int | None = None,
    *,
    pedigree: Collection[str] | None = None,
) -> PedigreeCollapse:
    """Measures how far the pedigree folds back on itself.

    Args:
        root: The proband whose pedigree is measured.
        generations: Maximum number of steps to walk upward, or ``None``
            (the default) for the whole pedigree. Note that this bounds
            the answer as well as the walk: intermarriage further back
            than the limit is not counted, which is the honest figure for
            the pedigree actually examined.
        pedigree: Which ``PEDI`` linkage types to follow. See
            ``piast.analysis.numbering.ahnentafel``.

    Returns:
        The slot and person counts, and every person holding more than
        one slot.
    """
    table = ahnentafel(root, generations, pedigree=pedigree)

    held: dict[str, list[int]] = {}
    people: dict[str, Individual] = {}
    for number, person in table.items():
        held.setdefault(person.xref_id, []).append(number)
        people[person.xref_id] = person

    repeated = [
        (people[xref_id], numbers) for xref_id, numbers in held.items() if len(numbers) > 1
    ]
    repeated.sort(key=lambda entry: entry[1][0])
    return PedigreeCollapse(slots=len(table), distinct=len(held), repeated=repeated)


def _generation_of(number: int) -> int:
    """How far above the proband an Ahnentafel number sits.

    Generation *n* owns the numbers ``2**n`` to ``2**(n+1) - 1``, so the
    generation is the position of the number's highest set bit: 1 -> 0,
    2 and 3 -> 1, 4 through 7 -> 2.
    """
    return number.bit_length() - 1
