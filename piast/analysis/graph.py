"""The family graph, built once: navigation, components, and cut points.

A GEDCOM file is a bipartite graph — people on one side, families on the
other, every edge a person's membership of a family as either a spouse or
a child. Practically every whole-document question is a graph question on
that structure: how two people are connected, which relatives form an
island, whose removal breaks the tree in two.

This class builds that structure **once**, on integer indices, and every
algorithm here runs on it. The alternative — each function walking
``FAMS``/``FAMC`` its own way — is how a codebase ends up with five
subtly different notions of "related", so the walk lives here and nowhere
else.

Two views of the same edges are used, because the questions differ:

- *person to person*, where a step from one person to another carries the
  family it went through and what it means (``parent``, ``child``,
  ``spouse``, ``sibling``) — this is what paths and components need;
- *the bipartite graph itself*, where families are nodes too — this is
  what the cut-point search needs, since a family can be the single point
  holding two branches together just as a person can.

The directional walks ``Individual.ancestors()``/``.descendants()`` stay
where they are: they answer a different question (lineage, not
connection) and remain the choke point for it.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Literal

from piast.analysis.sets import IndividualSet
from piast.model.document import GedcomDocument
from piast.model.family import Family
from piast.model.individual import Individual

Relation = Literal["parent", "child", "spouse", "sibling"]
"""What one step from one person to another means.

Read from the arriving person's side: a ``"parent"`` step arrives at a
parent of the person it started from.
"""

_ASCENDING = 0
_DESCENDING = 1
"""Phases of a blood-relation walk (see ``_next_phase``).

Consanguinity is not a property of single steps but of the *shape* of the
whole path: blood relatives share an ancestor, so the walk goes up and
then down, and never up again. Tracking that takes one bit of state per
visited person.
"""


@dataclass(slots=True)
class _Frame:
    """One node of the hand-rolled depth-first stack in ``_cut_points_and_bridges``.

    Attributes:
        node: The node being explored.
        parent: The node it was reached from, ``-1`` for a search root.
        neighbours: What is left to visit from ``node``.
    """

    node: int
    parent: int
    neighbours: Iterator[int]


def _same_prefix(path: list[Step], prefix: list[Step]) -> bool:
    """Whether ``path`` starts with exactly the steps in ``prefix``."""
    return len(path) >= len(prefix) and path[: len(prefix)] == prefix


def _walk_back(
    end_node: int, start_node: int, came_from: dict[int, tuple[int, int]]
) -> list[tuple[int, int, int]]:
    """Reads a breadth-first predecessor map back into ordered hops.

    Args:
        end_node: The person the search reached.
        start_node: The person it started from.
        came_from: Person node to the ``(previous person, family)`` it
            was reached through.

    Returns:
        ``(from person, family, to person)`` hops, in walking order.
    """
    hops: list[tuple[int, int, int]] = []
    current = end_node
    while current != start_node:
        previous, family_node = came_from[current]
        hops.append((previous, family_node, current))
        current = previous
    hops.reverse()
    return hops


def _relation_of(from_spouse: bool, to_spouse: bool) -> Relation:
    """Names a step from the two people's roles in the family it crosses.

    Spouse to spouse is a marriage; spouse to child is a child of yours;
    child to spouse is a parent of yours; child to child makes the two of
    you siblings.
    """
    if from_spouse:
        return "spouse" if to_spouse else "child"
    return "parent" if to_spouse else "sibling"


@dataclass(frozen=True, slots=True)
class Step:
    """One move from a person to a relative of theirs.

    A path is a list of these. Each step names both what the move means
    and the family record it goes through, because the same two people
    can be related more than one way (village endogamy: siblings who also
    married) and "which family" is what makes the answer checkable
    against the file.

    Attributes:
        relation: What the arriving person is to the person stepped from
            — ``"parent"``, ``"child"``, ``"spouse"`` or ``"sibling"``.
        person: The person arrived at.
        family: The family record the step went through.
    """

    relation: Relation
    person: Individual
    family: Family


class FamilyGraph:
    """The person-family graph of one document, indexed for repeated queries.

    Build it once and ask it many questions; building is O(people +
    memberships), every query below is linear at worst. It is a snapshot:
    records added to the document afterwards are not in it.

    Individuals and families are held as integer node ids internally —
    people are ``0 .. person_count - 1``, families follow — so the walks
    never touch a dict of objects in their inner loop.
    """

    def __init__(self, document: GedcomDocument) -> None:
        """Builds the graph from ``document``'s individuals and families.

        Args:
            document: The document to index. Pointers that do not resolve
                (a ``FAMS`` naming a family that is not in the file, a
                ``CHIL`` pointing at a ``SOUR``) create no edge — a
                dangling pointer relates nobody to anybody.
        """
        self._individuals = document.individuals
        self._families = document.families
        self._person_count = len(self._individuals)

        self._node_of_person = {
            person.xref_id: index for index, person in enumerate(self._individuals)
        }
        self._node_of_family = {
            family.xref_id: self._person_count + index
            for index, family in enumerate(self._families)
        }

        node_count = self._person_count + len(self._families)
        self._adjacency: list[list[int]] = [[] for _ in range(node_count)]
        self._spouse_edges: list[set[int]] = [set() for _ in range(node_count)]
        self._cuts_cache: tuple[set[int], list[tuple[int, int]]] | None = None

        for family in self._families:
            family_node = self._node_of_family[family.xref_id]
            spouses = [family.husband, family.wife]
            linked: set[int] = set()
            for member, is_spouse in (
                *((spouse, True) for spouse in spouses if spouse is not None),
                *((child, False) for child in family.children),
            ):
                person_node = self._node_of_person.get(member.xref_id)
                if person_node is None:
                    continue
                # One tie per person and family, however many times the
                # record names them: corrupt data listing the same child
                # twice, or a person as both spouse and child, describes
                # one membership. Keeping the graph simple also means
                # cutting that tie means the same thing here as it does
                # to ``components(exclude_links=...)``.
                if person_node not in linked:
                    linked.add(person_node)
                    self._adjacency[person_node].append(family_node)
                    self._adjacency[family_node].append(person_node)
                if is_spouse:
                    self._spouse_edges[person_node].add(family_node)
                    self._spouse_edges[family_node].add(person_node)

    def shortest_path(
        self, start: Individual, end: Individual, *, blood_only: bool = False
    ) -> list[Step] | None:
        """Finds the shortest chain of relationships from ``start`` to ``end``.

        Breadth-first, so the result is a shortest path — there may be
        several of equal length, and which one comes back is not
        specified beyond that. The path is returned as relationship
        *steps* rather than a bare list of people, since it is the step
        types that let a caller say "second cousin" instead of "four
        records away".

        Args:
            start: The person the path starts from.
            end: The person to reach.
            blood_only: Whether to answer with consanguinity only
                (``pokrewieństwo``) instead of any connection
                (``powinowactwo`` included). ``False`` by default, since
                "how are we connected" usually admits in-laws.

                Note that this is *not* the same as banning the
                spouse-to-spouse step, which is the obvious
                implementation and a wrong one: with only that ban, a
                man still reaches his wife by stepping down to their son
                and back up to the son's mother. Blood relatives are
                people who share an ancestor, which is a property of the
                path's shape — it must go up, then down, and never up
                again. That is what this flag enforces, so a half-sibling
                stays reachable while a spouse, a step-sibling and a
                co-parent do not.

        Returns:
            The steps to walk, in order; an empty list when ``start`` and
            ``end`` are the same person; ``None`` when no chain of
            relationships connects them at all.

        Raises:
            ValueError: If either person is not a record of the document
                this graph was built from.
        """
        start_node = self._person_node(start)
        end_node = self._person_node(end)
        if start_node == end_node:
            return []

        # Breadth-first over *people*, expanding person -> family ->
        # person in one move: a family may be entered and left several
        # ways, so it is the people that carry the visited-set. Under
        # blood_only a person can be worth visiting twice, once on the
        # way up and once on the way down, so the phase is part of the
        # state; without it the phase never changes and the state space
        # collapses back to one entry per person.
        State = tuple[int, int]
        start_state: State = (start_node, _ASCENDING)
        came_from: dict[State, tuple[State, int]] = {}
        queue: deque[State] = deque([start_state])
        seen = {start_state}
        while queue:
            current, phase = queue.popleft()
            for relative, family_node, relation in self._relatives_of(current):
                next_phase = self._next_phase(relation, phase, blood_only)
                if next_phase is None:
                    continue
                state = (relative, next_phase)
                if state in seen:
                    continue
                seen.add(state)
                came_from[state] = ((current, phase), family_node)
                if relative == end_node:
                    return self._rebuild_path(start_state, state, came_from)
                queue.append(state)
        return None

    def degrees_of_separation(
        self, start: Individual, end: Individual, *, blood_only: bool = False
    ) -> int | None:
        """How many relationship steps lie between two people.

        Args:
            start: The person to measure from.
            end: The person to measure to.
            blood_only: As in ``shortest_path``.

        Returns:
            The length of the shortest path (``0`` for one person and
            themselves), or ``None`` if they are not connected.

        Raises:
            ValueError: If either person is not a record of this
                document.
        """
        path = self.shortest_path(start, end, blood_only=blood_only)
        return None if path is None else len(path)

    @staticmethod
    def _next_phase(relation: Relation, phase: int, blood_only: bool) -> int | None:
        """The walk's phase after taking ``relation``, or ``None`` to refuse it.

        Ascending, one may go up to a parent (still ascending) or turn
        around — a sibling or a child step starts the descent. Once
        descending, only further child steps keep the two people blood
        relatives: an upward step would mean meeting through a marriage
        rather than through an ancestor, and a sibling step downstream
        would cross into that sibling's *other* parent's line.
        """
        if not blood_only:
            return phase
        if relation == "spouse":
            return None
        if relation == "parent":
            return None if phase == _DESCENDING else _ASCENDING
        return _DESCENDING

    def k_shortest_paths(
        self, start: Individual, end: Individual, k: int, *, blood_only: bool = False
    ) -> list[list[Step]]:
        """The ``k`` shortest chains of relationships, shortest first.

        Yen's algorithm. Answers "show me a few different ways we are
        connected" — note *different*, not *independent*: two of these
        may differ by a single step and still be counted separately,
        because they are different routes through the file. For "how
        many connections would survive cutting the others", use
        ``edge_disjoint_paths``.

        Args:
            start: The person the paths start from.
            end: The person to reach.
            k: How many paths to return at most.
            blood_only: As in ``shortest_path``.

        Returns:
            Up to ``k`` distinct paths, ordered by length; fewer when
            fewer exist, and empty when the two are not connected.
            ``[[]]`` — one empty path — for a person and themselves.

        Raises:
            ValueError: If ``k`` is negative, or either person is not a
                record of this document.
        """
        if k < 0:
            raise ValueError("k must be a non-negative integer")
        if k == 0:
            return []
        first = self.shortest_path(start, end, blood_only=blood_only)
        if first is None:
            return []

        found = [first]
        candidates: list[tuple[int, list[Step]]] = []
        while len(found) < k:
            previous = found[-1]
            for spur_index in range(len(previous)):
                # Everything up to the spur stays fixed; the search then
                # has to leave it by a tie no already-found path with the
                # same start used, and without revisiting its own people.
                root = previous[:spur_index]
                spur_person = self._person_at(start, root)
                banned_links = {
                    self._link_after(start, path, spur_index)
                    for path in found
                    if _same_prefix(path, root)
                }
                banned_people = {self._person_node(start)}
                banned_people |= {self._person_node(step.person) for step in root}
                banned_people.discard(self._person_node(spur_person))

                spur = self._shortest_path_avoiding(
                    spur_person, end, blood_only, banned_people, banned_links
                )
                if spur is None:
                    continue
                candidate = root + spur
                if candidate not in found and all(candidate != c for _, c in candidates):
                    candidates.append((len(candidate), candidate))
            if not candidates:
                break
            candidates.sort(key=lambda item: item[0])
            found.append(candidates.pop(0)[1])
        return found

    def edge_disjoint_paths(
        self, start: Individual, end: Individual, *, blood_only: bool = False
    ) -> list[list[Step]]:
        """Connections between two people that share no person-family tie.

        The "how many *independent* ways are we related" question, and a
        far better measure of a link's strength than the number of paths:
        a hundred routes through one marriage are still one connection,
        and Menger's theorem says the count here equals the number of
        ties that would have to be cut to separate the two entirely.

        Found by unit-capacity max-flow (repeated breadth-first
        augmentation) over the bipartite graph, where each person-family
        tie may carry one path.

        Args:
            start: The person the paths start from.
            end: The person to reach.
            blood_only: As in ``shortest_path``.

        Returns:
            One path per independent connection, no two sharing a tie;
            empty when the two are not connected, and ``[[]]`` for a
            person and themselves. How the flow splits when several
            equally valid decompositions exist is not specified.
        """
        start_node = self._person_node(start)
        end_node = self._person_node(end)
        if start_node == end_node:
            return [[]]

        used_links: set[tuple[int, int]] = set()
        paths: list[list[Step]] = []
        while True:
            route = self._augmenting_route(start_node, end_node, blood_only, used_links)
            if route is None:
                return paths
            # A hop crosses two ties — into the family and out of it —
            # and each is either taken, or cancels flow already running
            # the other way. Cancelling is what lets an earlier choice be
            # undone, and is why the final count is the true maximum.
            for from_person, family_node, to_person in route:
                for tail, head in ((from_person, family_node), (family_node, to_person)):
                    if (head, tail) in used_links:
                        used_links.discard((head, tail))
                    else:
                        used_links.add((tail, head))
            paths = self._decompose(start_node, end_node, used_links)

    def components(
        self,
        *,
        exclude_individuals: Iterable[Individual] = (),
        exclude_families: Iterable[Family] = (),
        exclude_links: Iterable[tuple[Individual, Family]] = (),
    ) -> list[IndividualSet]:
        """Groups the document's individuals into connected islands.

        See ``piast.analysis.components.connected_components``, which is
        the documented entry point and delegates here.

        Args:
            exclude_individuals: People to cut out entirely.
            exclude_families: Families to ignore.
            exclude_links: Single ``(individual, family)`` ties to ignore.

        Returns:
            One ``IndividualSet`` per component, in document order of the
            member each was discovered from.
        """
        cut_people = {person.xref_id for person in exclude_individuals}
        cut_families = {family.xref_id for family in exclude_families}
        cut_links = {
            (self._node_of_person.get(person.xref_id), self._node_of_family.get(family.xref_id))
            for person, family in exclude_links
        }
        blocked_families = {
            self._node_of_family[xref] for xref in cut_families if xref in self._node_of_family
        }
        blocked_people = {
            self._node_of_person[xref] for xref in cut_people if xref in self._node_of_person
        }

        components: list[IndividualSet] = []
        seen: set[int] = set()
        for start_node in range(self._person_count):
            if start_node in blocked_people or start_node in seen:
                continue
            seen.add(start_node)
            members: list[Individual] = []
            queue: deque[int] = deque([start_node])
            while queue:
                current = queue.popleft()
                members.append(self._individuals[current])
                for relative, family_node, _ in self._relatives_of(current):
                    if (
                        relative in seen
                        or relative in blocked_people
                        or family_node in blocked_families
                        or (current, family_node) in cut_links
                        or (relative, family_node) in cut_links
                    ):
                        continue
                    seen.add(relative)
                    queue.append(relative)
            components.append(IndividualSet(members))
        return components

    def bridges(self) -> list[tuple[Individual, Family]]:
        """The person-family ties whose removal would split the graph.

        See ``piast.analysis.cuts.bridges``, the documented entry point.

        Returns:
            Each bridging ``(individual, family)`` pair, in discovery
            order.
        """
        found: list[tuple[Individual, Family]] = []
        for first, second in self._cut_points_and_bridges()[1]:
            person_node, family_node = (
                (first, second) if first < self._person_count else (second, first)
            )
            found.append(
                (
                    self._individuals[person_node],
                    self._families[family_node - self._person_count],
                )
            )
        return found

    def cut_individuals(self) -> IndividualSet:
        """The people whose removal would split the graph.

        See ``piast.analysis.cuts.cut_individuals``.

        Returns:
            The cut individuals, in document order.
        """
        cut_nodes = self._cut_points_and_bridges()[0]
        return IndividualSet(
            self._individuals[node] for node in sorted(cut_nodes) if node < self._person_count
        )

    def cut_families(self) -> list[Family]:
        """The family records whose removal would split the graph.

        See ``piast.analysis.cuts.cut_families``.

        Returns:
            The cut families, in document order.
        """
        cut_nodes = self._cut_points_and_bridges()[0]
        return [
            self._families[node - self._person_count]
            for node in sorted(cut_nodes)
            if node >= self._person_count
        ]

    def _cut_points_and_bridges(self) -> tuple[set[int], list[tuple[int, int]]]:
        """Runs Tarjan's search for articulation points and bridges.

        Iterative rather than recursive on purpose: a lineage recorded a
        few thousand generations deep — or a cycle in corrupt data — would
        otherwise hit Python's recursion limit and raise instead of
        answering.

        Computed on first use and kept: the graph is a snapshot of the
        document it was built from, so the answer cannot go stale.

        Returns:
            The node ids that are articulation points, and one
            ``(node, node)`` pair per bridge.
        """
        if self._cuts_cache is not None:
            return self._cuts_cache

        node_count = len(self._adjacency)
        discovered = [-1] * node_count
        low = [0] * node_count
        cut_nodes: set[int] = set()
        bridge_edges: list[tuple[int, int]] = []
        timer = 0

        for root in range(node_count):
            if discovered[root] != -1:
                continue
            discovered[root] = low[root] = timer
            timer += 1
            root_children = 0
            stack = [_Frame(root, -1, iter(self._adjacency[root]))]
            while stack:
                frame = stack[-1]
                neighbour = next(frame.neighbours, None)
                if neighbour is None:
                    stack.pop()
                    if stack:
                        parent_frame = stack[-1]
                        low[parent_frame.node] = min(low[parent_frame.node], low[frame.node])
                        if low[frame.node] > discovered[parent_frame.node]:
                            bridge_edges.append((parent_frame.node, frame.node))
                        if (
                            parent_frame.parent != -1
                            and low[frame.node] >= discovered[parent_frame.node]
                        ):
                            cut_nodes.add(parent_frame.node)
                    continue

                # The edge we arrived by is not a way back out. Skipping
                # it unconditionally is safe only because the graph is
                # simple — see the deduplication in __init__.
                if neighbour == frame.parent:
                    continue
                if discovered[neighbour] == -1:
                    if frame.node == root:
                        root_children += 1
                    discovered[neighbour] = low[neighbour] = timer
                    timer += 1
                    stack.append(_Frame(neighbour, frame.node, iter(self._adjacency[neighbour])))
                else:
                    low[frame.node] = min(low[frame.node], discovered[neighbour])

            if root_children > 1:
                cut_nodes.add(root)

        self._cuts_cache = (cut_nodes, bridge_edges)
        return self._cuts_cache

    def _person_at(self, start: Individual, root: list[Step]) -> Individual:
        """Where a path prefix ends: its last person, or ``start`` if empty."""
        return root[-1].person if root else start

    def _link_after(self, start: Individual, path: list[Step], index: int) -> tuple[int, int]:
        """The ``(person, family)`` tie ``path`` uses at position ``index``."""
        if index >= len(path):
            return (-1, -1)
        person = self._person_at(start, path[:index])
        return (
            self._person_node(person),
            self._node_of_family[path[index].family.xref_id],
        )

    def _shortest_path_avoiding(
        self,
        start: Individual,
        end: Individual,
        blood_only: bool,
        banned_people: set[int],
        banned_links: set[tuple[int, int]],
    ) -> list[Step] | None:
        """``shortest_path`` with some people and some first ties off limits.

        The inner search of Yen's algorithm: the people already on the
        path prefix must not be revisited, and the ties other paths took
        out of this same prefix must not be taken again, or the "next
        shortest" would just be the one already found.
        """
        start_node = self._person_node(start)
        end_node = self._person_node(end)
        start_state = (start_node, _ASCENDING)
        came_from: dict[tuple[int, int], tuple[tuple[int, int], int]] = {}
        queue: deque[tuple[int, int]] = deque([start_state])
        seen = {start_state}
        while queue:
            current, phase = queue.popleft()
            for relative, family_node, relation in self._relatives_of(current):
                if relative in banned_people:
                    continue
                if current == start_node and (current, family_node) in banned_links:
                    continue
                next_phase = self._next_phase(relation, phase, blood_only)
                if next_phase is None:
                    continue
                state = (relative, next_phase)
                if state in seen:
                    continue
                seen.add(state)
                came_from[state] = ((current, phase), family_node)
                if relative == end_node:
                    return self._rebuild_path(start_state, state, came_from)
                queue.append(state)
        return None

    def _augmenting_route(
        self,
        start_node: int,
        end_node: int,
        blood_only: bool,
        used_links: set[tuple[int, int]],
    ) -> list[tuple[int, int, int]] | None:
        """One breadth-first augmenting route for the unit-capacity flow.

        Returns:
            The route as ``(from person, family, to person)`` hops, or
            ``None`` when no route remains and the flow is maximal.
        """
        came_from: dict[int, tuple[int, int]] = {}
        queue: deque[int] = deque([start_node])
        seen = {start_node}
        while queue:
            current = queue.popleft()
            for relative, family_node, relation in self._relatives_of(current):
                if self._next_phase(relation, _ASCENDING, blood_only) is None:
                    continue
                # A tie is usable forwards while free, or backwards while
                # carrying flow that this route can cancel.
                if (current, family_node) in used_links:
                    continue
                if (family_node, relative) in used_links:
                    continue
                if relative in seen:
                    continue
                seen.add(relative)
                came_from[relative] = (current, family_node)
                if relative == end_node:
                    return _walk_back(end_node, start_node, came_from)
                queue.append(relative)
        return None

    def _decompose(
        self, start_node: int, end_node: int, used_links: set[tuple[int, int]]
    ) -> list[list[Step]]:
        """Reads the paths out of a set of ties carrying flow."""
        remaining = set(used_links)
        paths: list[list[Step]] = []
        while True:
            path: list[Step] = []
            current = start_node
            while current != end_node:
                step = next(
                    (
                        (family_node, member)
                        for family_node in self._adjacency[current]
                        if (current, family_node) in remaining
                        for member in self._adjacency[family_node]
                        if member != current and (family_node, member) in remaining
                    ),
                    None,
                )
                if step is None:
                    return paths
                family_node, member = step
                remaining.discard((current, family_node))
                remaining.discard((family_node, member))
                from_spouse = family_node in self._spouse_edges[current]
                to_spouse = member in self._spouse_edges[family_node]
                path.append(
                    Step(
                        relation=_relation_of(from_spouse, to_spouse),
                        person=self._individuals[member],
                        family=self._families[family_node - self._person_count],
                    )
                )
                current = member
            paths.append(path)

    def _person_node(self, person: Individual) -> int:
        """The node id of ``person``, or ``ValueError`` if it is not in this graph."""
        node = self._node_of_person.get(person.xref_id)
        if node is None:
            raise ValueError(
                f"{person.xref_id} is not an individual of the document this graph was built from"
            )
        return node

    def _relatives_of(self, person_node: int) -> Iterator[tuple[int, int, Relation]]:
        """Yields ``(relative node, family node, relation)`` one step away.

        Args:
            person_node: The person to step from.

        Yields:
            One triple per membership, so two people sharing two families
            are yielded twice — the caller's visited-set decides which
            route wins.
        """
        for family_node in self._adjacency[person_node]:
            from_spouse = family_node in self._spouse_edges[person_node]
            for member in self._adjacency[family_node]:
                if member == person_node:
                    continue
                to_spouse = member in self._spouse_edges[family_node]
                yield member, family_node, _relation_of(from_spouse, to_spouse)

    def _rebuild_path(
        self,
        start_state: tuple[int, int],
        end_state: tuple[int, int],
        came_from: dict[tuple[int, int], tuple[tuple[int, int], int]],
    ) -> list[Step]:
        """Turns the breadth-first predecessor map into typed steps."""
        backwards: list[Step] = []
        state = end_state
        while state != start_state:
            previous_state, family_node = came_from[state]
            person_node = state[0]
            from_spouse = family_node in self._spouse_edges[previous_state[0]]
            to_spouse = person_node in self._spouse_edges[family_node]
            backwards.append(
                Step(
                    relation=_relation_of(from_spouse, to_spouse),
                    person=self._individuals[person_node],
                    family=self._families[family_node - self._person_count],
                )
            )
            state = previous_state
        backwards.reverse()
        return backwards
