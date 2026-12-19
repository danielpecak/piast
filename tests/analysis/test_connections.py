"""Tests for the multiple-connection queries on FamilyGraph.

Two different questions, deliberately kept apart: "show me five ways we
are connected" (k shortest paths, which may overlap heavily) and "how
many *genuinely independent* ways are there" (edge-disjoint paths, which
may not overlap at all).
"""

from __future__ import annotations

import pytest

from piast.analysis.graph import FamilyGraph, Step
from piast.model.document import GedcomDocument
from piast.model.individual import Individual
from tests.conftest import BuildDocument

# @I1@ and @I2@ are related twice over: siblings through @F1@ and also
# spouses through @F2@. Two routes, sharing no tie at all.
DOUBLY_LINKED = [
    "0 @I1@ INDI",
    "1 FAMC @F1@",
    "1 FAMS @F2@",
    "0 @I2@ INDI",
    "1 FAMC @F1@",
    "1 FAMS @F2@",
    "0 @F1@ FAM",
    "1 CHIL @I1@",
    "1 CHIL @I2@",
    "0 @F2@ FAM",
    "1 HUSB @I1@",
    "1 WIFE @I2@",
]

# A chain: @IA@ - @IB@ - @IC@. One route, no alternatives.
CHAIN = [
    "0 @IA@ INDI",
    "1 FAMS @F1@",
    "0 @IB@ INDI",
    "1 FAMC @F1@",
    "1 FAMS @F2@",
    "0 @IC@ INDI",
    "1 FAMC @F2@",
    "0 @F1@ FAM",
    "1 HUSB @IA@",
    "1 CHIL @IB@",
    "0 @F2@ FAM",
    "1 HUSB @IB@",
    "1 CHIL @IC@",
]


# @IA@ reaches @IB@ directly (spouses, @F0@) and through either of two
# siblings @IC@/@ID@ — several routes of two different lengths, which is
# what a k-shortest search has to order and de-duplicate.
MANY_ROUTES = [
    "0 @IA@ INDI",
    "1 FAMS @F0@",
    "1 FAMC @F1@",
    "1 FAMC @F3@",
    "0 @IB@ INDI",
    "1 FAMS @F0@",
    "1 FAMS @F2@",
    "1 FAMS @F4@",
    "0 @IC@ INDI",
    "1 FAMC @F1@",
    "1 FAMS @F2@",
    "0 @ID@ INDI",
    "1 FAMC @F3@",
    "1 FAMS @F4@",
    "0 @F0@ FAM",
    "1 HUSB @IA@",
    "1 WIFE @IB@",
    "0 @F1@ FAM",
    "1 CHIL @IA@",
    "1 CHIL @IC@",
    "0 @F2@ FAM",
    "1 HUSB @IC@",
    "1 WIFE @IB@",
    "0 @F3@ FAM",
    "1 CHIL @IA@",
    "1 CHIL @ID@",
    "0 @F4@ FAM",
    "1 HUSB @ID@",
    "1 WIFE @IB@",
]

# @IB@ hangs off @F3@ by a single tie, however many routes reach @F3@:
# @IA@ gets there through @IX@ or through @IY@, but only one connection
# can pass the last step. One independent connection, not two.
ROUTES_THROUGH_ONE_TIE = [
    "0 @IA@ INDI",
    "1 FAMS @F1@",
    "1 FAMS @F2@",
    "0 @IX@ INDI",
    "1 FAMC @F1@",
    "1 FAMS @F3@",
    "0 @IY@ INDI",
    "1 FAMC @F2@",
    "1 FAMC @F3@",
    "0 @IB@ INDI",
    "1 FAMS @F3@",
    "0 @F1@ FAM",
    "1 HUSB @IA@",
    "1 CHIL @IX@",
    "0 @F2@ FAM",
    "1 HUSB @IA@",
    "1 CHIL @IY@",
    "0 @F3@ FAM",
    "1 HUSB @IX@",
    "1 WIFE @IB@",
    "1 CHIL @IY@",
]


# Long enough that one round of Yen's search produces several candidates
# at once, of different lengths: from @IA@ the detour is four steps, from
# @IP@ it is three. Whichever the search takes next decides whether the
# results really come back shortest-first.
#
#   IA - IP - IQ - IB      (three steps, the first answer)
#         \-- IW --/       (three steps, branching at IP)
#   IA - IX - IY - IZ - IB (four steps, branching at IA)
BRANCHING_ROUTES = [
    "0 @IA@ INDI",
    "1 FAMS @FAP@",
    "1 FAMS @FAX@",
    "0 @IP@ INDI",
    "1 FAMS @FAP@",
    "1 FAMS @FPQ@",
    "1 FAMS @FPW@",
    "0 @IQ@ INDI",
    "1 FAMS @FPQ@",
    "1 FAMS @FQB@",
    "0 @IW@ INDI",
    "1 FAMS @FPW@",
    "1 FAMS @FWB@",
    "0 @IX@ INDI",
    "1 FAMS @FAX@",
    "1 FAMS @FXY@",
    "0 @IY@ INDI",
    "1 FAMS @FXY@",
    "1 FAMS @FYZ@",
    "0 @IZ@ INDI",
    "1 FAMS @FYZ@",
    "1 FAMS @FZB@",
    "0 @IB@ INDI",
    "1 FAMS @FQB@",
    "1 FAMS @FWB@",
    "1 FAMS @FZB@",
    "0 @FAP@ FAM",
    "1 HUSB @IA@",
    "1 WIFE @IP@",
    "0 @FPQ@ FAM",
    "1 HUSB @IP@",
    "1 WIFE @IQ@",
    "0 @FQB@ FAM",
    "1 HUSB @IQ@",
    "1 WIFE @IB@",
    "0 @FPW@ FAM",
    "1 HUSB @IP@",
    "1 WIFE @IW@",
    "0 @FWB@ FAM",
    "1 HUSB @IW@",
    "1 WIFE @IB@",
    "0 @FAX@ FAM",
    "1 HUSB @IA@",
    "1 WIFE @IX@",
    "0 @FXY@ FAM",
    "1 HUSB @IX@",
    "1 WIFE @IY@",
    "0 @FYZ@ FAM",
    "1 HUSB @IY@",
    "1 WIFE @IZ@",
    "0 @FZB@ FAM",
    "1 HUSB @IZ@",
    "1 WIFE @IB@",
]


def person(document: GedcomDocument, xref_id: str) -> Individual:
    resolved = document.get_typed(xref_id, Individual)
    assert resolved is not None, f"fixture has no {xref_id}"
    return resolved


def trace(path: list[Step]) -> list[tuple[str, str]]:
    return [(step.relation, step.person.xref_id) for step in path]


class TestKShortestPaths:
    def test_returns_the_shortest_path_first(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        paths = graph.k_shortest_paths(
            person(sample_tree, "@I1@"), person(sample_tree, "@I4@"), 3
        )
        assert trace(paths[0]) == [("parent", "@I2@"), ("parent", "@I4@")]

    def test_paths_come_back_in_length_order(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        paths = graph.k_shortest_paths(
            person(sample_tree, "@I1@"), person(sample_tree, "@I10@"), 5
        )
        assert [len(p) for p in paths] == sorted(len(p) for p in paths)

    def test_finds_both_routes_when_two_exist(self, build_document: BuildDocument) -> None:
        doc = build_document(DOUBLY_LINKED)
        graph = FamilyGraph(doc)
        paths = graph.k_shortest_paths(person(doc, "@I1@"), person(doc, "@I2@"), 5)
        assert len(paths) == 2
        assert {trace(p)[0][0] for p in paths} == {"sibling", "spouse"}

    def test_no_duplicate_paths(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        paths = graph.k_shortest_paths(
            person(sample_tree, "@I1@"), person(sample_tree, "@I10@"), 8
        )
        assert len({tuple(trace(p)) for p in paths}) == len(paths)

    def test_stops_at_k(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        paths = graph.k_shortest_paths(
            person(sample_tree, "@I1@"), person(sample_tree, "@I10@"), 2
        )
        assert len(paths) <= 2

    def test_returns_fewer_when_fewer_exist(self, build_document: BuildDocument) -> None:
        doc = build_document(CHAIN)
        graph = FamilyGraph(doc)
        paths = graph.k_shortest_paths(person(doc, "@IA@"), person(doc, "@IC@"), 10)
        assert len(paths) == 1

    def test_unconnected_people_have_no_paths(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        assert graph.k_shortest_paths(
            person(sample_tree, "@I1@"), person(sample_tree, "@I12@"), 3
        ) == []

    def test_a_person_with_themselves(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        assert graph.k_shortest_paths(
            person(sample_tree, "@I1@"), person(sample_tree, "@I1@"), 3
        ) == [[]]

    def test_k_of_zero_gives_nothing(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        assert graph.k_shortest_paths(
            person(sample_tree, "@I1@"), person(sample_tree, "@I4@"), 0
        ) == []

    def test_negative_k_is_rejected(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        with pytest.raises(ValueError):
            graph.k_shortest_paths(
                person(sample_tree, "@I1@"), person(sample_tree, "@I4@"), -1
            )

    def test_blood_only_applies(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        paths = graph.k_shortest_paths(
            person(sample_tree, "@I1@"), person(sample_tree, "@I7@"), 5, blood_only=True
        )
        assert paths == []

    def test_every_path_really_connects_the_two(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        start, end = person(sample_tree, "@I1@"), person(sample_tree, "@I10@")
        for path in graph.k_shortest_paths(start, end, 6):
            assert path[-1].person.xref_id == end.xref_id

    def test_routes_of_different_lengths_come_back_shortest_first(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(MANY_ROUTES)
        graph = FamilyGraph(doc)
        paths = graph.k_shortest_paths(person(doc, "@IA@"), person(doc, "@IB@"), 6)
        lengths = [len(p) for p in paths]
        assert lengths == sorted(lengths)
        assert lengths[0] == 1  # the marriage
        assert 2 in lengths  # through a sibling

    def test_no_route_is_reported_twice_in_a_dense_graph(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(MANY_ROUTES)
        graph = FamilyGraph(doc)
        paths = graph.k_shortest_paths(person(doc, "@IA@"), person(doc, "@IB@"), 10)
        assert len({tuple(trace(p)) for p in paths}) == len(paths)

    def test_the_shorter_of_several_candidates_is_taken_next(
        self, build_document: BuildDocument
    ) -> None:
        # One round offers a three-step detour and a four-step one at the
        # same time. The three-step one must be the second answer; taking
        # the other would still look "sorted" in a list of two, which is
        # why this asserts the length rather than the ordering.
        doc = build_document(BRANCHING_ROUTES)
        graph = FamilyGraph(doc)
        paths = graph.k_shortest_paths(person(doc, "@IA@"), person(doc, "@IB@"), 3)
        assert [len(p) for p in paths] == [3, 3, 4]

    def test_a_candidate_reachable_from_two_spurs_is_reported_once(
        self, build_document: BuildDocument
    ) -> None:
        # The four-step detour branches off the start, so it turns up
        # again while exploring the second path. Without de-duplication
        # it would be returned twice.
        doc = build_document(BRANCHING_ROUTES)
        graph = FamilyGraph(doc)
        paths = graph.k_shortest_paths(person(doc, "@IA@"), person(doc, "@IB@"), 4)
        assert len({tuple(trace(p)) for p in paths}) == len(paths)
        assert len(paths) == 3  # only three routes exist

    def test_all_three_short_routes_are_found(self, build_document: BuildDocument) -> None:
        doc = build_document(MANY_ROUTES)
        graph = FamilyGraph(doc)
        paths = graph.k_shortest_paths(person(doc, "@IA@"), person(doc, "@IB@"), 3)
        assert {p[-1].family.xref_id for p in paths} == {"@F0@", "@F2@", "@F4@"}


class TestEdgeDisjointPaths:
    """How many connections survive cutting the others — Menger's question."""

    def test_a_single_chain_has_one_independent_connection(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(CHAIN)
        graph = FamilyGraph(doc)
        paths = graph.edge_disjoint_paths(person(doc, "@IA@"), person(doc, "@IC@"))
        assert len(paths) == 1

    def test_two_separate_routes_are_both_independent(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(DOUBLY_LINKED)
        graph = FamilyGraph(doc)
        paths = graph.edge_disjoint_paths(person(doc, "@I1@"), person(doc, "@I2@"))
        assert len(paths) == 2

    def test_paths_share_no_person_family_tie(self, build_document: BuildDocument) -> None:
        doc = build_document(DOUBLY_LINKED)
        graph = FamilyGraph(doc)
        paths = graph.edge_disjoint_paths(person(doc, "@I1@"), person(doc, "@I2@"))
        used: set[tuple[str, str]] = set()
        for path in paths:
            previous = person(doc, "@I1@")
            for step in path:
                for endpoint in (previous, step.person):
                    tie = (endpoint.xref_id, step.family.xref_id)
                    assert tie not in used, f"{tie} was reused across paths"
                    used.add(tie)
                previous = step.person

    def test_variants_of_the_same_route_count_once(
        self, sample_tree: GedcomDocument
    ) -> None:
        # @I1@ to @I4@ runs through @I2@ and nothing else; however many
        # ways a k-shortest search dresses it up, there is one connection.
        graph = FamilyGraph(sample_tree)
        assert len(graph.edge_disjoint_paths(
            person(sample_tree, "@I1@"), person(sample_tree, "@I4@")
        )) == 1

    def test_unconnected_people_have_none(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        assert graph.edge_disjoint_paths(
            person(sample_tree, "@I1@"), person(sample_tree, "@I12@")
        ) == []

    def test_a_person_with_themselves(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        assert graph.edge_disjoint_paths(
            person(sample_tree, "@I1@"), person(sample_tree, "@I1@")
        ) == [[]]

    def test_every_path_really_connects_the_two(self, build_document: BuildDocument) -> None:
        doc = build_document(DOUBLY_LINKED)
        graph = FamilyGraph(doc)
        start, end = person(doc, "@I1@"), person(doc, "@I2@")
        for path in graph.edge_disjoint_paths(start, end):
            assert path[-1].person.xref_id == end.xref_id

    def test_matches_what_cutting_the_ties_actually_does(
        self, build_document: BuildDocument
    ) -> None:
        # Menger: one independent connection means one tie can sever it,
        # i.e. a bridge exists on the route. Two means no single cut does.
        chain_doc = build_document(CHAIN)
        assert len(FamilyGraph(chain_doc).bridges()) > 0
        doubly = build_document(DOUBLY_LINKED)
        assert FamilyGraph(doubly).bridges() == []

    def test_many_routes_through_one_tie_are_one_connection(
        self, build_document: BuildDocument
    ) -> None:
        # Two ways to reach @F3@, but @IB@ hangs off it by a single tie,
        # so a second path would have to reuse that tie. Counting it
        # twice would claim an independence the file does not support.
        doc = build_document(ROUTES_THROUGH_ONE_TIE)
        graph = FamilyGraph(doc)
        assert len(graph.shortest_path(person(doc, "@IA@"), person(doc, "@IB@")) or []) > 0
        assert len(graph.edge_disjoint_paths(person(doc, "@IA@"), person(doc, "@IB@"))) == 1

    @pytest.mark.parametrize(
        ("lines", "left", "right"),
        [
            (CHAIN, "@IA@", "@IC@"),
            (DOUBLY_LINKED, "@I1@", "@I2@"),
            (MANY_ROUTES, "@IA@", "@IB@"),
            (ROUTES_THROUGH_ONE_TIE, "@IA@", "@IB@"),
        ],
        ids=["chain", "doubly linked", "many routes", "one final tie"],
    )
    def test_the_count_equals_the_smallest_number_of_ties_that_separates_them(
        self, build_document: BuildDocument, lines: list[str], left: str, right: str
    ) -> None:
        # Menger's theorem, checked by brute force rather than by trusting
        # the flow: the most independent connections equals the fewest
        # ties whose removal disconnects the two. A flow that stopped
        # short of the maximum would come out below the true cut.
        doc = build_document(lines)
        graph = FamilyGraph(doc)
        start, end = person(doc, left), person(doc, right)
        found = len(graph.edge_disjoint_paths(start, end))
        assert found == _smallest_separating_cut(doc, start, end)


class TestMengerOnRandomGraphs:
    """The flow has to be *maximal*, not merely valid.

    Hand-built fixtures only prove the cases someone thought of, and the
    residual step that makes max-flow maximal is exactly what a simple
    example never needs. Random pedigree-shaped graphs, checked against a
    brute-force minimum cut, probe the corners nobody designed.
    """

    @pytest.mark.parametrize("seed", range(40))
    def test_the_count_always_equals_the_minimum_cut(
        self, build_document: BuildDocument, seed: int
    ) -> None:
        doc = build_document(_random_pedigree(seed))
        graph = FamilyGraph(doc)
        start, end = person(doc, "@IA@"), person(doc, "@IB@")
        assert len(graph.edge_disjoint_paths(start, end)) == _smallest_separating_cut(
            doc, start, end
        )

    @pytest.mark.parametrize("seed", range(40))
    def test_every_reported_path_is_real_and_shares_no_tie(
        self, build_document: BuildDocument, seed: int
    ) -> None:
        doc = build_document(_random_pedigree(seed))
        graph = FamilyGraph(doc)
        start, end = person(doc, "@IA@"), person(doc, "@IB@")
        used: set[tuple[str, str]] = set()
        for path in graph.edge_disjoint_paths(start, end):
            walker = start
            for step in path:
                for endpoint in (walker, step.person):
                    tie = (endpoint.xref_id, step.family.xref_id)
                    assert tie not in used, f"seed {seed}: {tie} reused"
                    used.add(tie)
                walker = step.person
            assert walker.xref_id == end.xref_id


def _random_pedigree(seed: int) -> list[str]:
    """A small random graph of people and families, seeded for repeatability."""
    import random

    rng = random.Random(seed)
    people = ["IA", "IB"] + [f"I{index}" for index in range(6)]
    families = [f"F{index}" for index in range(rng.randint(2, 5))]

    membership: dict[str, list[tuple[str, str]]] = {family: [] for family in families}
    for family in families:
        members = rng.sample(people, rng.randint(2, 3))
        roles = ["HUSB", "WIFE", "CHIL"]
        for position, member in enumerate(members):
            membership[family].append((roles[position], member))

    lines: list[str] = []
    for name in people:
        lines.append(f"0 @{name}@ INDI")
        for family, members in membership.items():
            for role, member in members:
                if member == name:
                    lines.append(f"1 {'FAMC' if role == 'CHIL' else 'FAMS'} @{family}@")
    for family, members in membership.items():
        lines.append(f"0 @{family}@ FAM")
        lines += [f"1 {role} @{member}@" for role, member in members]
    return lines


def _smallest_separating_cut(
    document: GedcomDocument, start: Individual, end: Individual
) -> int:
    """Fewest person-family ties whose removal separates two people.

    Brute force over every combination of ties, smallest first — only
    usable on the tiny fixtures here, which is exactly the point: it
    shares no code with the flow it is checking.
    """
    from itertools import combinations

    from piast.analysis.components import connected_components

    ties = [
        (member, family)
        for family in document.families
        for member in (family.husband, family.wife, *family.children)
        if member is not None
    ]
    for size in range(len(ties) + 1):
        for cut in combinations(ties, size):
            components = connected_components(document, exclude_links=list(cut))
            if not any(start in component and end in component for component in components):
                return size
    raise AssertionError("removing every tie failed to separate them")
