"""Tests for piast.model.note.Note."""

from __future__ import annotations

from piast.model.note import Note
from piast.parser.node import GedcomNode
from tests.conftest import BuildDocument


class TestXrefId:
    def test_returns_xref_for_a_standalone_note_record(self) -> None:
        node = GedcomNode(level=0, tag="NOTE", value="Some text", xref_id="@N1@")
        assert Note(node).xref_id == "@N1@"

    def test_none_for_an_inline_note(self) -> None:
        node = GedcomNode(level=1, tag="NOTE", value="Some text")
        assert Note(node).xref_id is None


class TestText:
    def test_returns_the_note_value(self) -> None:
        node = GedcomNode(level=0, tag="NOTE", value="Some text", xref_id="@N1@")
        assert Note(node).text == "Some text"

    def test_returns_inline_value_directly(self) -> None:
        node = GedcomNode(level=1, tag="NOTE", value="Inline remark")
        assert Note(node).text == "Inline remark"

    def test_none_when_note_has_no_value(self) -> None:
        node = GedcomNode(level=0, tag="NOTE", xref_id="@N1@")
        assert Note(node).text is None


class TestTextWithContinuations:
    """A real NOTE is almost always split across CONT/CONC lines.

    ``Note.text`` reads the value the tokenizer reassembled, so these
    pin the reassembly contract at the model layer: CONT introduces a
    line break, CONC continues the same line with none.
    """

    def test_cont_lines_become_newlines(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @N1@ NOTE first line", "1 CONT second line", "1 CONT third line"]
        )
        assert doc.notes[0].text == "first line\nsecond line\nthird line"

    def test_conc_lines_join_without_a_break(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @N1@ NOTE Lorem ip", "1 CONC sum dolor"])
        assert doc.notes[0].text == "Lorem ipsum dolor"

    def test_mixed_cont_and_conc(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @N1@ NOTE para one", "1 CONT para ", "1 CONC two", "1 CONT para three"]
        )
        assert doc.notes[0].text == "para one\npara two\npara three"

    def test_bare_cont_encodes_an_empty_line(self, build_document: BuildDocument) -> None:
        # Spec: "A CONT record without a line value is ... the GEDCOM
        # encoding of an empty line."
        doc = build_document(["0 @N1@ NOTE first", "1 CONT", "1 CONT third"])
        assert doc.notes[0].text == "first\n\nthird"

    def test_continuation_only_note_starts_with_a_break(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @N1@ NOTE", "1 CONT second"])
        assert doc.notes[0].text == "\nsecond"

    def test_inline_note_also_reassembles_continuations(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 NOTE inline first", "2 CONT inline second"]
        )
        assert doc.individuals[0].notes[0].text == "inline first\ninline second"
