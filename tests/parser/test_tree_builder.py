"""Tests for piast.parser.tree_builder.build_tree."""

from __future__ import annotations

import pytest

from piast.parser.tokenizer import GedcomLine
from piast.parser.tree_builder import build_tree


def _line(
    level: int, tag: str, value: str | None = None, xref_id: str | None = None
) -> GedcomLine:
    return GedcomLine(level=level, xref_id=xref_id, tag=tag, value=value)


class TestSyntheticRoot:
    def test_root_has_sentinel_level_and_tag(self) -> None:
        root = build_tree([_line(0, "HEAD")])
        assert root.level == -1
        assert root.tag == "ROOT"
        assert root.xref_id is None
        assert root.parent is None

    def test_empty_input_returns_root_without_children(self) -> None:
        root = build_tree([])
        assert root.children == []


class TestFlatStructure:
    def test_multiple_top_level_records_are_siblings(self) -> None:
        lines = [_line(0, "HEAD"), _line(0, "INDI", xref_id="@I1@"), _line(0, "TRLR")]
        root = build_tree(lines)
        assert [c.tag for c in root.children] == ["HEAD", "INDI", "TRLR"]
        assert all(c.parent is root for c in root.children)


class TestNesting:
    def test_single_level_of_children(self) -> None:
        lines = [
            _line(0, "INDI", xref_id="@I1@"),
            _line(1, "NAME", "John /Doe/"),
            _line(1, "SEX", "M"),
        ]
        root = build_tree(lines)
        indi = root.children[0]
        assert [c.tag for c in indi.children] == ["NAME", "SEX"]
        assert indi.children[0].value == "John /Doe/"

    def test_deep_nesting_chain(self) -> None:
        lines = [
            _line(0, "INDI", xref_id="@I1@"),
            _line(1, "BIRT"),
            _line(2, "SOUR", value="@S1@"),
            _line(3, "PAGE", "42"),
        ]
        root = build_tree(lines)
        indi = root.children[0]
        birt = indi.children[0]
        sour = birt.children[0]
        page = sour.children[0]
        assert (birt.tag, sour.tag, page.tag) == ("BIRT", "SOUR", "PAGE")
        assert page.value == "42"
        assert page.parent is sour
        assert sour.parent is birt
        assert birt.parent is indi

    def test_returning_to_shallower_level_pops_stack_correctly(self) -> None:
        lines = [
            _line(0, "INDI", xref_id="@I1@"),
            _line(1, "BIRT"),
            _line(2, "DATE", "1900"),
            _line(2, "PLAC", "Warsaw"),
            _line(1, "SEX", "M"),
        ]
        root = build_tree(lines)
        indi = root.children[0]
        assert [c.tag for c in indi.children] == ["BIRT", "SEX"]
        birt = indi.children[0]
        assert [c.tag for c in birt.children] == ["DATE", "PLAC"]

    def test_jump_from_deep_level_back_to_top_level(self) -> None:
        lines = [
            _line(0, "INDI", xref_id="@I1@"),
            _line(1, "BIRT"),
            _line(2, "DATE", "1900"),
            _line(0, "INDI", xref_id="@I2@"),
        ]
        root = build_tree(lines)
        assert [c.tag for c in root.children] == ["INDI", "INDI"]
        assert root.children[1].xref_id == "@I2@"
        assert root.children[1].children == []

    def test_two_siblings_each_keep_own_children(self) -> None:
        lines = [
            _line(0, "INDI", xref_id="@I1@"),
            _line(1, "NAME", "John /Doe/"),
            _line(0, "INDI", xref_id="@I2@"),
            _line(1, "NAME", "Jane /Doe/"),
        ]
        root = build_tree(lines)
        first, second = root.children
        assert first.children[0].value == "John /Doe/"
        assert second.children[0].value == "Jane /Doe/"
        assert first.children[0] not in second.children

    def test_repeated_tag_preserves_document_order(self) -> None:
        lines = [
            _line(0, "INDI", xref_id="@I1@"),
            _line(1, "NAME", "John /Doe/"),
            _line(1, "NAME", "Jack /Doe/"),
        ]
        root = build_tree(lines)
        indi = root.children[0]
        names = indi.children_by_tag("NAME")
        assert [n.value for n in names] == ["John /Doe/", "Jack /Doe/"]


class TestMalformedLevelSequences:
    def test_first_line_not_level_zero_raises(self) -> None:
        with pytest.raises(ValueError):
            build_tree([_line(1, "NAME", "John /Doe/")])

    def test_first_line_not_level_zero_error_does_not_leak_sentinel(self) -> None:
        # The synthetic root's internal level (-1) must not surface in the
        # message — the user's file has no level -1 to reason about.
        with pytest.raises(ValueError, match="first line") as excinfo:
            build_tree([_line(2, "NAME", "John /Doe/")])
        assert "-1" not in str(excinfo.value)

    def test_level_jump_up_by_more_than_one_raises(self) -> None:
        lines = [_line(0, "INDI", xref_id="@I1@"), _line(2, "DATE", "1900")]
        with pytest.raises(ValueError):
            build_tree(lines)

    def test_level_jump_up_by_more_than_one_raises_mid_stream(self) -> None:
        lines = [
            _line(0, "INDI", xref_id="@I1@"),
            _line(1, "BIRT"),
            _line(3, "DATE", "1900"),
        ]
        with pytest.raises(ValueError):
            build_tree(lines)
