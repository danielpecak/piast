"""Tests for piast.parser.node.GedcomNode."""

from __future__ import annotations

import pytest

from piast.parser.node import GedcomNode


class TestInit:
    def test_stores_level_tag_value_xref(self) -> None:
        node = GedcomNode(level=1, tag="NAME", value="John /Doe/", xref_id=None)
        assert node.level == 1
        assert node.tag == "NAME"
        assert node.value == "John /Doe/"
        assert node.xref_id is None

    def test_defaults_value_xref_parent_to_none(self) -> None:
        node = GedcomNode(level=0, tag="HEAD")
        assert node.value is None
        assert node.xref_id is None
        assert node.parent is None

    def test_children_starts_empty(self) -> None:
        node = GedcomNode(level=0, tag="HEAD")
        assert node.children == []

    def test_record_defining_xref_id_has_no_value(self) -> None:
        node = GedcomNode(level=0, tag="INDI", xref_id="@I1@")
        assert node.xref_id == "@I1@"
        assert node.value is None

    def test_empty_string_value_distinct_from_none(self) -> None:
        with_value = GedcomNode(level=1, tag="NOTE", value="")
        without_value = GedcomNode(level=1, tag="NOTE", value=None)
        assert with_value.value == ""
        assert without_value.value is None


class TestSlots:
    def test_cannot_set_arbitrary_attribute(self) -> None:
        node = GedcomNode(level=0, tag="HEAD")
        with pytest.raises(AttributeError):
            node.custom_attr = "not allowed"  # type: ignore[attr-defined]


class TestAddChild:
    def test_appends_to_children(self) -> None:
        parent = GedcomNode(level=0, tag="INDI", xref_id="@I1@")
        child = GedcomNode(level=1, tag="NAME", value="John /Doe/")
        parent.add_child(child)
        assert parent.children == [child]

    def test_sets_child_parent(self) -> None:
        parent = GedcomNode(level=0, tag="INDI", xref_id="@I1@")
        child = GedcomNode(level=1, tag="SEX", value="M")
        parent.add_child(child)
        assert child.parent is parent

    def test_preserves_insertion_order(self) -> None:
        parent = GedcomNode(level=0, tag="INDI", xref_id="@I1@")
        first = GedcomNode(level=1, tag="NAME", value="John /Doe/")
        second = GedcomNode(level=1, tag="SEX", value="M")
        third = GedcomNode(level=1, tag="BIRT")
        parent.add_child(first)
        parent.add_child(second)
        parent.add_child(third)
        assert parent.children == [first, second, third]


class TestChildrenByTag:
    @staticmethod
    def _individual_with_two_names() -> GedcomNode:
        indi = GedcomNode(level=0, tag="INDI", xref_id="@I1@")
        indi.add_child(GedcomNode(level=1, tag="NAME", value="John /Doe/"))
        indi.add_child(GedcomNode(level=1, tag="SEX", value="M"))
        indi.add_child(GedcomNode(level=1, tag="NAME", value="Jack /Doe/"))
        return indi

    def test_returns_all_matches_in_document_order(self) -> None:
        indi = self._individual_with_two_names()
        names = indi.children_by_tag("NAME")
        assert [n.value for n in names] == ["John /Doe/", "Jack /Doe/"]

    def test_returns_empty_list_when_no_match(self) -> None:
        indi = self._individual_with_two_names()
        assert indi.children_by_tag("DEAT") == []

    def test_only_direct_children_not_grandchildren(self) -> None:
        indi = GedcomNode(level=0, tag="INDI", xref_id="@I1@")
        birt = GedcomNode(level=1, tag="BIRT")
        birt.add_child(GedcomNode(level=2, tag="DATE", value="1900"))
        indi.add_child(birt)
        assert indi.children_by_tag("DATE") == []
        assert birt.children_by_tag("DATE")[0].value == "1900"

    def test_is_case_sensitive(self) -> None:
        indi = GedcomNode(level=0, tag="INDI", xref_id="@I1@")
        indi.add_child(GedcomNode(level=1, tag="NAME", value="John /Doe/"))
        assert indi.children_by_tag("name") == []


class TestChildByTag:
    def test_returns_first_match(self) -> None:
        indi = GedcomNode(level=0, tag="INDI", xref_id="@I1@")
        first = GedcomNode(level=1, tag="NAME", value="John /Doe/")
        second = GedcomNode(level=1, tag="NAME", value="Jack /Doe/")
        indi.add_child(first)
        indi.add_child(second)
        assert indi.child_by_tag("NAME") is first

    def test_returns_none_when_absent(self) -> None:
        indi = GedcomNode(level=0, tag="INDI", xref_id="@I1@")
        assert indi.child_by_tag("DEAT") is None


class TestCopy:
    @staticmethod
    def _individual() -> GedcomNode:
        indi = GedcomNode(level=0, tag="INDI", xref_id="@I1@")
        indi.add_child(GedcomNode(level=1, tag="NAME", value="John /Doe/"))
        birt = GedcomNode(level=1, tag="BIRT")
        birt.add_child(GedcomNode(level=2, tag="DATE", value="1900"))
        birt.add_child(GedcomNode(level=2, tag="PLAC", value="Warsaw"))
        indi.add_child(birt)
        return indi

    def test_copies_every_field(self) -> None:
        node = GedcomNode(level=1, tag="NOTE", value="text", xref_id="@N1@")
        clone = node.copy()
        assert (clone.level, clone.tag, clone.value, clone.xref_id) == (
            1,
            "NOTE",
            "text",
            "@N1@",
        )

    def test_returns_a_different_object(self) -> None:
        node = GedcomNode(level=1, tag="SEX", value="M")
        assert node.copy() is not node

    def test_is_detached_from_the_original_tree(self) -> None:
        # The whole point of copying a record out of a document: the
        # clone must not drag its old parent along.
        parent = GedcomNode(level=-1, tag="ROOT")
        child = GedcomNode(level=0, tag="INDI", xref_id="@I1@")
        parent.add_child(child)
        clone = child.copy()
        assert clone.parent is None
        assert parent.children == [child]

    def test_copies_descendants_deeply(self) -> None:
        clone = self._individual().copy()
        birt = clone.child_by_tag("BIRT")
        assert birt is not None
        assert [c.value for c in birt.children] == ["1900", "Warsaw"]

    def test_children_are_new_objects_wired_to_the_clone(self) -> None:
        original = self._individual()
        clone = original.copy()
        assert clone.children[0] is not original.children[0]
        assert clone.children[0].parent is clone

    def test_editing_the_clone_leaves_the_original_alone(self) -> None:
        original = self._individual()
        clone = original.copy()
        clone.children.clear()
        birt = original.child_by_tag("BIRT")
        assert birt is not None
        birt.children[0].value = "changed"
        assert len(original.children) == 2
        clone_of_second = original.copy()
        assert clone_of_second.child_by_tag("BIRT") is not None

    def test_editing_the_original_leaves_the_clone_alone(self) -> None:
        original = self._individual()
        clone = original.copy()
        original.add_child(GedcomNode(level=1, tag="DEAT"))
        name = original.child_by_tag("NAME")
        assert name is not None
        name.value = "Jack /Doe/"
        assert clone.child_by_tag("DEAT") is None
        clone_name = clone.child_by_tag("NAME")
        assert clone_name is not None
        assert clone_name.value == "John /Doe/"

    def test_leaf_node_copies_to_a_childless_node(self) -> None:
        assert GedcomNode(level=1, tag="SEX", value="M").copy().children == []

    def test_deep_chain_survives(self) -> None:
        # Deliberately deeper than any real GEDCOM structure, to catch a
        # copy that only goes one or two levels down.
        node = GedcomNode(level=0, tag="INDI", xref_id="@I1@")
        deepest = node
        for level in range(1, 12):
            child = GedcomNode(level=level, tag=f"_L{level}")
            deepest.add_child(child)
            deepest = child
        clone = node.copy()
        walked = clone
        for level in range(1, 12):
            assert len(walked.children) == 1
            walked = walked.children[0]
            assert walked.tag == f"_L{level}"


class TestRepr:
    def test_includes_tag_and_level(self) -> None:
        node = GedcomNode(level=1, tag="SEX", value="M")
        text = repr(node)
        assert "SEX" in text
        assert "1" in text

    def test_includes_xref_id_when_present(self) -> None:
        node = GedcomNode(level=0, tag="INDI", xref_id="@I1@")
        assert "@I1@" in repr(node)
