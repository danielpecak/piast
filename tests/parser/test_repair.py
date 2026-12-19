"""Tests for piast.parser.repair: making a damaged export parseable."""

from __future__ import annotations

from piast.parser.repair import Repair, repair_lines, repair_split_characters
from piast.parser.tokenizer import tokenize


def kinds(repairs: list[Repair]) -> list[str]:
    return [repair.kind for repair in repairs]


class TestRepairSplitCharacters:
    """A multi-byte character cut in half by a byte-counting exporter.

    MyHeritage splits long values at a fixed *byte* count rather than at a
    character boundary, so the two halves of e.g. ``ą`` (``\\xc4\\x85``)
    end up on either side of a ``CONC`` line break. Since ``CONC`` means
    "join with nothing in between", moving the orphaned lead byte onto the
    continuation restores the exact original text.
    """

    def test_rejoins_a_two_byte_character(self) -> None:
        data = b"1 NOTE Pl\xc4\r\n2 CONC \x85tonogi\r\n"
        repaired, repairs = repair_split_characters(data)
        assert repaired == b"1 NOTE Pl\r\n2 CONC \xc4\x85tonogi\r\n"
        assert repaired.decode("utf-8") == "1 NOTE Pl\r\n2 CONC ątonogi\r\n"
        assert kinds(repairs) == ["split_character"]

    def test_rejoins_a_three_byte_character_split_after_one_byte(self) -> None:
        # U+20AC EURO SIGN is e2 82 ac.
        data = b"1 NOTE cost \xe2\n2 CONC \x82\xac5\n"
        repaired, _ = repair_split_characters(data)
        assert repaired.decode("utf-8") == "1 NOTE cost \n2 CONC €5\n"

    def test_rejoins_a_three_byte_character_split_after_two_bytes(self) -> None:
        data = b"1 NOTE cost \xe2\x82\n2 CONC \xac5\n"
        repaired, _ = repair_split_characters(data)
        assert repaired.decode("utf-8") == "1 NOTE cost \n2 CONC €5\n"

    def test_rejoins_a_four_byte_character(self) -> None:
        # U+1F600 GRINNING FACE is f0 9f 98 80.
        data = b"1 NOTE hi \xf0\x9f\n2 CONC \x98\x80\n"
        repaired, _ = repair_split_characters(data)
        assert repaired.decode("utf-8") == "1 NOTE hi \n2 CONC \U0001f600\n"

    def test_repairs_every_occurrence(self) -> None:
        data = b"1 NOTE Pl\xc4\r\n2 CONC \x85t\r\n1 NOTE Lotary\xc5\r\n2 CONC \x84ska\r\n"
        repaired, repairs = repair_split_characters(data)
        assert repaired.decode("utf-8") == (
            "1 NOTE Pl\r\n2 CONC ąt\r\n1 NOTE Lotary\r\n2 CONC ńska\r\n"
        )
        assert len(repairs) == 2

    def test_reports_the_line_the_break_happened_on(self) -> None:
        data = b"0 HEAD\n1 NOTE Pl\xc4\n2 CONC \x85t\n0 TRLR\n"
        _, repairs = repair_split_characters(data)
        assert [repair.line_number for repair in repairs] == [2]

    def test_reports_the_character_it_put_back_together(self) -> None:
        data = b"1 NOTE Pl\xc4\n2 CONC \x85tonogi\n"
        _, repairs = repair_split_characters(data)
        assert "ą" in repairs[0].detail

    def test_line_numbers_count_every_terminator_style(self) -> None:
        data = b"0 HEAD\r1 A\r\n1 B\n1 NOTE Pl\xc4\n2 CONC \x85t\n"
        _, repairs = repair_split_characters(data)
        assert [repair.line_number for repair in repairs] == [4]

    def test_clean_file_is_returned_untouched(self) -> None:
        data = "0 HEAD\n1 NOTE Plątonogi\n2 CONC ąćęłńóśźż\n0 TRLR\n".encode()
        repaired, repairs = repair_split_characters(data)
        assert repaired == data
        assert repairs == []

    def test_complete_character_before_an_ordinary_conc_is_left_alone(self) -> None:
        # The lead byte is followed by its own continuation byte on the
        # same line, and the CONC value starts with ASCII: nothing broken.
        data = "1 NOTE Plą\n2 CONC tonogi\n".encode()
        repaired, repairs = repair_split_characters(data)
        assert repaired == data
        assert repairs == []

    def test_cont_boundary_is_not_touched(self) -> None:
        # CONT inserts a newline between the two halves, so joining them
        # would invent text that is not in the file. Out of scope on
        # purpose — the strict decode then reports the file as broken.
        data = b"1 NOTE Pl\xc4\n2 CONT \x85tonogi\n"
        repaired, repairs = repair_split_characters(data)
        assert repaired == data
        assert repairs == []

    def test_ascii_only_file_is_untouched(self) -> None:
        data = b"0 HEAD\n1 NOTE plain\n2 CONC more\n0 TRLR\n"
        assert repair_split_characters(data) == (data, [])


class TestRepairLines:
    """Values whose internal newlines were written literally, not as CONT."""

    def test_folds_an_unprefixed_line_into_a_cont(self) -> None:
        lines = ["3 TEXT Kazimierz Wielki", "Data urodzenia: 30 kwi 1310"]
        repaired, repairs = repair_lines(lines)
        assert repaired == ["3 TEXT Kazimierz Wielki", "4 CONT Data urodzenia: 30 kwi 1310"]
        assert kinds(repairs) == ["folded_line"]

    def test_consecutive_fragments_stay_siblings(self) -> None:
        # Each fragment continues the same host line, so they all sit at
        # one level below it — not one level below each other.
        lines = ["3 TEXT Kazimierz", "Data urodzenia: 1310", "Smierc: 1370"]
        repaired, _ = repair_lines(lines)
        assert repaired[1:] == ["4 CONT Data urodzenia: 1310", "4 CONT Smierc: 1370"]

    def test_fragment_after_a_conc_uses_the_host_level(self) -> None:
        # The trap: the previous physical line is a CONC at level 4, but
        # the value belongs to the TEXT at level 3, so the synthetic CONT
        # must also be level 4. Level 5 would tokenize as a separate line
        # and blow up the level stack.
        lines = ["3 TEXT Kazimierz", "4 CONC  Wielki", "Data urodzenia: 1310"]
        repaired, _ = repair_lines(lines)
        assert repaired[2] == "4 CONT Data urodzenia: 1310"

    def test_fragment_after_a_cont_uses_the_host_level(self) -> None:
        lines = ["3 TEXT Kazimierz", "4 CONT second line", "third line"]
        repaired, _ = repair_lines(lines)
        assert repaired[2] == "4 CONT third line"

    def test_folded_lines_tokenize_into_one_value(self) -> None:
        # The repair is only worth anything if the result reassembles.
        lines = ["1 NOTE first", "second", "third"]
        repaired, _ = repair_lines(lines)
        (token,) = list(tokenize(repaired))
        assert token.tag == "NOTE"
        assert token.value == "first\nsecond\nthird"

    def test_clean_lines_are_returned_unchanged(self) -> None:
        lines = ["0 HEAD", "1 CHAR UTF-8", "0 @I1@ INDI", "1 NAME Jan /Odonic/", "0 TRLR"]
        repaired, repairs = repair_lines(lines)
        assert repaired == lines
        assert repairs == []

    def test_blank_lines_outside_a_damaged_value_are_left_alone(self) -> None:
        # tokenize() already skips stray blanks in an otherwise fine
        # file; turning those into CONT lines would inject newlines no
        # value ever had.
        lines = ["1 NOTE text", "", "   ", "0 TRLR"]
        repaired, repairs = repair_lines(lines)
        assert repaired == lines
        assert repairs == []

    def test_blank_line_inside_a_damaged_value_is_kept_as_an_empty_cont(self) -> None:
        # Once a value is known to contain literal newlines, a blank line
        # in it is one of those newlines — dropping it silently glues two
        # logical lines together.
        lines = ["3 TEXT Jakub", "Ojciec: Wladyslaw", "", "4 CONC Dzieci: Stanislaw"]
        repaired, repairs = repair_lines(lines)
        assert repaired[2] == "4 CONT "
        assert kinds(repairs) == ["folded_line", "folded_line"]

    def test_the_newline_survives_reassembly(self) -> None:
        # The bug this guards, straight from a real export: without the
        # empty CONT the value reads "...Wladyslaw" + "Dzieci:..." with
        # nothing in between, fusing two lines into one word.
        lines = ["3 TEXT Jakub", "Ojciec: Wladyslaw", "", "4 CONC Dzieci: Stanislaw"]
        repaired, _ = repair_lines(lines)
        (token,) = list(tokenize(repaired))
        assert token.value == "Jakub\nOjciec: Wladyslaw\nDzieci: Stanislaw"

    def test_whitespace_only_line_inside_a_damaged_value_keeps_its_text(self) -> None:
        # Real exports paste indented tables into notes; the indentation
        # is content, not formatting noise.
        lines = ["3 TEXT Szkola", "        Nazwa", "    ", "        Lata"]
        repaired, _ = repair_lines(lines)
        assert repaired[2] == "4 CONT     "
        (token,) = list(tokenize(repaired))
        assert token.value == "Szkola\n        Nazwa\n    \n        Lata"

    def test_consecutive_blanks_inside_a_value_each_keep_a_newline(self) -> None:
        lines = ["1 NOTE first", "second", "", "", "third"]
        repaired, _ = repair_lines(lines)
        (token,) = list(tokenize(repaired))
        assert token.value == "first\nsecond\n\n\nthird"

    def test_a_blank_after_the_value_ends_is_left_alone(self) -> None:
        # A new host line closes the damaged value; blanks after it are
        # stray again, not part of anything.
        lines = ["1 NOTE first", "second", "0 TRLR", "", "0 @I1@ INDI"]
        repaired, repairs = repair_lines(lines)
        assert repaired[3] == ""
        assert kinds(repairs) == ["folded_line"]

    def test_genuine_continuations_do_not_end_the_damaged_value(self) -> None:
        # CONC/CONT belong to the same value, so a blank after them is
        # still inside it — this is exactly the shape the real export
        # has (fragments, then a blank, then a wrapped CONC).
        lines = ["1 NOTE first", "second", "2 CONC third", "", "fourth"]
        repaired, _ = repair_lines(lines)
        (token,) = list(tokenize(repaired))
        # CONC joins without a break, so "second"+"third" run together;
        # the blank line then contributes the newline it stands for.
        assert token.value == "first\nsecondthird\n\nfourth"

    def test_fragment_before_any_valid_line_is_dropped_and_reported(self) -> None:
        lines = ["junk before the header", "0 HEAD"]
        repaired, repairs = repair_lines(lines)
        assert repaired == ["0 HEAD"]
        assert kinds(repairs) == ["dropped_line"]
        assert "junk before the header" in repairs[0].detail

    def test_reports_one_based_line_numbers_of_the_input(self) -> None:
        lines = ["0 HEAD", "1 NOTE a", "fragment", "0 TRLR"]
        _, repairs = repair_lines(lines)
        assert [repair.line_number for repair in repairs] == [3]

    def test_text_beginning_with_a_number_is_not_mistaken_for_a_line(self) -> None:
        # "1900 was a hard year" parses as a perfectly well-formed line
        # with level 1900 — the grammar alone cannot tell it from data.
        # A level that deep cannot legally attach here, so it is text.
        lines = ["1 NOTE Grandfather wrote:", "1900 was a hard year"]
        repaired, repairs = repair_lines(lines)
        assert repaired[1] == "2 CONT 1900 was a hard year"
        assert kinds(repairs) == ["folded_line"]

    def test_a_deeper_but_legal_line_is_kept(self) -> None:
        lines = ["1 BIRT", "2 DATE 1900"]
        repaired, repairs = repair_lines(lines)
        assert repaired == lines
        assert repairs == []

    def test_a_shallower_line_is_kept(self) -> None:
        # Closing a record and starting the next one is not a fragment,
        # however far the level drops.
        lines = ["0 @I1@ INDI", "1 BIRT", "2 PLAC Krakow", "0 @I2@ INDI"]
        repaired, repairs = repair_lines(lines)
        assert repaired == lines
        assert repairs == []

    def test_the_input_list_is_not_modified(self) -> None:
        lines = ["1 NOTE a", "fragment"]
        original = list(lines)
        repair_lines(lines)
        assert lines == original
