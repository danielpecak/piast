"""Tests for piast.parser.line_value: pointers, escapes and text in a line value."""

from __future__ import annotations

import pytest

from piast.parser.line_value import decode_text, encode_text, is_pointer
from piast.parser.node import GedcomNode


class TestIsPointer:
    def test_plain_xref_is_a_pointer(self) -> None:
        assert is_pointer("@N1@") is True

    def test_longer_xref_is_a_pointer(self) -> None:
        assert is_pointer("@SUBMITTER_42@") is True

    def test_plain_text_is_not_a_pointer(self) -> None:
        assert is_pointer("Some remark") is False

    def test_none_is_not_a_pointer(self) -> None:
        assert is_pointer(None) is False

    def test_empty_string_is_not_a_pointer(self) -> None:
        assert is_pointer("") is False

    def test_lone_at_sign_is_not_a_pointer(self) -> None:
        # A single "@" starts and ends with "@" but encloses nothing.
        assert is_pointer("@") is False

    def test_empty_xref_is_not_a_pointer(self) -> None:
        assert is_pointer("@@") is False

    def test_text_merely_containing_at_signs_is_not_a_pointer(self) -> None:
        assert is_pointer("mail me @ home") is False

    def test_text_with_internal_whitespace_is_not_a_pointer(self) -> None:
        # Regression: "@unclear date@" was previously read as a pointer,
        # failed to resolve, and the note was silently dropped. An xref id
        # cannot contain whitespace, so this is inline text.
        assert is_pointer("@unclear date@") is False

    def test_escaped_at_sign_text_is_not_a_pointer(self) -> None:
        # "@@" is the GEDCOM escape for a literal "@"; a value starting
        # with it is text, not a pointer.
        assert is_pointer("@@home@@") is False

    def test_text_with_punctuation_inside_delimiters_is_not_a_pointer(self) -> None:
        assert is_pointer("@St. Mary's@") is False
        assert is_pointer("@1850-1900@") is False

    def test_single_word_matching_the_xref_grammar_is_a_pointer(self) -> None:
        # Genuinely ambiguous, and resolved in favour of "pointer": it
        # matches the xref grammar exactly, so an unresolvable one is a
        # dangling pointer (reported by the validator) rather than text.
        assert is_pointer("@unclear@") is True


class TestDecodeText:
    """``@@`` is GEDCOM's escape for a literal ``@`` in text (5.5.5, line_char)."""

    def test_none_stays_none(self) -> None:
        assert decode_text(None) is None

    def test_text_without_at_signs_is_unchanged(self) -> None:
        assert decode_text("Jan /Odonic/") == "Jan /Odonic/"

    def test_empty_string_is_unchanged(self) -> None:
        assert decode_text("") == ""

    def test_double_at_sign_becomes_one(self) -> None:
        assert decode_text("jan@@example.com") == "jan@example.com"

    def test_every_pair_is_decoded_not_just_the_first(self) -> None:
        # GEDCOM 7 only escapes a *leading* "@"; 5.5.5 escapes all of them.
        assert decode_text("a@@b, c@@d") == "a@b, c@d"

    def test_four_at_signs_are_two_literal_ones(self) -> None:
        assert decode_text("x@@@@y") == "x@@y"

    def test_value_that_is_only_an_escaped_at_sign(self) -> None:
        assert decode_text("@@") == "@"

    def test_pointer_is_left_alone(self) -> None:
        # A pointer is not text; its delimiters are not escapes.
        assert decode_text("@I1@") == "@I1@"

    def test_text_that_reads_like_a_pointer_once_decoded(self) -> None:
        # The case that rules out decoding into GedcomNode.value: on the
        # wire this is unambiguously text, decoded it looks like a pointer.
        assert decode_text("@@N1@@") == "@N1@"

    def test_calendar_escape_is_kept(self) -> None:
        # "The at signs within such dates should not be doubled" — they
        # delimit an escape, not literal text.
        assert decode_text("@#DJULIAN@ 1700") == "@#DJULIAN@ 1700"

    def test_calendar_escape_inside_a_date_range_is_kept(self) -> None:
        value = "BET @#DJULIAN@ 1700 AND @#DGREGORIAN@ 1710"
        assert decode_text(value) == value

    def test_escaped_text_after_a_calendar_escape(self) -> None:
        assert decode_text("@#DJULIAN@ 1700 (per a@@b)") == "@#DJULIAN@ 1700 (per a@b)"

    def test_lone_at_sign_is_kept_as_written(self) -> None:
        # Malformed (validate() reports it), but common in real exports;
        # the only reading that makes sense is the literal character.
        assert decode_text("jan@example.com") == "jan@example.com"

    def test_odd_run_decodes_its_pairs_and_keeps_the_leftover(self) -> None:
        assert decode_text("a@@@b") == "a@@b"


class TestEncodeText:
    def test_none_stays_none(self) -> None:
        assert encode_text(None) is None

    def test_text_without_at_signs_is_unchanged(self) -> None:
        assert encode_text("Jan /Odonic/") == "Jan /Odonic/"

    def test_every_at_sign_is_doubled(self) -> None:
        assert encode_text("a@b, c@d") == "a@@b, c@@d"

    def test_text_shaped_like_a_pointer_is_escaped_not_left_as_one(self) -> None:
        assert encode_text("@N1@") == "@@N1@@"

    @pytest.mark.parametrize(
        "text",
        ["", "plain", "@", "@@", "a@b", "@N1@", "@#DJULIAN@ 1700", "x@@@y@", "ąę@ść"],
    )
    def test_decode_inverts_encode_for_any_text(self, text: str) -> None:
        assert decode_text(encode_text(text)) == text


class TestTextAndValueOnNodes:
    """``GedcomNode.value`` is the file's bytes, ``.text`` what they say."""

    def test_value_keeps_the_escape(self) -> None:
        node = GedcomNode(level=1, tag="EMAIL", value="jan@@example.com")
        assert node.value == "jan@@example.com"
        assert node.text == "jan@example.com"

    def test_text_of_a_valueless_node_is_none(self) -> None:
        assert GedcomNode(level=0, tag="TRLR").text is None

    def test_text_of_a_pointer_is_the_pointer(self) -> None:
        assert GedcomNode(level=1, tag="FAMS", value="@F1@").text == "@F1@"


class TestEncodeTextKeepingEscapes:
    """Date values: the calendar escape is grammar, the phrase is text."""

    def test_calendar_escape_stays_single(self) -> None:
        assert encode_text("@#DJULIAN@ 1700", keep_escapes=True) == "@#DJULIAN@ 1700"

    def test_every_escape_in_a_range_stays_single(self) -> None:
        value = "BET @#DJULIAN@ 1700 AND @#DFRENCH R@ 1 VEND 12"
        assert encode_text(value, keep_escapes=True) == value

    def test_literal_at_sign_beside_an_escape_is_doubled(self) -> None:
        assert (
            encode_text("@#DJULIAN@ 1700 (per a@b)", keep_escapes=True)
            == "@#DJULIAN@ 1700 (per a@@b)"
        )

    def test_without_the_flag_an_escape_is_just_text(self) -> None:
        assert encode_text("@#DJULIAN@ 1700") == "@@#DJULIAN@@ 1700"

    @pytest.mark.parametrize(
        "date", ["1700", "@#DJULIAN@ 1700", "INT 1900 (a@b)", "@#DHEBREW@ 1 TSH 5600 (x@@y)"]
    )
    def test_decode_inverts_it(self, date: str) -> None:
        assert decode_text(encode_text(date, keep_escapes=True)) == date
