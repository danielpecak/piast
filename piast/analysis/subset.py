"""Named selections of people: the pedigree and the hourglass.

Both functions here are thin compositions over ``Individual.ancestors()``
and ``Individual.descendants()`` — deliberately, since those two methods
are the library's only family-graph choke point. What they add is the
shape genealogists actually ask for: a selection that *includes the root*
(you want yourself in your own pedigree file) and that supports set
algebra, so it can be handed straight to
``piast.analysis.extract.extract``.
"""

from __future__ import annotations

from collections.abc import Collection

from piast.analysis.sets import IndividualSet
from piast.model.individual import Individual


def direct_ancestors(
    root: Individual,
    generations: int | None = None,
    *,
    pedigree: Collection[str] | None = None,
    include_root: bool = True,
) -> IndividualSet:
    """Selects ``root`` and their direct ancestors — nobody else.

    The pedigree view: parents, grandparents, great-grandparents and so
    on, with siblings, cousins, spouses and descendants left out. Pair it
    with ``extract`` to write a pedigree-only GEDCOM file.

    Args:
        root: The person the pedigree is anchored on (the proband).
        generations: Maximum number of steps to walk upward (``1`` =
            parents only). ``0`` selects nobody above ``root``. ``None``
            (the default) walks the full ancestry.
        pedigree: Which ``PEDI`` linkage types to walk through, e.g.
            ``{"birth"}`` for the blood line only; ``None`` (the default)
            follows adoptive and foster links too. See
            ``Individual.ancestors``.
        include_root: Whether ``root`` is part of the selection. ``True``
            by default, because the usual next step is writing the result
            out as a file about ``root``.

    Returns:
        ``root`` (when included) followed by their ancestors in BFS order
        — closest generation first, each person once.

    Raises:
        ValueError: If ``generations`` is negative.
    """
    selected = IndividualSet([root]) if include_root else IndividualSet()
    return selected | root.ancestors(generations, pedigree=pedigree)


def hourglass(
    root: Individual,
    *,
    ancestor_generations: int | None = None,
    descendant_generations: int | None = None,
    pedigree: Collection[str] | None = None,
    include_root: bool = True,
) -> IndividualSet:
    """Selects ``root``'s two cones: every ancestor and every descendant.

    The hourglass chart, named for its shape — ancestry fanning out
    above, descent fanning out below, ``root`` at the waist. Note what is
    *not* in it: the spouses who made the descendants possible are
    neither ancestors nor descendants of ``root``, so they are left out;
    add them explicitly (``result | some_person.families_as_spouse``
    members) if a chart needs them.

    Args:
        root: The person at the waist of the hourglass.
        ancestor_generations: Maximum number of steps upward, or ``None``
            (the default) for the full ancestry.
        descendant_generations: Maximum number of steps downward, or
            ``None`` (the default) for the full descent.
        pedigree: Which ``PEDI`` linkage types to walk through, applied
            to both cones; ``None`` (the default) follows every link.
        include_root: Whether ``root`` is part of the selection
            (``True`` by default).

    Returns:
        ``root`` (when included), then the ancestors in BFS order, then
        the descendants in BFS order. Anyone who is both — which corrupt,
        cyclic data can produce — appears once, at their ancestor
        position.

    Raises:
        ValueError: If either generation limit is negative.
    """
    selected = IndividualSet([root]) if include_root else IndividualSet()
    selected = selected | root.ancestors(ancestor_generations, pedigree=pedigree)
    return selected | root.descendants(descendant_generations, pedigree=pedigree)
