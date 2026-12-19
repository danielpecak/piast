"""Connected components of the family graph, with optional cuts.

Cutting a tree in two is this module's reason to exist: remove a person,
a family, or a single person-family tie, ask which islands are left, and
hand each island to ``piast.analysis.extract.extract`` to get a
standalone GEDCOM file per branch.

The walk itself lives in ``piast.analysis.graph.FamilyGraph``, which this
function builds and delegates to. The traversal is *undirected* — an
in-law is on the same island as you even though they are neither your
ancestor nor your descendant — so it cannot go through
``Individual.ancestors()``/``.descendants()``, the choke point for the two
directional walks; ``FamilyGraph`` is the choke point for this one.
"""

from __future__ import annotations

from collections.abc import Iterable

from piast.analysis.graph import FamilyGraph
from piast.analysis.sets import IndividualSet
from piast.model.document import GedcomDocument
from piast.model.family import Family
from piast.model.individual import Individual


def connected_components(
    document: GedcomDocument,
    *,
    exclude_individuals: Iterable[Individual] = (),
    exclude_families: Iterable[Family] = (),
    exclude_links: Iterable[tuple[Individual, Family]] = (),
) -> list[IndividualSet]:
    """Groups the document's individuals into connected islands.

    Two people are in the same component when a chain of family ties of
    any kind (parent, child, spouse, sibling) runs between them. Every
    real-world GEDCOM has more than one island: the branch someone
    imported and never linked up, the unattached witness, and so on.

    The three ``exclude_`` arguments are what turn this into a knife.
    Excluding an individual, a family, or a single person-family link
    removes it from the graph *before* the components are computed, so
    the caller can ask "what falls apart if this tie goes?" — the
    natural companion to ``piast.analysis.cuts``, which finds the ties
    worth asking about.

    Builds a ``FamilyGraph`` per call; hold one yourself and use
    ``FamilyGraph.components`` directly when asking repeatedly.

    Args:
        document: The document whose individuals are grouped.
        exclude_individuals: People to cut out entirely. They appear in
            no component at all — cutting a person out is not the same
            as isolating them.
        exclude_families: Families to ignore. Their members stay in the
            graph; only the relationships that ran through the family
            disappear.
        exclude_links: Single ``(individual, family)`` ties to ignore,
            for cutting one person loose from one family while leaving
            both, and the family's other members, connected. The cut is
            symmetric: the individual cannot reach the family, and the
            family's other members cannot reach the individual.

    Returns:
        One ``IndividualSet`` per component, ordered by the document
        position of the member each was discovered from; within a
        component, members are in breadth-first discovery order. Sort by
        ``len`` for the "biggest island first" view. Individuals that
        were excluded appear in no component; every other individual
        appears in exactly one.
    """
    return FamilyGraph(document).components(
        exclude_individuals=exclude_individuals,
        exclude_families=exclude_families,
        exclude_links=exclude_links,
    )
