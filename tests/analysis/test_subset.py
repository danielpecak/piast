"""Tests for piast.analysis.subset: pedigree and hourglass selections."""

from __future__ import annotations

import pytest

from piast.analysis.sets import IndividualSet
from piast.analysis.subset import direct_ancestors, hourglass
from piast.model.document import GedcomDocument
from piast.model.individual import Individual
from tests.conftest import BuildDocument


def person(document: GedcomDocument, xref_id: str) -> Individual:
    resolved = document.get_typed(xref_id, Individual)
    assert resolved is not None, f"fixture has no {xref_id}"
    return resolved


def ids(individuals: IndividualSet) -> list[str]:
    return [member.xref_id for member in individuals]


class TestDirectAncestors:
    def test_includes_root_first_then_generations_outward(
        self, sample_tree: GedcomDocument
    ) -> None:
        result = direct_ancestors(person(sample_tree, "@I1@"))
        assert ids(result) == ["@I1@", "@I2@", "@I3@", "@I11@", "@I4@", "@I5@"]

    def test_excludes_siblings_and_spouses(self, sample_tree: GedcomDocument) -> None:
        # The whole point of "direct": Jan's sister @I6@ and wife @I7@
        # are relatives, but not ancestors.
        result = direct_ancestors(person(sample_tree, "@I1@"))
        assert "@I6@" not in result
        assert "@I7@" not in result

    def test_excludes_descendants(self, sample_tree: GedcomDocument) -> None:
        result = direct_ancestors(person(sample_tree, "@I1@"))
        assert "@I8@" not in result

    def test_pedigree_filter_drops_the_adoptive_line(
        self, sample_tree: GedcomDocument
    ) -> None:
        result = direct_ancestors(person(sample_tree, "@I1@"), pedigree={"birth"})
        assert ids(result) == ["@I1@", "@I2@", "@I3@", "@I4@", "@I5@"]

    def test_generations_limit(self, sample_tree: GedcomDocument) -> None:
        result = direct_ancestors(person(sample_tree, "@I1@"), 1)
        assert ids(result) == ["@I1@", "@I2@", "@I3@", "@I11@"]

    def test_generations_zero_is_root_alone(self, sample_tree: GedcomDocument) -> None:
        assert ids(direct_ancestors(person(sample_tree, "@I1@"), 0)) == ["@I1@"]

    def test_without_root(self, sample_tree: GedcomDocument) -> None:
        result = direct_ancestors(person(sample_tree, "@I1@"), 1, include_root=False)
        assert ids(result) == ["@I2@", "@I3@", "@I11@"]

    def test_root_without_parents_is_returned_alone(
        self, sample_tree: GedcomDocument
    ) -> None:
        assert ids(direct_ancestors(person(sample_tree, "@I4@"))) == ["@I4@"]

    def test_root_without_parents_and_without_root_is_empty(
        self, sample_tree: GedcomDocument
    ) -> None:
        result = direct_ancestors(person(sample_tree, "@I4@"), include_root=False)
        assert len(result) == 0

    def test_negative_generations_raises(self, sample_tree: GedcomDocument) -> None:
        with pytest.raises(ValueError):
            direct_ancestors(person(sample_tree, "@I1@"), -1)

    def test_result_supports_set_algebra(self, sample_tree: GedcomDocument) -> None:
        jan = direct_ancestors(person(sample_tree, "@I1@"))
        ewa = direct_ancestors(person(sample_tree, "@I6@"))
        assert sorted(ids(jan - ewa)) == ["@I11@", "@I1@"]
        assert sorted(ids(jan & ewa)) == ["@I2@", "@I3@", "@I4@", "@I5@"]

    def test_pedigree_collapse_lists_a_shared_ancestor_once(
        self, build_document: BuildDocument
    ) -> None:
        # Cousins marrying: @I1@ reaches @ISHARED@ through both parents.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @F1@ FAM",
                "1 HUSB @IF@",
                "1 WIFE @IM@",
                "1 CHIL @I1@",
                "0 @IF@ INDI",
                "1 FAMS @F1@",
                "1 FAMC @F2@",
                "0 @IM@ INDI",
                "1 FAMS @F1@",
                "1 FAMC @F2@",
                "0 @F2@ FAM",
                "1 HUSB @ISHARED@",
                "1 CHIL @IF@",
                "1 CHIL @IM@",
                "0 @ISHARED@ INDI",
                "1 FAMS @F2@",
            ]
        )
        result = direct_ancestors(person(doc, "@I1@"))
        assert ids(result) == ["@I1@", "@IF@", "@IM@", "@ISHARED@"]


class TestHourglass:
    def test_root_then_ancestors_then_descendants(
        self, sample_tree: GedcomDocument
    ) -> None:
        result = hourglass(person(sample_tree, "@I1@"))
        assert ids(result) == [
            "@I1@",
            "@I2@",
            "@I3@",
            "@I11@",
            "@I4@",
            "@I5@",
            "@I8@",
            "@I10@",
        ]

    def test_excludes_spouses_and_siblings(self, sample_tree: GedcomDocument) -> None:
        # An hourglass is one person's two cones; the spouses that made
        # the descendants possible (@I7@, @I9@) are not on either cone.
        result = hourglass(person(sample_tree, "@I1@"))
        assert "@I7@" not in result
        assert "@I9@" not in result
        assert "@I6@" not in result

    def test_generation_limits_apply_independently(
        self, sample_tree: GedcomDocument
    ) -> None:
        result = hourglass(
            person(sample_tree, "@I1@"),
            ancestor_generations=1,
            descendant_generations=2,
        )
        assert ids(result) == ["@I1@", "@I2@", "@I3@", "@I11@", "@I8@", "@I10@"]

    def test_both_limits_zero_is_root_alone(self, sample_tree: GedcomDocument) -> None:
        result = hourglass(
            person(sample_tree, "@I1@"), ancestor_generations=0, descendant_generations=0
        )
        assert ids(result) == ["@I1@"]

    def test_pedigree_filter_applies_to_both_cones(
        self, sample_tree: GedcomDocument
    ) -> None:
        result = hourglass(person(sample_tree, "@I1@"), pedigree={"birth"})
        assert "@I11@" not in result
        assert "@I8@" in result

    def test_without_root(self, sample_tree: GedcomDocument) -> None:
        result = hourglass(person(sample_tree, "@I1@"), include_root=False)
        assert "@I1@" not in result
        assert "@I2@" in result and "@I8@" in result

    def test_person_with_neither_parents_nor_children_is_returned_alone(
        self, sample_tree: GedcomDocument
    ) -> None:
        # @I12@ has a spouse and nothing else — an hourglass with two
        # empty cones is still the person themselves.
        assert ids(hourglass(person(sample_tree, "@I12@"))) == ["@I12@"]

    def test_negative_generations_raises(self, sample_tree: GedcomDocument) -> None:
        with pytest.raises(ValueError):
            hourglass(person(sample_tree, "@I1@"), descendant_generations=-1)

    def test_person_on_both_cones_is_listed_once(
        self, build_document: BuildDocument
    ) -> None:
        # Corrupt-but-real data: a cycle makes @I2@ both ancestor and
        # descendant of @I1@. The union must not double-count.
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
        assert ids(hourglass(person(doc, "@I1@"))) == ["@I1@", "@I2@"]
