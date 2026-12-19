"""Tests for piast.analysis.kinship: shared ancestry between two people."""

from __future__ import annotations

from piast.analysis.kinship import common_ancestors, most_recent_common_ancestors
from piast.analysis.sets import IndividualSet
from piast.model.document import GedcomDocument
from piast.model.individual import Individual
from tests.conftest import BuildDocument


def person(document: GedcomDocument, xref_id: str) -> Individual:
    resolved = document.get_typed(xref_id, Individual)
    assert resolved is not None, f"fixture has no {xref_id}"
    return resolved


def ids(individuals: IndividualSet) -> list[str]:
    return sorted(member.xref_id for member in individuals)


class TestCommonAncestors:
    def test_siblings_share_their_parents_and_grandparents(
        self, sample_tree: GedcomDocument
    ) -> None:
        shared = common_ancestors(person(sample_tree, "@I1@"), person(sample_tree, "@I6@"))
        assert ids(shared) == ["@I2@", "@I3@", "@I4@", "@I5@"]

    def test_the_adoptive_line_is_not_shared(self, sample_tree: GedcomDocument) -> None:
        # @I11@ is @I1@'s adoptive father and nothing to @I6@.
        shared = common_ancestors(person(sample_tree, "@I1@"), person(sample_tree, "@I6@"))
        assert "@I11@" not in shared

    def test_a_parent_is_a_common_ancestor_of_themselves_and_their_child(
        self, sample_tree: GedcomDocument
    ) -> None:
        # Each person counts as their own most recent ancestor, which is
        # what makes the answer for a parent and child the parent rather
        # than the grandparent.
        shared = common_ancestors(person(sample_tree, "@I2@"), person(sample_tree, "@I1@"))
        assert "@I2@" in shared

    def test_unrelated_people_share_nobody(self, sample_tree: GedcomDocument) -> None:
        shared = common_ancestors(person(sample_tree, "@I1@"), person(sample_tree, "@I12@"))
        assert len(shared) == 0

    def test_a_person_with_themselves_is_their_own_ancestry(
        self, sample_tree: GedcomDocument
    ) -> None:
        shared = common_ancestors(person(sample_tree, "@I1@"), person(sample_tree, "@I1@"))
        assert ids(shared) == ["@I11@", "@I1@", "@I2@", "@I3@", "@I4@", "@I5@"]

    def test_pedigree_filter_restricts_the_lines_walked(
        self, sample_tree: GedcomDocument
    ) -> None:
        both = common_ancestors(
            person(sample_tree, "@I1@"), person(sample_tree, "@I1@"), pedigree={"birth"}
        )
        assert "@I11@" not in both

    def test_generations_limit(self, sample_tree: GedcomDocument) -> None:
        shared = common_ancestors(
            person(sample_tree, "@I1@"), person(sample_tree, "@I6@"), generations=1
        )
        assert ids(shared) == ["@I2@", "@I3@"]

    def test_result_supports_set_algebra(self, sample_tree: GedcomDocument) -> None:
        shared = common_ancestors(person(sample_tree, "@I1@"), person(sample_tree, "@I6@"))
        assert isinstance(shared, IndividualSet)
        assert ids(shared - [person(sample_tree, "@I2@")]) == ["@I3@", "@I4@", "@I5@"]


class TestMostRecentCommonAncestors:
    def test_siblings_meet_at_both_parents(self, sample_tree: GedcomDocument) -> None:
        # Two of them, and that is not a defect: a couple are equally
        # recent common ancestors of their children.
        found = most_recent_common_ancestors(
            person(sample_tree, "@I1@"), person(sample_tree, "@I6@")
        )
        assert ids(found) == ["@I2@", "@I3@"]

    def test_parent_and_child_meet_at_the_parent(self, sample_tree: GedcomDocument) -> None:
        found = most_recent_common_ancestors(
            person(sample_tree, "@I2@"), person(sample_tree, "@I1@")
        )
        assert ids(found) == ["@I2@"]

    def test_cousins_meet_at_their_grandparents(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                "0 @IGF@ INDI",
                "1 FAMS @F1@",
                "0 @IGM@ INDI",
                "1 FAMS @F1@",
                "0 @IA@ INDI",
                "1 FAMC @F1@",
                "1 FAMS @F2@",
                "0 @IB@ INDI",
                "1 FAMC @F1@",
                "1 FAMS @F3@",
                "0 @ICOUSIN1@ INDI",
                "1 FAMC @F2@",
                "0 @ICOUSIN2@ INDI",
                "1 FAMC @F3@",
                "0 @F1@ FAM",
                "1 HUSB @IGF@",
                "1 WIFE @IGM@",
                "1 CHIL @IA@",
                "1 CHIL @IB@",
                "0 @F2@ FAM",
                "1 HUSB @IA@",
                "1 CHIL @ICOUSIN1@",
                "0 @F3@ FAM",
                "1 HUSB @IB@",
                "1 CHIL @ICOUSIN2@",
            ]
        )
        found = most_recent_common_ancestors(
            person(doc, "@ICOUSIN1@"), person(doc, "@ICOUSIN2@")
        )
        assert ids(found) == ["@IGF@", "@IGM@"]

    def test_a_more_distant_shared_ancestor_is_not_the_most_recent(
        self, sample_tree: GedcomDocument
    ) -> None:
        found = most_recent_common_ancestors(
            person(sample_tree, "@I1@"), person(sample_tree, "@I6@")
        )
        assert "@I4@" not in found and "@I5@" not in found

    def test_unrelated_people_have_none(self, sample_tree: GedcomDocument) -> None:
        found = most_recent_common_ancestors(
            person(sample_tree, "@I1@"), person(sample_tree, "@I12@")
        )
        assert len(found) == 0

    def test_pedigree_collapse_reports_the_nearest_of_each_line(
        self, build_document: BuildDocument
    ) -> None:
        # Half-siblings through the father, whose own parents are
        # therefore *also* common ancestors — but not the most recent.
        doc = build_document(
            [
                "0 @IGF@ INDI",
                "1 FAMS @F0@",
                "0 @IDAD@ INDI",
                "1 FAMC @F0@",
                "1 FAMS @F1@",
                "1 FAMS @F2@",
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @I2@ INDI",
                "1 FAMC @F2@",
                "0 @F0@ FAM",
                "1 HUSB @IGF@",
                "1 CHIL @IDAD@",
                "0 @F1@ FAM",
                "1 HUSB @IDAD@",
                "1 CHIL @I1@",
                "0 @F2@ FAM",
                "1 HUSB @IDAD@",
                "1 CHIL @I2@",
            ]
        )
        assert ids(common_ancestors(person(doc, "@I1@"), person(doc, "@I2@"))) == [
            "@IDAD@",
            "@IGF@",
        ]
        assert ids(most_recent_common_ancestors(person(doc, "@I1@"), person(doc, "@I2@"))) == [
            "@IDAD@"
        ]

    def test_a_cycle_in_corrupt_data_terminates(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "1 FAMS @F1@",
                "0 @F1@ FAM",
                "1 HUSB @I1@",
                "1 CHIL @I1@",
            ]
        )
        found = most_recent_common_ancestors(person(doc, "@I1@"), person(doc, "@I1@"))
        assert ids(found) == ["@I1@"]
