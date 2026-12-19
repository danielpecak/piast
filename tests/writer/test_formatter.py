"""Tests for piast.writer.formatter."""

from __future__ import annotations

import pytest

from piast.writer.formatter import MAX_LINE_VALUE_LENGTH, format_line, split_value


class TestSplitValueShortValues:
    def test_short_value_stays_on_owning_line_with_no_continuations(self) -> None:
        assert split_value("John /Doe/") == ("John /Doe/", [])

    def test_empty_value_stays_on_owning_line(self) -> None:
        assert split_value("") == ("", [])

    def test_value_exactly_at_max_length_is_not_split(self) -> None:
        value = "a" * MAX_LINE_VALUE_LENGTH
        assert split_value(value) == (value, [])


class TestSplitValueLengthOverflow:
    def test_value_one_over_max_length_gets_one_conc(self) -> None:
        value = "a" * (MAX_LINE_VALUE_LENGTH + 1)
        first, continuations = split_value(value)
        assert first == "a" * MAX_LINE_VALUE_LENGTH
        assert continuations == [("CONC", "a")]

    def test_value_needing_several_conc_chunks(self) -> None:
        first, continuations = split_value("abcdefgh", max_length=3)
        assert first == "abc"
        assert continuations == [("CONC", "def"), ("CONC", "gh")]

    def test_splits_at_character_boundary_for_multi_byte_utf8_chars(self) -> None:
        # "ą" is a 2-byte UTF-8 character; splitting by code point (not
        # byte) guarantees a chunk boundary never lands mid-character.
        value = "ą" * 300
        first, continuations = split_value(value, max_length=248)
        assert first == "ą" * 248
        assert continuations == [("CONC", "ą" * 52)]


class TestSplitValueNewlines:
    def test_newline_splits_into_cont(self) -> None:
        assert split_value("line1\nline2") == ("line1", [("CONT", "line2")])

    def test_multiple_newlines_each_get_own_cont(self) -> None:
        first, continuations = split_value("a\nb\nc")
        assert first == "a"
        assert continuations == [("CONT", "b"), ("CONT", "c")]

    def test_empty_segment_between_newlines_becomes_bare_cont(self) -> None:
        # "a\n\nb": the blank line in the middle is a CONT with no value —
        # spec: "A CONT record without a line value is ... the GEDCOM
        # encoding of an empty line."
        first, continuations = split_value("a\n\nb")
        assert first == "a"
        assert continuations == [("CONT", ""), ("CONT", "b")]

    def test_trailing_newline_becomes_trailing_empty_cont(self) -> None:
        first, continuations = split_value("a\n")
        assert first == "a"
        assert continuations == [("CONT", "")]


class TestSplitValueCombined:
    def test_segment_after_newline_that_also_overflows_gets_cont_then_conc(self) -> None:
        first, continuations = split_value("ab\ncdefgh", max_length=3)
        assert first == "ab"
        assert continuations == [("CONT", "cde"), ("CONC", "fgh")]

    def test_round_trip_reconstructs_original_value(self) -> None:
        value = "abc\ndef\n\nghijk"
        first, continuations = split_value(value, max_length=3)
        rebuilt = first
        for tag, chunk in continuations:
            rebuilt += ("\n" if tag == "CONT" else "") + chunk
        assert rebuilt == value


class TestSplitValueEscapedAtSigns:
    """A CONC boundary must not fall between the two halves of ``@@``.

    On the wire ``@@`` is one character (GEDCOM 5.5.5, ``line_char``);
    cut in half, each physical line carries a lone ``@``, which the line
    grammar forbids and a reader may reject.
    """

    def test_boundary_inside_a_pair_moves_back_one(self) -> None:
        assert split_value("ab@@cd", max_length=3) == (
            "ab",
            [("CONC", "@@c"), ("CONC", "d")],
        )

    def test_boundary_just_before_a_pair_is_kept(self) -> None:
        assert split_value("abc@@d", max_length=3) == ("abc", [("CONC", "@@d")])

    def test_boundary_just_after_a_pair_is_kept(self) -> None:
        assert split_value("a@@bcd", max_length=3) == ("a@@", [("CONC", "bcd")])

    def test_boundary_between_two_adjacent_pairs_is_kept(self) -> None:
        assert split_value("a@@@@b", max_length=2) == (
            "a",
            [("CONC", "@@"), ("CONC", "@@"), ("CONC", "b")],
        )

    def test_pairing_counts_from_the_start_of_the_run(self) -> None:
        # "x@@@y" is a pair then a lone "@" (malformed, but the pairing
        # must still match how a reader decodes it, left to right): the
        # cut after the pair is fine, the cut inside it is not.
        assert split_value("x@@@y", max_length=3) == ("x@@", [("CONC", "@y")])
        assert split_value("x@@@y", max_length=2) == (
            "x",
            [("CONC", "@@"), ("CONC", "@y")],
        )

    def test_lone_at_sign_before_the_cut_does_not_move_it(self) -> None:
        # Malformed input, but a lone "@" is not half of anything: there
        # is no pair to protect, so the cut stays where the budget put it.
        assert split_value("ab@cd", max_length=3) == ("ab@", [("CONC", "cd")])

    def test_a_one_character_budget_cannot_keep_a_pair_whole(self) -> None:
        # Only reachable with a pathological line prefix; the split still
        # has to make progress, and the reassembled value is intact.
        first, continuations = split_value("@@", max_length=1)
        assert first + "".join(chunk for _, chunk in continuations) == "@@"

    @pytest.mark.parametrize("max_length", [2, 3, 4, 5, 7])
    def test_no_physical_chunk_carries_half_a_pair(self, max_length: int) -> None:
        value = "a@@b@@@@c@@dd@@e" * 3
        first, continuations = split_value(value, max_length=max_length)
        chunks = [first, *(chunk for _, chunk in continuations)]
        assert "".join(chunks) == value
        assert all(len(chunk) <= max_length for chunk in chunks)
        assert all("@" not in chunk.replace("@@", "") for chunk in chunks)


class TestFormatLine:
    def test_formats_level_and_tag_without_value(self) -> None:
        assert format_line(0, None, "TRLR", None) == "0 TRLR"

    def test_includes_xref_id_when_present(self) -> None:
        assert format_line(0, "@I1@", "INDI", None) == "0 @I1@ INDI"

    def test_includes_value_when_present(self) -> None:
        assert format_line(1, None, "SEX", "M") == "1 SEX M"

    def test_full_line_with_xref_and_value(self) -> None:
        # All four components at once — the combination the other cases
        # only cover in isolation.
        assert format_line(0, "@N1@", "NOTE", "A remark") == "0 @N1@ NOTE A remark"

    def test_value_containing_spaces_is_not_split_or_requoted(self) -> None:
        assert format_line(1, None, "NAME", "John /Doe/") == "1 NAME John /Doe/"

    def test_multi_digit_level(self) -> None:
        assert format_line(10, None, "CONC", "x") == "10 CONC x"

    def test_omits_value_token_when_value_is_empty_string(self) -> None:
        # Spec: a GEDCOM writer must not write superfluous white space —
        # an empty value must not leave a trailing space on the line.
        assert format_line(2, None, "CONT", "") == "2 CONT"

    def test_omits_value_token_when_value_is_none(self) -> None:
        assert format_line(1, None, "BIRT", None) == "1 BIRT"
