"""Where a family tree is held together by a single tie.

Answers "what breaks the connection between these branches?" — the
question behind splitting a file in two, and behind judging how solid a
documented link really is. A tree joined by one bridge is one bad
inference away from being two unrelated trees.

Three things can be that single point of failure, and all three come from
the same depth-first search (Tarjan's, O(V+E)) over
``piast.analysis.graph.FamilyGraph``:

- a **bridge** — one person's tie to one family, whose removal splits the
  graph. Reported as the ``(individual, family)`` pair that
  ``connected_components(exclude_links=...)`` takes;
- a **cut individual** — a person whose removal splits the graph;
- a **cut family** — a family record whose removal does, which is just as
  real: a marriage joining two otherwise unrelated lines is exactly that.

Endogamy is what makes the answers interesting. In a village where
everyone is related twice over, most ties are redundant and nothing is a
bridge; in an imported branch attached by a single guessed marriage,
almost everything is.
"""

from __future__ import annotations

from piast.analysis.graph import FamilyGraph
from piast.analysis.sets import IndividualSet
from piast.model.document import GedcomDocument
from piast.model.family import Family
from piast.model.individual import Individual


def bridges(document: GedcomDocument) -> list[tuple[Individual, Family]]:
    """Finds the person-family ties whose removal splits the graph.

    Every edge in the family graph joins a person to a family, so a
    bridge is always such a pair — and comes back in the order
    ``connected_components(exclude_links=...)`` expects, so the two
    compose directly::

        for individual, family in bridges(doc):
            parts = connected_components(doc, exclude_links=[(individual, family)])

    Args:
        document: The document to search.

    Returns:
        Each bridging ``(individual, family)`` pair, in discovery order.
        Empty when every tie is redundant.
    """
    return FamilyGraph(document).bridges()


def cut_individuals(document: GedcomDocument) -> IndividualSet:
    """Finds the people whose removal splits the graph.

    The person through whom a whole branch hangs on — an only child
    linking their parents' line to their own descendants, or the one
    documented member joining an imported branch.

    Args:
        document: The document to search.

    Returns:
        The cut individuals, in document order. A person who is their own
        island is not one: removing them takes an island away rather than
        splitting one.
    """
    return FamilyGraph(document).cut_individuals()


def cut_families(document: GedcomDocument) -> list[Family]:
    """Finds the family records whose removal splits the graph.

    Args:
        document: The document to search.

    Returns:
        The cut families, in document order.
    """
    return FamilyGraph(document).cut_families()
