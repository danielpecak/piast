"""Tests for piast.analysis.components: islands, and cutting a tree in two."""

from __future__ import annotations

from piast.analysis.components import connected_components
from piast.analysis.sets import IndividualSet
from piast.model.document import GedcomDocument
from piast.model.family import Family
from piast.model.individual import Individual
from tests.conftest import BuildDocument


def person(document: GedcomDocument, xref_id: str) -> Individual:
    resolved = document.get_typed(xref_id, Individual)
    assert resolved is not None, f"fixture has no {xref_id}"
    return resolved


def family(document: GedcomDocument, xref_id: str) -> Family:
    resolved = document.get_typed(xref_id, Family)
    assert resolved is not None, f"fixture has no {xref_id}"
    return resolved


def id_sets(components: list[IndividualSet]) -> list[set[str]]:
    return [{member.xref_id for member in component} for component in components]


class TestConnectedComponents:
    def test_finds_the_main_tree_and_the_disconnected_island(
        self, sample_tree: GedcomDocument
    ) -> None:
        assert id_sets(connected_components(sample_tree)) == [
            {f"@I{n}@" for n in range(1, 12)},
            {"@I12@", "@I13@"},
        ]

    def test_components_are_returned_in_document_order_of_their_first_member(
        self, sample_tree: GedcomDocument
    ) -> None:
        components = connected_components(sample_tree)
        assert [next(iter(component)).xref_id for component in components] == [
            "@I1@",
            "@I12@",
        ]

    def test_every_individual_lands_in_exactly_one_component(
        self, sample_tree: GedcomDocument
    ) -> None:
        components = connected_components(sample_tree)
        found = [member.xref_id for component in components for member in component]
        assert sorted(found) == sorted(p.xref_id for p in sample_tree.individuals)
        assert len(found) == len(set(found))

    def test_relatives_are_reached_sideways_not_only_up_and_down(
        self, sample_tree: GedcomDocument
    ) -> None:
        # An in-law such as @I9@ is neither ancestor nor descendant of
        # @I1@, yet belongs to the same island.
        (main,) = [c for c in connected_components(sample_tree) if "@I1@" in c]
        assert "@I9@" in main

    def test_siblings_are_connected_through_a_parentless_family(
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
        assert id_sets(connected_components(doc)) == [{"@I1@", "@I2@"}]

    def test_person_without_any_family_is_their_own_component(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "0 @I2@ INDI"])
        assert id_sets(connected_components(doc)) == [{"@I1@"}, {"@I2@"}]

    def test_document_without_individuals(self, build_document: BuildDocument) -> None:
        assert connected_components(build_document(["0 HEAD", "0 TRLR"])) == []

    def test_dangling_pointers_do_not_connect_anything(
        self, build_document: BuildDocument
    ) -> None:
        # Both point at a family that does not exist; they are not
        # thereby related.
        doc = build_document(
            ["0 @I1@ INDI", "1 FAMS @FX@", "0 @I2@ INDI", "1 FAMS @FX@"]
        )
        assert id_sets(connected_components(doc)) == [{"@I1@"}, {"@I2@"}]

    def test_returns_individual_sets(self, sample_tree: GedcomDocument) -> None:
        components = connected_components(sample_tree)
        assert all(isinstance(component, IndividualSet) for component in components)


class TestCuttingAPerson:
    def test_removing_a_person_splits_the_tree(self, sample_tree: GedcomDocument) -> None:
        # @I2@ is the only link between his parents (@I4@/@I5@) and the
        # rest of the tree: cut him out and that branch falls off.
        components = connected_components(
            sample_tree, exclude_individuals=[person(sample_tree, "@I2@")]
        )
        assert id_sets(components) == [
            {"@I1@", "@I3@", "@I6@", "@I7@", "@I8@", "@I9@", "@I10@", "@I11@"},
            {"@I4@", "@I5@"},
            {"@I12@", "@I13@"},
        ]

    def test_the_removed_person_is_in_no_component(
        self, sample_tree: GedcomDocument
    ) -> None:
        components = connected_components(
            sample_tree, exclude_individuals=[person(sample_tree, "@I2@")]
        )
        assert all("@I2@" not in component for component in components)

    def test_removing_a_leaf_person_does_not_split_anything(
        self, sample_tree: GedcomDocument
    ) -> None:
        components = connected_components(
            sample_tree, exclude_individuals=[person(sample_tree, "@I10@")]
        )
        assert len(components) == 2

    def test_removing_several_people_at_once(self, sample_tree: GedcomDocument) -> None:
        components = connected_components(
            sample_tree,
            exclude_individuals=[person(sample_tree, "@I1@"), person(sample_tree, "@I8@")],
        )
        # Without Jan and his son, his wife and daughter-in-law's line
        # falls apart into separate pieces.
        assert id_sets(components) == [
            {"@I2@", "@I3@", "@I6@", "@I4@", "@I5@"},
            {"@I7@"},
            {"@I9@", "@I10@"},
            {"@I11@"},
            {"@I12@", "@I13@"},
        ]


class TestCuttingAFamily:
    def test_removing_a_family_detaches_everyone_who_only_hung_from_it(
        self, sample_tree: GedcomDocument
    ) -> None:
        components = connected_components(
            sample_tree, exclude_families=[family(sample_tree, "@F1@")]
        )
        assert id_sets(components) == [
            {"@I1@", "@I7@", "@I8@", "@I9@", "@I10@", "@I11@"},
            {"@I2@", "@I4@", "@I5@"},
            {"@I3@"},
            {"@I6@"},
            {"@I12@", "@I13@"},
        ]

    def test_removing_a_family_keeps_its_members(self, sample_tree: GedcomDocument) -> None:
        # Cutting the family removes the relationship, not the people.
        components = connected_components(
            sample_tree, exclude_families=[family(sample_tree, "@F1@")]
        )
        found = {member.xref_id for component in components for member in component}
        assert {"@I1@", "@I2@", "@I3@", "@I6@"} <= found


class TestCuttingASingleLink:
    def test_cutting_one_person_family_link_leaves_the_family_intact(
        self, sample_tree: GedcomDocument
    ) -> None:
        # Only Jan's tie to his birth family is cut; his parents and
        # sister stay connected to each other through @F1@.
        components = connected_components(
            sample_tree,
            exclude_links=[(person(sample_tree, "@I1@"), family(sample_tree, "@F1@"))],
        )
        assert id_sets(components) == [
            {"@I1@", "@I7@", "@I8@", "@I9@", "@I10@", "@I11@"},
            {"@I2@", "@I3@", "@I6@", "@I4@", "@I5@"},
            {"@I12@", "@I13@"},
        ]

    def test_the_cut_is_symmetric(self, sample_tree: GedcomDocument) -> None:
        # Reaching @I1@ *from* @F1@ must be blocked too, not just the
        # walk that starts at @I1@ — otherwise the seed order decides
        # whether the tree splits.
        components = connected_components(
            sample_tree,
            exclude_individuals=[person(sample_tree, "@I11@")],
            exclude_links=[(person(sample_tree, "@I1@"), family(sample_tree, "@F1@"))],
        )
        (parents,) = [c for c in components if "@I2@" in c]
        assert "@I1@" not in parents

    def test_cutting_a_redundant_link_changes_nothing(
        self, build_document: BuildDocument
    ) -> None:
        # Endogamy: @I1@ and @I2@ are siblings (@F1@) who also married
        # each other (@F2@). Cutting one of the two ties leaves them
        # connected through the other, which is exactly what a "how many
        # independent connections" question is about.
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
        components = connected_components(
            doc, exclude_links=[(person(doc, "@I1@"), family(doc, "@F2@"))]
        )
        assert id_sets(components) == [{"@I1@", "@I2@"}]

    def test_cutting_the_only_link_of_a_leaf_detaches_it(
        self, sample_tree: GedcomDocument
    ) -> None:
        # @I10@ hangs off @F4@ and nothing else.
        components = connected_components(
            sample_tree,
            exclude_links=[(person(sample_tree, "@I10@"), family(sample_tree, "@F4@"))],
        )
        assert {"@I10@"} in id_sets(components)
