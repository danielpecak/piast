"""Tests for piast.analysis.cuts: the ties holding a tree together."""

from __future__ import annotations

from piast.analysis.components import connected_components
from piast.analysis.cuts import bridges, cut_families, cut_individuals
from piast.model.document import GedcomDocument
from piast.model.family import Family
from piast.model.individual import Individual
from tests.conftest import BuildDocument

ENDOGAMOUS = [
    # @I1@ and @I2@ are siblings (@F1@) who also married (@F2@): the two
    # ties are redundant, so neither is a bridge.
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

CYCLE_HANGING_OFF_A_FAMILY = [
    # The siblings @I1@/@I2@ (children of @F2@) married each other
    # (@F3@), so a closed loop hangs below @F2@ — and nothing else does,
    # which is the point: @F2@ is an articulation point although not one
    # of its edges is a bridge. Give it any additional leaf member and a
    # bridge would appear, hiding the distinction this fixture exists to
    # draw.
    "0 @I0@ INDI",
    "1 FAMS @F0@",
    "1 FAMS @F2@",
    "0 @IX@ INDI",
    "1 FAMS @F0@",
    "0 @I1@ INDI",
    "1 FAMC @F2@",
    "1 FAMS @F3@",
    "0 @I2@ INDI",
    "1 FAMC @F2@",
    "1 FAMS @F3@",
    "0 @F0@ FAM",
    "1 HUSB @I0@",
    "1 WIFE @IX@",
    "0 @F2@ FAM",
    "1 HUSB @I0@",
    "1 CHIL @I1@",
    "1 CHIL @I2@",
    "0 @F3@ FAM",
    "1 HUSB @I1@",
    "1 WIFE @I2@",
]


def person(document: GedcomDocument, xref_id: str) -> Individual:
    resolved = document.get_typed(xref_id, Individual)
    assert resolved is not None, f"fixture has no {xref_id}"
    return resolved


def family(document: GedcomDocument, xref_id: str) -> Family:
    resolved = document.get_typed(xref_id, Family)
    assert resolved is not None, f"fixture has no {xref_id}"
    return resolved


def bridge_ids(document: GedcomDocument) -> set[tuple[str, str]]:
    return {(p.xref_id, f.xref_id) for p, f in bridges(document)}


class TestCutIndividuals:
    def test_finds_the_person_holding_a_branch_on(self, sample_tree: GedcomDocument) -> None:
        # @I2@ is the only route from his parents to everyone else.
        assert "@I2@" in cut_individuals(sample_tree)

    def test_a_leaf_is_not_a_cut_point(self, sample_tree: GedcomDocument) -> None:
        assert "@I10@" not in cut_individuals(sample_tree)

    def test_an_isolated_person_is_not_a_cut_point(
        self, build_document: BuildDocument
    ) -> None:
        # Removing them takes a component away rather than splitting one.
        doc = build_document(["0 @I1@ INDI", "0 @I2@ INDI"])
        assert len(cut_individuals(doc)) == 0

    def test_matches_what_removing_each_person_actually_does(
        self, sample_tree: GedcomDocument
    ) -> None:
        # The defining property, checked against the other implementation
        # rather than against a hand-written list: cutting a person out
        # raises the number of islands exactly when they are a cut point.
        found = cut_individuals(sample_tree)
        before = len(connected_components(sample_tree))
        for candidate in sample_tree.individuals:
            after = len(connected_components(sample_tree, exclude_individuals=[candidate]))
            assert (after > before) is (candidate.xref_id in found), candidate.xref_id

    def test_endogamy_leaves_nobody_holding_the_only_tie(
        self, build_document: BuildDocument
    ) -> None:
        assert len(cut_individuals(build_document(ENDOGAMOUS))) == 0


class TestCutFamilies:
    def test_finds_the_family_holding_a_branch_on(self, sample_tree: GedcomDocument) -> None:
        assert family(sample_tree, "@F1@") in cut_families(sample_tree)

    def test_matches_what_removing_each_family_actually_does(
        self, sample_tree: GedcomDocument
    ) -> None:
        found = {f.xref_id for f in cut_families(sample_tree)}
        before = len(connected_components(sample_tree))
        for candidate in sample_tree.families:
            after = len(connected_components(sample_tree, exclude_families=[candidate]))
            assert (after > before) is (candidate.xref_id in found), candidate.xref_id

    def test_a_family_of_one_member_holds_nothing_together(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "1 FAMS @F1@", "0 @F1@ FAM", "1 HUSB @I1@"])
        assert cut_families(doc) == []

    def test_endogamy_leaves_no_family_holding_the_only_tie(
        self, build_document: BuildDocument
    ) -> None:
        assert cut_families(build_document(ENDOGAMOUS)) == []


class TestBridges:
    def test_every_bridge_really_splits_the_tree(self, sample_tree: GedcomDocument) -> None:
        before = len(connected_components(sample_tree))
        for individual, fam in bridges(sample_tree):
            after = len(connected_components(sample_tree, exclude_links=[(individual, fam)]))
            assert after > before, f"{individual.xref_id}-{fam.xref_id} was not a bridge"

    def test_no_other_link_splits_the_tree(self, sample_tree: GedcomDocument) -> None:
        # The other half of the property: everything not reported must
        # leave the islands as they were.
        found = bridge_ids(sample_tree)
        before = len(connected_components(sample_tree))
        for fam in sample_tree.families:
            for member in (fam.husband, fam.wife, *fam.children):
                if member is None or (member.xref_id, fam.xref_id) in found:
                    continue
                after = len(connected_components(sample_tree, exclude_links=[(member, fam)]))
                assert after == before, f"{member.xref_id}-{fam.xref_id} was a bridge after all"

    def test_a_redundant_tie_is_not_a_bridge(self, build_document: BuildDocument) -> None:
        assert bridges(build_document(ENDOGAMOUS)) == []

    def test_reports_the_link_as_person_and_family(self, sample_tree: GedcomDocument) -> None:
        # Every edge of this graph joins a person to a family, so a
        # bridge is always that pair — and in that order, ready to hand
        # straight to connected_components(exclude_links=...).
        for individual, fam in bridges(sample_tree):
            assert isinstance(individual, Individual)
            assert isinstance(fam, Family)

    def test_a_lone_link_is_a_bridge(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMS @F1@",
                "0 @I2@ INDI",
                "1 FAMS @F1@",
                "0 @F1@ FAM",
                "1 HUSB @I1@",
                "1 WIFE @I2@",
            ]
        )
        assert bridge_ids(doc) == {("@I1@", "@F1@"), ("@I2@", "@F1@")}

    def test_document_without_families(self, build_document: BuildDocument) -> None:
        assert bridges(build_document(["0 @I1@ INDI"])) == []

    def test_empty_document(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 HEAD", "0 TRLR"])
        assert bridges(doc) == []
        assert len(cut_individuals(doc)) == 0
        assert cut_families(doc) == []


class TestCutPointsThatAreNotBridgeEnds:
    """A node can hold the graph together while none of its edges does.

    In a tree every cut point sits at the end of a bridge, so a
    tree-shaped fixture cannot tell the two conditions apart. Endogamy
    can: a loop hanging below a family makes that family a cut point
    while every one of its edges has a way around.
    """

    def test_the_family_below_the_loop_is_a_cut_point(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(CYCLE_HANGING_OFF_A_FAMILY)
        assert family(doc, "@F2@") in cut_families(doc)

    def test_none_of_its_edges_is_a_bridge(self, build_document: BuildDocument) -> None:
        doc = build_document(CYCLE_HANGING_OFF_A_FAMILY)
        assert ("@I1@", "@F2@") not in bridge_ids(doc)
        assert ("@I2@", "@F2@") not in bridge_ids(doc)

    def test_removing_it_really_does_split_the_graph(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(CYCLE_HANGING_OFF_A_FAMILY)
        before = len(connected_components(doc))
        after = len(connected_components(doc, exclude_families=[family(doc, "@F2@")]))
        assert after > before

    def test_the_property_holds_across_the_whole_cyclic_document(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(CYCLE_HANGING_OFF_A_FAMILY)
        before = len(connected_components(doc))
        found_people = cut_individuals(doc)
        for candidate in doc.individuals:
            after = len(connected_components(doc, exclude_individuals=[candidate]))
            assert (after > before) is (candidate.xref_id in found_people), candidate.xref_id
        found_families = {f.xref_id for f in cut_families(doc)}
        for fam in doc.families:
            after = len(connected_components(doc, exclude_families=[fam]))
            assert (after > before) is (fam.xref_id in found_families), fam.xref_id


class TestDuplicateMembershipIsOneTie:
    def test_a_child_listed_twice_still_hangs_by_a_single_bridge(
        self, build_document: BuildDocument
    ) -> None:
        # Corrupt data naming the same child twice describes one
        # membership, so cutting that tie still separates them — the
        # same thing exclude_links=[(child, family)] does.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMS @F1@",
                "0 @I2@ INDI",
                "1 FAMC @F1@",
                "0 @F1@ FAM",
                "1 HUSB @I1@",
                "1 CHIL @I2@",
                "1 CHIL @I2@",
            ]
        )
        assert ("@I2@", "@F1@") in bridge_ids(doc)
        before = len(connected_components(doc))
        after = len(
            connected_components(doc, exclude_links=[(person(doc, "@I2@"), family(doc, "@F1@"))])
        )
        assert after > before


class TestDeepTreeDoesNotOverflowTheStack:
    def test_a_long_chain_of_generations(self, build_document: BuildDocument) -> None:
        # A 1200-generation chain is far past Python's recursion limit,
        # so the traversal has to be iterative. Real files reach a few
        # hundred people deep in one line often enough.
        lines: list[str] = []
        depth = 1200
        for i in range(depth):
            lines += [f"0 @I{i}@ INDI", f"1 FAMS @F{i}@"]
            if i:
                lines.append(f"1 FAMC @F{i - 1}@")
        for i in range(depth):
            lines += [f"0 @F{i}@ FAM", f"1 HUSB @I{i}@"]
            if i + 1 < depth:
                lines.append(f"1 CHIL @I{i + 1}@")
        doc = build_document(lines)
        # Every link in a chain is a bridge; everyone but the two ends is
        # a cut point.
        assert len(bridges(doc)) == 2 * depth - 1
        assert len(cut_individuals(doc)) == depth - 1
