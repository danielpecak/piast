"""Tests for piast.writer.serializer."""

from __future__ import annotations

from piast.parser.node import GedcomNode
from piast.parser.tokenizer import tokenize
from piast.parser.tree_builder import build_tree
from piast.writer.serializer import serialize


def _build(lines: list[str]) -> GedcomNode:
    return build_tree(tokenize(lines))


class TestFlatStructure:
    def test_serializes_single_record(self) -> None:
        root = _build(["0 @I1@ INDI"])
        assert serialize(root) == "0 @I1@ INDI\n"

    def test_multiple_top_level_records_preserve_order(self) -> None:
        root = _build(["0 HEAD", "0 @I1@ INDI", "0 TRLR"])
        assert serialize(root) == "0 HEAD\n0 @I1@ INDI\n0 TRLR\n"

    def test_synthetic_root_itself_is_never_emitted(self) -> None:
        root = _build(["0 @I1@ INDI"])
        assert "ROOT" not in serialize(root)

    def test_empty_document_produces_empty_output(self) -> None:
        root = _build([])
        assert serialize(root) == ""


class TestNesting:
    def test_preserves_nested_structure_and_order(self) -> None:
        lines = [
            "0 @I1@ INDI",
            "1 NAME John /Doe/",
            "1 BIRT",
            "2 DATE 1 JAN 1900",
            "2 PLAC Warsaw",
            "1 SEX M",
        ]
        root = _build(lines)
        assert serialize(root) == "".join(line + "\n" for line in lines)

    def test_repeated_tags_preserve_document_order(self) -> None:
        lines = ["0 @I1@ INDI", "1 NAME John /Doe/", "1 NAME Jack /Doe/"]
        root = _build(lines)
        assert serialize(root) == "".join(line + "\n" for line in lines)


class TestConcContReassembly:
    def test_long_value_round_trips_through_conc(self) -> None:
        long_note = "x" * 300
        root = _build(["0 @I1@ INDI", f"1 NOTE {long_note}"])
        reparsed = _build(serialize(root).splitlines())
        assert reparsed.children[0].children[0].value == long_note

    def test_multiline_value_round_trips_through_cont(self) -> None:
        root = _build(
            [
                "0 @I1@ INDI",
                "1 NOTE first line",
                "2 CONT second line",
                "2 CONT",
                "2 CONT fourth line",
            ]
        )
        original_value = root.children[0].children[0].value
        reparsed = _build(serialize(root).splitlines())
        assert reparsed.children[0].children[0].value == original_value

    def test_serialized_lines_respect_physical_length_limits(self) -> None:
        long_note = "y" * 500
        root = _build(["0 @I1@ INDI", f"1 NOTE {long_note}"])
        output_lines = serialize(root).splitlines()
        # Every physical line must stay within the 255-code-unit hard limit,
        # and every value payload within the 248-code-unit value guideline —
        # checked on the record line *and* on each CONC continuation, not
        # just the first line.
        assert all(len(line) <= 255 for line in output_lines)
        for line in output_lines:
            if line.startswith(("1 NOTE ", "2 CONC ", "2 CONT ")):
                value = line.split(" ", 2)[2]
                assert len(value) <= 248
        # The value genuinely overflowed one line, so CONC lines must exist.
        assert any(line.startswith("2 CONC ") for line in output_lines)

    def test_xref_bearing_record_line_stays_within_255(self) -> None:
        # Regression: a top-level NOTE record has a 12-char prefix
        # ("0 @N1@ NOTE "), so a flat 248-char value chunk would push the
        # physical line to 260 (> 255). The value budget must charge the
        # prefix against the 255 limit — and the value must still round-trip.
        long_note = "z" * 400
        root = _build([f"0 @N1@ NOTE {long_note}"])
        output = serialize(root)
        assert all(len(line) <= 255 for line in output.splitlines())
        reparsed = _build(output.splitlines())
        assert reparsed.children[0].value == long_note


class TestEscapedAtSigns:
    def test_value_is_written_exactly_as_read(self) -> None:
        # The tree keeps the wire form, so nothing is re-encoded on write
        # and nothing can be double-encoded.
        root = _build(["0 @I1@ INDI", "1 EMAIL jan@@example.com"])
        assert serialize(root).splitlines()[1] == "1 EMAIL jan@@example.com"

    def test_pair_straddling_the_conc_boundary_is_kept_whole(self) -> None:
        # Put a pair exactly where the 248-character budget would cut it.
        note = "x" * 247 + "@@" + "y" * 10
        root = _build(["0 @I1@ INDI", f"1 NOTE {note}"])
        output_lines = serialize(root).splitlines()
        values = [line.split(" ", 2)[2] for line in output_lines[1:]]
        assert all("@" not in value.replace("@@", "") for value in values)
        reparsed = _build(output_lines)
        assert reparsed.children[0].children[0].value == note
        assert reparsed.children[0].children[0].text == "x" * 247 + "@" + "y" * 10
