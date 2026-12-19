"""Tests for piast.parser.tokenizer."""

from __future__ import annotations

import pytest

from piast.parser.tokenizer import GedcomLine, tokenize, tokenize_line


class TestTokenizeLineBasic:
    def test_level_and_tag_only(self) -> None:
        line = tokenize_line("0 HEAD")
        assert line == GedcomLine(level=0, xref_id=None, tag="HEAD", value=None)

    def test_level_tag_and_value(self) -> None:
        line = tokenize_line("1 CHAR UTF-8")
        assert line == GedcomLine(level=1, xref_id=None, tag="CHAR", value="UTF-8")

    def test_record_with_xref_id(self) -> None:
        line = tokenize_line("0 @I1@ INDI")
        assert line == GedcomLine(level=0, xref_id="@I1@", tag="INDI", value=None)

    def test_record_with_xref_id_and_value(self) -> None:
        line = tokenize_line("0 @N1@ NOTE This is a note")
        assert line == GedcomLine(level=0, xref_id="@N1@", tag="NOTE", value="This is a note")

    def test_value_preserves_internal_spaces_and_punctuation(self) -> None:
        line = tokenize_line("2 PLAC Warsaw, Poland")
        assert line.value == "Warsaw, Poland"

    def test_multi_digit_level(self) -> None:
        line = tokenize_line("12 DATE 1900")
        assert line.level == 12

    def test_custom_underscore_tag(self) -> None:
        line = tokenize_line("1 _CUSTOM some value")
        assert line.tag == "_CUSTOM"
        assert line.value == "some value"

    def test_pointer_as_value_not_xref(self) -> None:
        line = tokenize_line("1 FAMC @F1@")
        assert line.value == "@F1@"
        assert line.xref_id is None


class TestTokenizeLineErrors:
    def test_missing_level_raises(self) -> None:
        with pytest.raises(ValueError):
            tokenize_line("HEAD")

    def test_non_numeric_level_raises(self) -> None:
        with pytest.raises(ValueError):
            tokenize_line("A HEAD")

    def test_negative_level_raises(self) -> None:
        with pytest.raises(ValueError):
            tokenize_line("-1 HEAD")

    def test_missing_tag_raises(self) -> None:
        with pytest.raises(ValueError):
            tokenize_line("0 @I1@")

    def test_empty_line_raises(self) -> None:
        with pytest.raises(ValueError):
            tokenize_line("")

    def test_superscript_digit_level_raises_valueerror(self) -> None:
        # "²".isdigit() is True but int("²") is not — the guard must reject it
        # cleanly rather than letting int() raise its own opaque ValueError.
        with pytest.raises(ValueError):
            tokenize_line("² HEAD")

    def test_non_ascii_digit_level_is_rejected_not_silently_accepted(self) -> None:
        # Arabic-Indic digit three passes str.isdigit() AND int() parses it to 3.
        # GEDCOM levels are ASCII digits only; accepting this would silently
        # misread the level, so it must raise.
        with pytest.raises(ValueError):
            tokenize_line("٣ HEAD")


class TestTokenizeConcCont:
    def test_simple_sequence_without_continuation(self) -> None:
        lines = ["0 HEAD", "1 CHAR UTF-8", "0 TRLR"]
        tokens = list(tokenize(lines))
        assert tokens == [
            GedcomLine(level=0, xref_id=None, tag="HEAD", value=None),
            GedcomLine(level=1, xref_id=None, tag="CHAR", value="UTF-8"),
            GedcomLine(level=0, xref_id=None, tag="TRLR", value=None),
        ]

    def test_conc_concatenates_without_added_separator(self) -> None:
        lines = ["1 NOTE This is a long", "2 CONC  line"]
        tokens = list(tokenize(lines))
        assert len(tokens) == 1
        assert tokens[0].value == "This is a long line"

    def test_cont_inserts_newline(self) -> None:
        lines = ["1 NOTE First line", "2 CONT Second line"]
        tokens = list(tokenize(lines))
        assert tokens[0].value == "First line\nSecond line"

    def test_cont_with_no_value_produces_blank_line(self) -> None:
        lines = ["1 NOTE First line", "2 CONT", "2 CONT Third line"]
        tokens = list(tokenize(lines))
        assert tokens[0].value == "First line\n\nThird line"

    def test_mixed_conc_and_cont(self) -> None:
        lines = ["1 NOTE Start", "2 CONC -middle", "2 CONT next line"]
        tokens = list(tokenize(lines))
        assert tokens[0].value == "Start-middle\nnext line"

    def test_continuation_does_not_leak_into_next_sibling(self) -> None:
        lines = ["1 NOTE Long text", "2 CONC continued", "1 DATE 1900"]
        tokens = list(tokenize(lines))
        assert len(tokens) == 2
        assert tokens[0].value == "Long textcontinued"
        assert tokens[1] == GedcomLine(level=1, xref_id=None, tag="DATE", value="1900")

    def test_continuation_attaches_at_correct_nesting_depth(self) -> None:
        lines = ["0 @I1@ INDI", "1 NOTE abc", "2 CONC def", "1 SEX M"]
        tokens = list(tokenize(lines))
        assert [t.tag for t in tokens] == ["INDI", "NOTE", "SEX"]
        assert tokens[1].value == "abcdef"

    def test_conc_onto_host_line_with_no_own_value(self) -> None:
        lines = ["1 NOTE", "2 CONC text"]
        tokens = list(tokenize(lines))
        assert tokens[0].value == "text"

    def test_value_split_across_many_conc_lines_reassembles_in_order(self) -> None:
        # A single value split into hundreds of CONC continuations (long note /
        # embedded blob) must reassemble exactly and in order. Also guards the
        # reassembly against quadratic string building on long values.
        pieces = [f"p{i:03d}" for i in range(500)]
        lines = ["1 NOTE " + pieces[0]] + [f"2 CONC {p}" for p in pieces[1:]]
        tokens = list(tokenize(lines))
        assert len(tokens) == 1
        assert tokens[0].value == "".join(pieces)

    def test_value_split_across_many_cont_lines_preserves_every_newline(self) -> None:
        pieces = [f"line{i:03d}" for i in range(500)]
        lines = ["1 NOTE " + pieces[0]] + [f"2 CONT {p}" for p in pieces[1:]]
        tokens = list(tokenize(lines))
        assert tokens[0].value == "\n".join(pieces)


class TestTokenizeBlankLines:
    def test_blank_line_between_records_is_skipped(self) -> None:
        lines = ["0 HEAD", "", "0 TRLR"]
        tokens = list(tokenize(lines))
        assert [t.tag for t in tokens] == ["HEAD", "TRLR"]

    def test_whitespace_only_line_is_skipped(self) -> None:
        lines = ["0 HEAD", "   ", "0 TRLR"]
        tokens = list(tokenize(lines))
        assert [t.tag for t in tokens] == ["HEAD", "TRLR"]

    def test_blank_line_does_not_break_conc_cont_reassembly(self) -> None:
        # A stray blank line inside a record must not split a value's
        # continuation or otherwise derail the surrounding structure.
        lines = ["1 NOTE first", "2 CONC  second", "", "1 DATE 1900"]
        tokens = list(tokenize(lines))
        assert [t.tag for t in tokens] == ["NOTE", "DATE"]
        assert tokens[0].value == "first second"


class TestTokenizeErrorsPropagate:
    def test_malformed_line_raises(self) -> None:
        lines = ["0 HEAD", "not a valid line"]
        with pytest.raises(ValueError):
            list(tokenize(lines))


class TestTokenizeEdgeCases:
    def test_empty_input_yields_nothing(self) -> None:
        assert list(tokenize([])) == []
