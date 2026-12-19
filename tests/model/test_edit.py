"""Tests for piast.model.edit: the primitives every typed setter writes through."""

from __future__ import annotations

from piast.model.edit import insert_child, remove_children, retain_children, set_field, set_value
from piast.parser.node import GedcomNode
from piast.parser.tokenizer import tokenize
from piast.parser.tree_builder import build_tree


def _record(*lines: str) -> GedcomNode:
    """The first record of a tree built from ``lines``."""
    return build_tree(tokenize(lines)).children[0]


def _shape(node: GedcomNode) -> list[tuple[str, str | None]]:
    return [(child.tag, child.value) for child in node.children]


class TestInsertChild:
    def test_joins_the_last_line_of_its_own_kind(self) -> None:
        record = _record("0 @F1@ FAM", "1 CHIL @I1@", "1 CHIL @I2@", "1 NOTE x")
        insert_child(record, "CHIL", "@I3@")
        assert _shape(record) == [
            ("CHIL", "@I1@"),
            ("CHIL", "@I2@"),
            ("CHIL", "@I3@"),
            ("NOTE", "x"),
        ]

    def test_a_tag_seen_for_the_first_time_goes_last(self) -> None:
        record = _record("0 @I1@ INDI", "1 NAME Jan", "1 SEX M")
        insert_child(record, "BIRT")
        assert _shape(record) == [("NAME", "Jan"), ("SEX", "M"), ("BIRT", None)]

    def test_never_lands_after_the_trailer(self) -> None:
        root = build_tree(tokenize(["0 HEAD", "0 TRLR"]))
        insert_child(root, "INDI", xref_id="@I1@")
        assert [child.tag for child in root.children] == ["HEAD", "INDI", "TRLR"]

    def test_new_record_joins_records_of_its_kind_not_the_end(self) -> None:
        root = build_tree(
            tokenize(["0 HEAD", "0 @I1@ INDI", "0 @F1@ FAM", "0 TRLR"])
        )
        insert_child(root, "INDI", xref_id="@I2@")
        assert [child.xref_id for child in root.children] == [
            None,
            "@I1@",
            "@I2@",
            "@F1@",
            None,
        ]

    def test_node_is_wired_into_the_tree(self) -> None:
        record = _record("0 @I1@ INDI")
        node = insert_child(record, "SEX", "F")
        assert node.parent is record
        assert node.level == 1
        assert node.children == []
        assert record.children == [node]

    def test_record_gets_its_xref(self) -> None:
        root = build_tree(tokenize(["0 HEAD"]))
        node = insert_child(root, "FAM", xref_id="@F9@")
        assert (node.level, node.xref_id, node.value) == (0, "@F9@", None)


class TestSetField:
    def test_creates_the_line_when_absent(self) -> None:
        record = _record("0 @I1@ INDI", "1 NAME Jan")
        node = set_field(record, "SEX", "M")
        assert node is not None and node.value == "M"
        assert _shape(record) == [("NAME", "Jan"), ("SEX", "M")]

    def test_overwrites_the_first_in_place(self) -> None:
        record = _record("0 @I1@ INDI", "1 SEX M", "1 NAME Jan", "1 SEX F")
        set_field(record, "SEX", "U")
        assert _shape(record) == [("SEX", "U"), ("NAME", "Jan"), ("SEX", "F")]

    def test_new_value_drops_what_described_the_old_one(self) -> None:
        # A MAP under PLAC locates *that* place; kept under a new name it
        # would put the new place at the old one's coordinates.
        event = _record("0 BIRT", "1 PLAC Kraków", "2 MAP", "3 LATI N50.06", "3 LONG E19.94")
        node = set_field(event, "PLAC", "Poznań")
        assert node is not None and node.children == []

    def test_same_value_keeps_everything(self) -> None:
        event = _record("0 BIRT", "1 PLAC Kraków", "2 MAP", "3 LATI N50.06", "3 LONG E19.94")
        node = set_field(event, "PLAC", "Kraków")
        assert node is not None and [child.tag for child in node.children] == ["MAP"]

    def test_none_removes_every_line_of_the_tag(self) -> None:
        # Removing only the first would let a duplicate surface as the
        # getter's answer, so "set to None" would not read back as None.
        record = _record("0 BIRT", "1 DATE 1900", "1 PLAC X", "1 DATE 1901")
        assert set_field(record, "DATE", None) is None
        assert _shape(record) == [("PLAC", "X")]

    def test_none_on_an_absent_line_changes_nothing(self) -> None:
        record = _record("0 BIRT", "1 PLAC X")
        set_field(record, "DATE", None)
        assert _shape(record) == [("PLAC", "X")]


class TestRemoveChildren:
    def test_by_tag(self) -> None:
        record = _record("0 @I1@ INDI", "1 FAMS @F1@", "1 NAME Jan", "1 FAMS @F2@")
        remove_children(record, "FAMS")
        assert _shape(record) == [("NAME", "Jan")]

    def test_by_tag_and_value(self) -> None:
        record = _record("0 @I1@ INDI", "1 FAMS @F1@", "1 FAMC @F1@", "1 FAMS @F2@", "1 FAMS @F1@")
        remove_children(record, "FAMS", "@F1@")
        assert _shape(record) == [("FAMC", "@F1@"), ("FAMS", "@F2@")]

    def test_removed_nodes_are_detached(self) -> None:
        record = _record("0 @I1@ INDI", "1 FAMS @F1@")
        removed = record.children[0]
        remove_children(record, "FAMS")
        assert removed.parent is None


class TestSetValueAndRetain:
    def test_set_value(self) -> None:
        record = _record("0 @I1@ INDI", "1 NAME Jan")
        set_value(record.children[0], "Living")
        assert _shape(record) == [("NAME", "Living")]

    def test_retain_children_keeps_order_and_detaches_the_rest(self) -> None:
        record = _record("0 @I1@ INDI", "1 NAME Jan", "1 BIRT", "1 SEX M")
        birth = record.children[1]
        retain_children(record, lambda child: child.tag != "BIRT")
        assert _shape(record) == [("NAME", "Jan"), ("SEX", "M")]
        assert birth.parent is None
