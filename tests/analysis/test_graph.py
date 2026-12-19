"""Tests for piast.analysis.graph: the shared person-family graph."""

from __future__ import annotations

import pytest

from piast.analysis.graph import FamilyGraph, Step
from piast.model.document import GedcomDocument
from piast.model.individual import Individual
from tests.conftest import BuildDocument


def person(document: GedcomDocument, xref_id: str) -> Individual:
    resolved = document.get_typed(xref_id, Individual)
    assert resolved is not None, f"fixture has no {xref_id}"
    return resolved


def trace(steps: list[Step] | None) -> list[tuple[str, str, str]]:
    """A path as ``(relation, arrived-at xref, via-family xref)`` triples."""
    assert steps is not None
    return [(step.relation, step.person.xref_id, step.family.xref_id) for step in steps]


class TestShortestPathSingleSteps:
    """Every one-step relation the bipartite graph can express."""

    def test_parent(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        path = graph.shortest_path(person(sample_tree, "@I1@"), person(sample_tree, "@I2@"))
        assert trace(path) == [("parent", "@I2@", "@F1@")]

    def test_child_is_the_mirror_of_parent(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        path = graph.shortest_path(person(sample_tree, "@I2@"), person(sample_tree, "@I1@"))
        assert trace(path) == [("child", "@I1@", "@F1@")]

    def test_spouse(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        path = graph.shortest_path(person(sample_tree, "@I2@"), person(sample_tree, "@I3@"))
        assert trace(path) == [("spouse", "@I3@", "@F1@")]

    def test_sibling(self, sample_tree: GedcomDocument) -> None:
        # Siblings share a family without going through a parent — which
        # matters, because a family may record children and no parents.
        graph = FamilyGraph(sample_tree)
        path = graph.shortest_path(person(sample_tree, "@I1@"), person(sample_tree, "@I6@"))
        assert trace(path) == [("sibling", "@I6@", "@F1@")]

    def test_siblings_are_connected_without_any_recorded_parent(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @I2@ INDI",
                "1 FAMC @F1@",
                "0 @F1@ FAM",
                "1 CHIL @I1@",
                "1 CHIL @I2@",
            ]
        )
        graph = FamilyGraph(doc)
        path = graph.shortest_path(person(doc, "@I1@"), person(doc, "@I2@"))
        assert trace(path) == [("sibling", "@I2@", "@F1@")]

    def test_adoptive_parent_is_reached_through_its_own_family(
        self, sample_tree: GedcomDocument
    ) -> None:
        graph = FamilyGraph(sample_tree)
        path = graph.shortest_path(person(sample_tree, "@I1@"), person(sample_tree, "@I11@"))
        assert trace(path) == [("parent", "@I11@", "@F9@")]


class TestShortestPathLongerRoutes:
    def test_grandparent(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        path = graph.shortest_path(person(sample_tree, "@I1@"), person(sample_tree, "@I4@"))
        assert trace(path) == [("parent", "@I2@", "@F1@"), ("parent", "@I4@", "@F2@")]

    def test_grandchild(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        path = graph.shortest_path(person(sample_tree, "@I1@"), person(sample_tree, "@I10@"))
        assert trace(path) == [("child", "@I8@", "@F3@"), ("child", "@I10@", "@F4@")]

    def test_in_law_mixes_blood_and_marriage_steps(
        self, sample_tree: GedcomDocument
    ) -> None:
        # Son's wife: one step down, one step sideways.
        graph = FamilyGraph(sample_tree)
        path = graph.shortest_path(person(sample_tree, "@I1@"), person(sample_tree, "@I9@"))
        assert trace(path) == [("child", "@I8@", "@F3@"), ("spouse", "@I9@", "@F4@")]

    def test_aunt_to_nephew(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        path = graph.shortest_path(person(sample_tree, "@I6@"), person(sample_tree, "@I8@"))
        assert trace(path) == [("sibling", "@I1@", "@F1@"), ("child", "@I8@", "@F3@")]

    def test_path_is_the_shortest_one_available(self, sample_tree: GedcomDocument) -> None:
        # @I4@ to @I10@ is great-grandfather to great-great-grandson:
        # four steps down, and no shortcut exists.
        graph = FamilyGraph(sample_tree)
        path = graph.shortest_path(person(sample_tree, "@I4@"), person(sample_tree, "@I10@"))
        assert path is not None
        assert len(path) == 4

    def test_endogamy_takes_the_shorter_of_two_routes(
        self, build_document: BuildDocument
    ) -> None:
        # @I1@ and @I2@ are both siblings (@F1@) and spouses (@F2@); the
        # walk must not report two steps where one exists.
        doc = build_document(
            [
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
        )
        graph = FamilyGraph(doc)
        path = graph.shortest_path(person(doc, "@I1@"), person(doc, "@I2@"))
        assert path is not None and len(path) == 1


class TestShortestPathEdgeCases:
    def test_a_person_to_themselves_is_an_empty_path(
        self, sample_tree: GedcomDocument
    ) -> None:
        graph = FamilyGraph(sample_tree)
        assert graph.shortest_path(person(sample_tree, "@I1@"), person(sample_tree, "@I1@")) == []

    def test_unconnected_islands_have_no_path(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        path = graph.shortest_path(person(sample_tree, "@I1@"), person(sample_tree, "@I12@"))
        assert path is None

    def test_a_cycle_in_corrupt_data_terminates(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "1 FAMS @F2@",
                "0 @F1@ FAM",
                "1 HUSB @I2@",
                "1 CHIL @I1@",
                "0 @F2@ FAM",
                "1 HUSB @I1@",
                "1 CHIL @I2@",
                "0 @I2@ INDI",
                "1 FAMS @F1@",
                "1 FAMC @F2@",
            ]
        )
        graph = FamilyGraph(doc)
        path = graph.shortest_path(person(doc, "@I1@"), person(doc, "@I2@"))
        assert path is not None and len(path) == 1

    def test_person_from_another_document_is_rejected(
        self, sample_tree: GedcomDocument, build_document: BuildDocument
    ) -> None:
        # Silently returning None would hide the mistake; the xref simply
        # is not a node of this graph.
        stranger = build_document(["0 @IX@ INDI"])
        graph = FamilyGraph(sample_tree)
        with pytest.raises(ValueError):
            graph.shortest_path(person(sample_tree, "@I1@"), person(stranger, "@IX@"))

    def test_dangling_pointers_do_not_create_edges(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 FAMS @FX@", "0 @I2@ INDI", "1 FAMS @FX@"]
        )
        graph = FamilyGraph(doc)
        assert graph.shortest_path(person(doc, "@I1@"), person(doc, "@I2@")) is None


class TestBloodRelationOnly:
    """``blood_only=True`` — consanguinity, not merely "no spouse step"."""

    def test_spouse_is_unreachable(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        path = graph.shortest_path(
            person(sample_tree, "@I1@"), person(sample_tree, "@I7@"), blood_only=True
        )
        assert path is None

    def test_spouse_cannot_be_reached_around_through_a_shared_child(
        self, sample_tree: GedcomDocument
    ) -> None:
        # The trap that makes a plain "ban the spouse edge" rule wrong:
        # @I1@ -> child @I8@ -> parent @I7@ uses no spouse step at all,
        # yet @I7@ is his wife. Two people who merely share a child are
        # not blood relatives.
        graph = FamilyGraph(sample_tree)
        detour = graph.shortest_path(person(sample_tree, "@I1@"), person(sample_tree, "@I7@"))
        assert trace(detour) == [("spouse", "@I7@", "@F3@")]
        assert (
            graph.shortest_path(
                person(sample_tree, "@I1@"), person(sample_tree, "@I7@"), blood_only=True
            )
            is None
        )

    def test_co_parents_who_never_married_are_still_not_blood_relatives(
        self, build_document: BuildDocument
    ) -> None:
        # No FAM ties the parents to each other; only the child does.
        # Down-then-up must still be refused.
        doc = build_document(
            [
                "0 @IDAD@ INDI",
                "1 FAMS @F1@",
                "0 @IMUM@ INDI",
                "1 FAMS @F1@",
                "0 @ICHILD@ INDI",
                "1 FAMC @F1@",
                "0 @F1@ FAM",
                "1 HUSB @IDAD@",
                "1 WIFE @IMUM@",
                "1 CHIL @ICHILD@",
            ]
        )
        graph = FamilyGraph(doc)
        assert graph.shortest_path(person(doc, "@IDAD@"), person(doc, "@ICHILD@"),
                                   blood_only=True) is not None
        assert graph.shortest_path(person(doc, "@IDAD@"), person(doc, "@IMUM@"),
                                   blood_only=True) is None

    def test_in_law_becomes_unreachable(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        path = graph.shortest_path(
            person(sample_tree, "@I1@"), person(sample_tree, "@I9@"), blood_only=True
        )
        assert path is None

    def test_blood_line_still_walks_through_a_married_couple(
        self, sample_tree: GedcomDocument
    ) -> None:
        # Reaching a grandchild goes parent -> child through families
        # founded on a marriage, but never takes a spouse step itself.
        graph = FamilyGraph(sample_tree)
        path = graph.shortest_path(
            person(sample_tree, "@I1@"), person(sample_tree, "@I10@"), blood_only=True
        )
        assert trace(path) == [("child", "@I8@", "@F3@"), ("child", "@I10@", "@F4@")]

    def test_ancestors_remain_reachable(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        path = graph.shortest_path(
            person(sample_tree, "@I1@"), person(sample_tree, "@I4@"), blood_only=True
        )
        assert trace(path) == [("parent", "@I2@", "@F1@"), ("parent", "@I4@", "@F2@")]

    def test_a_cousin_is_a_blood_relative(self, sample_tree: GedcomDocument) -> None:
        # @I6@ (aunt) to @I8@ (nephew): up to her brother, down to his
        # son — the canonical up-then-down shape.
        graph = FamilyGraph(sample_tree)
        path = graph.shortest_path(
            person(sample_tree, "@I6@"), person(sample_tree, "@I8@"), blood_only=True
        )
        assert trace(path) == [("sibling", "@I1@", "@F1@"), ("child", "@I8@", "@F3@")]

    def test_a_sibling_step_after_descending_is_refused(
        self, build_document: BuildDocument
    ) -> None:
        # @I1@'s child @IC@ has a half-sibling @IH@ through @IC@'s other
        # parent. Reaching @IH@ means stepping down and then sideways
        # into a line @I1@ shares no ancestor with.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMS @F1@",
                "0 @IOTHER@ INDI",
                "1 FAMS @F1@",
                "1 FAMS @F2@",
                "0 @IC@ INDI",
                "1 FAMC @F1@",
                "0 @IH@ INDI",
                "1 FAMC @F2@",
                "0 @F1@ FAM",
                "1 HUSB @I1@",
                "1 WIFE @IOTHER@",
                "1 CHIL @IC@",
                "0 @F2@ FAM",
                "1 WIFE @IOTHER@",
                "1 CHIL @IH@",
            ]
        )
        graph = FamilyGraph(doc)
        assert graph.shortest_path(person(doc, "@I1@"), person(doc, "@IH@")) is not None
        assert graph.shortest_path(person(doc, "@I1@"), person(doc, "@IH@"),
                                   blood_only=True) is None

    def test_half_siblings_are_blood_relatives(self, build_document: BuildDocument) -> None:
        # Same father, different mothers: the route is up and down, no
        # spouse step involved.
        doc = build_document(
            [
                "0 @IDAD@ INDI",
                "1 FAMS @F1@",
                "1 FAMS @F2@",
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @I2@ INDI",
                "1 FAMC @F2@",
                "0 @F1@ FAM",
                "1 HUSB @IDAD@",
                "1 CHIL @I1@",
                "0 @F2@ FAM",
                "1 HUSB @IDAD@",
                "1 CHIL @I2@",
            ]
        )
        graph = FamilyGraph(doc)
        path = graph.shortest_path(
            person(doc, "@I1@"), person(doc, "@I2@"), blood_only=True
        )
        assert trace(path) == [("parent", "@IDAD@", "@F1@"), ("child", "@I2@", "@F2@")]

    def test_step_siblings_are_not_blood_relatives(
        self, build_document: BuildDocument
    ) -> None:
        # @I1@'s father remarried; the new wife's child from an earlier
        # marriage is reachable only by crossing that marriage.
        doc = build_document(
            [
                "0 @IDAD@ INDI",
                "1 FAMS @F1@",
                "1 FAMS @F2@",
                "0 @IMUM@ INDI",
                "1 FAMS @F2@",
                "1 FAMS @F3@",
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @I2@ INDI",
                "1 FAMC @F3@",
                "0 @F1@ FAM",
                "1 HUSB @IDAD@",
                "1 CHIL @I1@",
                "0 @F2@ FAM",
                "1 HUSB @IDAD@",
                "1 WIFE @IMUM@",
                "0 @F3@ FAM",
                "1 WIFE @IMUM@",
                "1 CHIL @I2@",
            ]
        )
        graph = FamilyGraph(doc)
        assert graph.shortest_path(person(doc, "@I1@"), person(doc, "@I2@")) is not None
        assert (
            graph.shortest_path(
                person(doc, "@I1@"), person(doc, "@I2@"), blood_only=True
            )
            is None
        )


class TestDegreesOfSeparation:
    def test_counts_the_steps_of_the_shortest_path(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        assert graph.degrees_of_separation(
            person(sample_tree, "@I1@"), person(sample_tree, "@I4@")
        ) == 2

    def test_zero_for_the_same_person(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        assert graph.degrees_of_separation(
            person(sample_tree, "@I1@"), person(sample_tree, "@I1@")
        ) == 0

    def test_none_when_unconnected(self, sample_tree: GedcomDocument) -> None:
        graph = FamilyGraph(sample_tree)
        assert (
            graph.degrees_of_separation(
                person(sample_tree, "@I1@"), person(sample_tree, "@I12@")
            )
            is None
        )


class TestGraphIsBuiltOnce:
    def test_repeated_queries_reuse_the_same_graph(self, sample_tree: GedcomDocument) -> None:
        # The reason FamilyGraph is an object rather than a free
        # function: a 20k-person tree must not be re-walked per query.
        graph = FamilyGraph(sample_tree)
        first = graph.shortest_path(person(sample_tree, "@I1@"), person(sample_tree, "@I4@"))
        second = graph.shortest_path(person(sample_tree, "@I1@"), person(sample_tree, "@I4@"))
        assert trace(first) == trace(second)

    def test_empty_document(self, build_document: BuildDocument) -> None:
        graph = FamilyGraph(build_document(["0 HEAD", "0 TRLR"]))
        assert graph.components() == []
