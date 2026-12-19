"""Tests for piast.analysis.sets: order-preserving sets of individuals."""

from __future__ import annotations

import pytest

from piast.analysis.sets import IndividualSet
from piast.model.document import GedcomDocument
from piast.model.individual import Individual


def people(document: GedcomDocument, *xref_ids: str) -> list[Individual]:
    """The individuals with the given xrefs, in the order asked for."""
    resolved = []
    for xref_id in xref_ids:
        person = document.get_typed(xref_id, Individual)
        assert person is not None, f"fixture has no {xref_id}"
        resolved.append(person)
    return resolved


def ids(individuals: IndividualSet) -> list[str]:
    """The xrefs of ``individuals``, in iteration order."""
    return [person.xref_id for person in individuals]


class TestConstruction:
    def test_preserves_insertion_order(self, sample_tree: GedcomDocument) -> None:
        # Not sorted, not arbitrary: BFS order out of ancestors() is
        # meaningful (closest generation first) and must survive.
        assert ids(IndividualSet(people(sample_tree, "@I5@", "@I1@", "@I3@"))) == [
            "@I5@",
            "@I1@",
            "@I3@",
        ]

    def test_duplicates_collapse_keeping_first_position(
        self, sample_tree: GedcomDocument
    ) -> None:
        members = people(sample_tree, "@I1@", "@I2@", "@I1@")
        assert ids(IndividualSet(members)) == ["@I1@", "@I2@"]

    def test_empty_by_default(self) -> None:
        assert len(IndividualSet()) == 0
        assert list(IndividualSet()) == []

    def test_accepts_a_generator(self, sample_tree: GedcomDocument) -> None:
        result = IndividualSet(p for p in sample_tree.individuals if p.sex == "F")
        assert ids(result) == ["@I3@", "@I5@", "@I6@", "@I7@", "@I9@", "@I13@"]

    def test_is_iterable_more_than_once(self, sample_tree: GedcomDocument) -> None:
        result = IndividualSet(people(sample_tree, "@I1@", "@I2@"))
        assert ids(result) == ids(result)

    def test_identity_is_the_xref_not_the_wrapper_object(
        self, sample_tree: GedcomDocument
    ) -> None:
        # Two wrappers around the same record are the same person; a set
        # keyed on object identity would keep both.
        node = sample_tree.get_typed("@I1@", Individual)
        assert node is not None
        duplicate = Individual(node.raw_node, sample_tree)
        assert duplicate is not node
        assert len(IndividualSet([node, duplicate])) == 1

    def test_the_first_wrapper_of_a_duplicate_is_the_one_kept(
        self, sample_tree: GedcomDocument
    ) -> None:
        # "First wins", consistently with child_by_tag/name/birth
        # elsewhere in the model. Only observable through distinct
        # wrappers around one record, since a document hands out one
        # canonical object per xref — but the rule has to hold, or the
        # ordering guarantee is the only thing left of it.
        first = sample_tree.get_typed("@I1@", Individual)
        assert first is not None
        second = Individual(first.raw_node, sample_tree)
        (kept,) = IndividualSet([first, second])
        assert kept is first


class TestMembership:
    def test_contains_individual(self, sample_tree: GedcomDocument) -> None:
        (jan, piotr) = people(sample_tree, "@I1@", "@I2@")
        result = IndividualSet([jan])
        assert jan in result
        assert piotr not in result

    def test_contains_xref_string(self, sample_tree: GedcomDocument) -> None:
        result = IndividualSet(people(sample_tree, "@I1@"))
        assert "@I1@" in result
        assert "@I2@" not in result

    def test_unrelated_type_is_not_a_member(self, sample_tree: GedcomDocument) -> None:
        result = IndividualSet(people(sample_tree, "@I1@"))
        assert sample_tree.get("@F1@") not in result
        assert 42 not in result


class TestSetAlgebra:
    """The point of the class: ``ancestors(X) - ancestors(Y)`` and friends."""

    def test_union_keeps_left_order_then_new_members(
        self, sample_tree: GedcomDocument
    ) -> None:
        left = IndividualSet(people(sample_tree, "@I1@", "@I2@"))
        right = IndividualSet(people(sample_tree, "@I2@", "@I3@"))
        assert ids(left | right) == ["@I1@", "@I2@", "@I3@"]

    def test_intersection_keeps_left_order(self, sample_tree: GedcomDocument) -> None:
        left = IndividualSet(people(sample_tree, "@I1@", "@I2@", "@I3@"))
        right = IndividualSet(people(sample_tree, "@I3@", "@I2@"))
        assert ids(left & right) == ["@I2@", "@I3@"]

    def test_difference_keeps_left_order(self, sample_tree: GedcomDocument) -> None:
        left = IndividualSet(people(sample_tree, "@I1@", "@I2@", "@I3@"))
        right = IndividualSet(people(sample_tree, "@I2@"))
        assert ids(left - right) == ["@I1@", "@I3@"]

    def test_symmetric_difference(self, sample_tree: GedcomDocument) -> None:
        left = IndividualSet(people(sample_tree, "@I1@", "@I2@"))
        right = IndividualSet(people(sample_tree, "@I2@", "@I3@"))
        assert sorted(ids(left ^ right)) == ["@I1@", "@I3@"]

    def test_operators_accept_a_plain_list(self, sample_tree: GedcomDocument) -> None:
        # ancestors()/descendants() return lists; requiring the caller to
        # wrap the right-hand side would defeat the purpose.
        jan = people(sample_tree, "@I1@")[0]
        ewa = people(sample_tree, "@I6@")[0]
        only_jans = IndividualSet(jan.ancestors()) - ewa.ancestors()
        assert ids(only_jans) == ["@I11@"]

    def test_operands_are_not_mutated(self, sample_tree: GedcomDocument) -> None:
        left = IndividualSet(people(sample_tree, "@I1@", "@I2@"))
        right = IndividualSet(people(sample_tree, "@I2@", "@I3@"))
        _ = left | right, left & right, left - right, left ^ right
        assert ids(left) == ["@I1@", "@I2@"]
        assert ids(right) == ["@I2@", "@I3@"]

    def test_disjoint_intersection_is_empty(self, sample_tree: GedcomDocument) -> None:
        left = IndividualSet(people(sample_tree, "@I1@"))
        right = IndividualSet(people(sample_tree, "@I2@"))
        assert len(left & right) == 0

    def test_ancestor_intersection_finds_common_ancestors(
        self, sample_tree: GedcomDocument
    ) -> None:
        # The motivating use case from the TODO, on real graph output:
        # Jan and his sister Ewa share the birth line but not the
        # adoptive one.
        (jan, ewa) = people(sample_tree, "@I1@", "@I6@")
        shared = IndividualSet(jan.ancestors()) & IndividualSet(ewa.ancestors())
        assert sorted(ids(shared)) == ["@I2@", "@I3@", "@I4@", "@I5@"]


class TestComparison:
    def test_equality_ignores_order(self, sample_tree: GedcomDocument) -> None:
        left = IndividualSet(people(sample_tree, "@I1@", "@I2@"))
        right = IndividualSet(people(sample_tree, "@I2@", "@I1@"))
        assert left == right

    def test_differing_membership_is_not_equal(self, sample_tree: GedcomDocument) -> None:
        left = IndividualSet(people(sample_tree, "@I1@", "@I2@"))
        right = IndividualSet(people(sample_tree, "@I1@", "@I3@"))
        assert left != right

    def test_subset_operator(self, sample_tree: GedcomDocument) -> None:
        small = IndividualSet(people(sample_tree, "@I1@"))
        big = IndividualSet(people(sample_tree, "@I1@", "@I2@"))
        assert small <= big
        assert not big <= small

    def test_is_not_equal_to_a_plain_list_of_the_same_people(
        self, sample_tree: GedcomDocument
    ) -> None:
        members = people(sample_tree, "@I1@")
        assert IndividualSet(members) != members

    def test_is_unhashable(self, sample_tree: GedcomDocument) -> None:
        # Contents can differ while xref keys stay equal, so hashing it
        # would be a bug waiting to happen; be loud about it.
        with pytest.raises(TypeError):
            hash(IndividualSet(people(sample_tree, "@I1@")))


class TestRepr:
    def test_repr_names_the_class_and_its_members(
        self, sample_tree: GedcomDocument
    ) -> None:
        result = repr(IndividualSet(people(sample_tree, "@I1@", "@I2@")))
        assert "IndividualSet" in result
        assert "@I1@" in result and "@I2@" in result

    def test_empty_repr(self) -> None:
        assert repr(IndividualSet()) == "IndividualSet([])"
