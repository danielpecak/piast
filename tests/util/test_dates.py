"""Tests for piast.util.dates: GEDCOM 5.5.5 DATE_VALUE parsing."""

from __future__ import annotations

import pytest

from piast.util.dates import (
    GedcomDate,
    format_date,
    format_date_value,
    parse_date,
    parse_date_value,
)


class TestParseDateBasicForms:
    def test_year_only(self) -> None:
        date = parse_date("1900")
        assert date == GedcomDate(
            year=1900, month=None, day=None, month_name=None, calendar="GREGORIAN"
        )

    def test_month_and_year(self) -> None:
        date = parse_date("MAR 1900")
        assert date == GedcomDate(
            year=1900, month=3, day=None, month_name="MAR", calendar="GREGORIAN"
        )

    def test_day_month_year(self) -> None:
        date = parse_date("15 MAR 1900")
        assert date == GedcomDate(
            year=1900, month=3, day=15, month_name="MAR", calendar="GREGORIAN"
        )

    def test_day_month_without_year_is_not_a_valid_date(self) -> None:
        # Spec: "When only a day and month appears as a DATE value it is
        # considered a date phrase and not a valid date form."
        assert parse_date("23 AUG") is None

    def test_default_calendar_is_gregorian_without_escape(self) -> None:
        assert parse_date("1900").calendar == "GREGORIAN"


class TestParseDateBeforeCommonEra:
    def test_bce_suffix(self) -> None:
        assert parse_date("100 BCE") == GedcomDate(
            year=100, month=None, day=None, month_name=None, calendar="GREGORIAN", bce=True
        )

    def test_bc_suffix(self) -> None:
        assert parse_date("100 BC").bce is True

    def test_b_dot_c_dot_suffix(self) -> None:
        assert parse_date("100 B.C.").bce is True

    def test_no_bce_suffix_defaults_false(self) -> None:
        assert parse_date("1900").bce is False


class TestParseDateDualStyleYear:
    def test_dual_style_year_alone(self) -> None:
        date = parse_date("1750/51")
        assert date is not None
        assert date.year == 1750
        assert date.dual_style_year == 1751

    def test_dual_style_year_with_month(self) -> None:
        date = parse_date("MAR 1750/51")
        assert date is not None
        assert date.month == 3
        assert date.year == 1750
        assert date.dual_style_year == 1751

    def test_dual_style_year_with_day_and_month(self) -> None:
        date = parse_date("25 MAR 1750/51")
        assert date is not None
        assert date.day == 25
        assert date.year == 1750
        assert date.dual_style_year == 1751

    def test_no_dual_style_suffix_leaves_it_none(self) -> None:
        assert parse_date("1900").dual_style_year is None

    def test_malformed_dual_style_suffix_is_rejected(self) -> None:
        # The alternate year indicator must be exactly two digits.
        assert parse_date("1750/5") is None
        assert parse_date("1750/abc") is None

    def test_century_rollover_suffix(self) -> None:
        date = parse_date("1699/00")
        assert date is not None
        assert date.year == 1699
        assert date.dual_style_year == 1700


class TestParseDateInconsistentDualStyleYear:
    """A well-formed suffix that contradicts the year keeps the year only.

    The suffix must be the last two digits of ``year + 1``. When it isn't,
    the year itself is still perfectly good data, so it is kept and only
    ``dual_style_year`` is dropped — the module never invents a value that
    wasn't in the file, and ``raw`` still holds the original.

    This is a *semantic* check, distinct from the *syntactic* one above:
    ``"1750/5"`` isn't a dual-style token at all (rejected outright),
    whereas ``"1750/99"`` is one that happens to disagree with itself.
    """

    def test_inconsistent_suffix_drops_only_the_dual_year(self) -> None:
        date = parse_date("1750/99")
        assert date is not None
        assert date.year == 1750
        assert date.dual_style_year is None

    def test_inconsistent_suffix_with_full_date_keeps_day_and_month(self) -> None:
        date = parse_date("25 MAR 1750/99")
        assert date is not None
        assert (date.day, date.month, date.year) == (25, 3, 1750)
        assert date.dual_style_year is None

    def test_off_by_one_suffix_is_rejected(self) -> None:
        # 1750/52 is not "1750 or 1751" — the suffix must be year + 1.
        assert parse_date("1750/52").dual_style_year is None

    def test_suffix_equal_to_the_year_itself_is_rejected(self) -> None:
        assert parse_date("1750/50").dual_style_year is None


class TestParseDateCalendarEscapes:
    def test_julian_escape(self) -> None:
        date = parse_date("@#DJULIAN@ 15 MAR 1750")
        assert date is not None
        assert date.calendar == "JULIAN"
        assert date.year == 1750
        assert date.month == 3
        assert date.day == 15

    def test_hebrew_escape_preserves_month_name_but_not_month_number(self) -> None:
        # Hebrew month names (TSH, CSH, ...) are a different vocabulary
        # from the Gregorian/Julian one this module translates to numbers.
        date = parse_date("@#DHEBREW@ 10 TSH 5750")
        assert date is not None
        assert date.calendar == "HEBREW"
        assert date.month_name == "TSH"
        assert date.month is None
        assert date.year == 5750
        assert date.day == 10

    def test_french_republican_escape(self) -> None:
        date = parse_date("@#DFRENCH R@ VEND 5")
        assert date is not None
        assert date.calendar == "FRENCH_R"
        assert date.month_name == "VEND"
        assert date.month is None

    def test_unknown_calendar_escape(self) -> None:
        date = parse_date("@#DUNKNOWN@ 1900")
        assert date is not None
        assert date.calendar == "UNKNOWN"


class TestParseDateTolerance:
    def test_unrecognized_month_name_keeps_month_name_but_month_is_none(self) -> None:
        # Real-world tolerance: a garbled/unknown month token shouldn't
        # discard the whole date — the year is still useful.
        date = parse_date("FOO 1900")
        assert date is not None
        assert date.month_name == "FOO"
        assert date.month is None
        assert date.year == 1900

    def test_leading_zero_on_day_is_tolerated(self) -> None:
        # Spec discourages a leading zero on DAY, but real exports do it
        # constantly — must not reject the date over it.
        date = parse_date("01 JAN 1900")
        assert date is not None
        assert date.day == 1


class TestParseDateRejectsUnrecognizedInput:
    def test_empty_string_returns_none(self) -> None:
        assert parse_date("") is None

    def test_whitespace_only_returns_none(self) -> None:
        assert parse_date("   ") is None

    def test_short_year_is_tolerated(self) -> None:
        # GEDCOM 5.5.5's own annotations call the "years must be padded
        # to 3 digits" demand obsolete, and short years are real (French
        # Republican dates start at year 1) — must not be rejected.
        date = parse_date("12")
        assert date is not None
        assert date.year == 12

    def test_year_longer_than_four_digits_returns_none(self) -> None:
        assert parse_date("12345") is None

    def test_too_many_tokens_returns_none(self) -> None:
        assert parse_date("this is not a date at all") is None

    def test_bare_calendar_escape_with_nothing_after_returns_none(self) -> None:
        assert parse_date("@#DJULIAN@") is None


class TestParseDateValuePlainDate:
    def test_plain_date(self) -> None:
        value = parse_date_value("15 MAR 1900")
        assert value.kind == "date"
        assert value.modifier is None
        assert value.date == GedcomDate(
            year=1900, month=3, day=15, month_name="MAR", calendar="GREGORIAN"
        )
        assert value.date2 is None
        assert value.phrase is None
        assert value.raw == "15 MAR 1900"


class TestParseDateValueApproximated:
    def test_abt(self) -> None:
        value = parse_date_value("ABT 1900")
        assert value.kind == "approximated"
        assert value.modifier == "ABT"
        assert value.date is not None
        assert value.date.year == 1900

    def test_cal(self) -> None:
        value = parse_date_value("CAL 12 MAR 1900")
        assert value.kind == "approximated"
        assert value.modifier == "CAL"
        # The inner <DATE> must still be fully parsed, not just detected.
        assert value.date == GedcomDate(
            year=1900, month=3, day=12, month_name="MAR", calendar="GREGORIAN"
        )
        assert value.date2 is None
        assert value.phrase is None

    def test_est(self) -> None:
        value = parse_date_value("EST @#DJULIAN@ 1900")
        assert value.kind == "approximated"
        assert value.modifier == "EST"
        assert value.date is not None
        # A calendar escape inside a modified date must survive too.
        assert value.date.calendar == "JULIAN"
        assert value.date.year == 1900


class TestParseDateValueRange:
    def test_bef(self) -> None:
        value = parse_date_value("BEF 1900")
        assert value.kind == "range"
        assert value.modifier == "BEF"
        assert value.date is not None
        assert value.date.year == 1900
        assert value.date2 is None

    def test_aft(self) -> None:
        value = parse_date_value("AFT 1900")
        assert value.kind == "range"
        assert value.modifier == "AFT"

    def test_bet_and(self) -> None:
        value = parse_date_value("BET 1904 AND 1915")
        assert value.kind == "range"
        assert value.modifier == "BET"
        assert value.date is not None
        assert value.date.year == 1904
        assert value.date2 is not None
        assert value.date2.year == 1915

    def test_bet_and_with_full_dates(self) -> None:
        value = parse_date_value("BET 1 JAN 1852 AND 31 DEC 1852")
        assert value.date is not None
        assert (value.date.day, value.date.month, value.date.year) == (1, 1, 1852)
        assert value.date2 is not None
        assert (value.date2.day, value.date2.month, value.date2.year) == (31, 12, 1852)


class TestParseDateValuePeriod:
    def test_from_only(self) -> None:
        value = parse_date_value("FROM 1904")
        assert value.kind == "period"
        assert value.modifier == "FROM"
        assert value.date is not None
        assert value.date.year == 1904
        assert value.date2 is None

    def test_to_only(self) -> None:
        value = parse_date_value("TO 1915")
        assert value.kind == "period"
        assert value.modifier == "TO"
        assert value.date is not None
        assert value.date.year == 1915
        assert value.date2 is None

    def test_from_to(self) -> None:
        value = parse_date_value("FROM 1904 TO 1915")
        assert value.kind == "period"
        assert value.modifier == "FROM"
        assert value.date is not None
        assert value.date.year == 1904
        assert value.date2 is not None
        assert value.date2.year == 1915


class TestParseDateValuePhrase:
    def test_phrase_strips_parentheses(self) -> None:
        value = parse_date_value("(sometime before the war)")
        assert value.kind == "phrase"
        assert value.modifier is None
        assert value.date is None
        assert value.phrase == "sometime before the war"

    def test_phrase_raw_keeps_parentheses(self) -> None:
        value = parse_date_value("(unknown)")
        assert value.raw == "(unknown)"


class TestParseDateValueInterpreted:
    def test_interpreted(self) -> None:
        value = parse_date_value("INT 1900 (about the turn of the century)")
        assert value.kind == "interpreted"
        assert value.modifier == "INT"
        assert value.date is not None
        assert value.date.year == 1900
        assert value.phrase == "about the turn of the century"


class TestParseDateValueTruncatedRangesAndPeriods:
    """A range/period missing one endpoint keeps the endpoint it has.

    Splitting on the standalone ``AND``/``TO`` token (rather than on the
    substring ``" AND "``) is what makes this work: a trailing keyword no
    longer glues itself to the date and takes it down with it.
    """

    def test_bet_with_missing_second_date_keeps_the_first(self) -> None:
        value = parse_date_value("BET 1900 AND")
        assert value.kind == "range"
        assert value.modifier == "BET"
        assert value.date is not None
        assert value.date.year == 1900
        assert value.date2 is None

    def test_bet_with_missing_first_date_keeps_the_second(self) -> None:
        value = parse_date_value("BET AND 1915")
        assert value.kind == "range"
        assert value.date is None
        assert value.date2 is not None
        assert value.date2.year == 1915

    def test_from_with_missing_second_date_keeps_the_first(self) -> None:
        value = parse_date_value("FROM 1904 TO")
        assert value.kind == "period"
        assert value.modifier == "FROM"
        assert value.date is not None
        assert value.date.year == 1904
        assert value.date2 is None

    def test_bet_with_no_dates_at_all_still_reports_the_kind(self) -> None:
        value = parse_date_value("BET AND")
        assert value.kind == "range"
        assert value.modifier == "BET"
        assert value.date is None
        assert value.date2 is None

    def test_full_dates_around_the_keyword_still_split_correctly(self) -> None:
        # The token-based split must not regress the ordinary case, where
        # each endpoint is itself several tokens.
        value = parse_date_value("BET 1 JAN 1852 AND 31 DEC 1852")
        assert value.date is not None
        assert (value.date.day, value.date.month, value.date.year) == (1, 1, 1852)
        assert value.date2 is not None
        assert (value.date2.day, value.date2.month, value.date2.year) == (31, 12, 1852)

    def test_calendar_escape_survives_the_token_split(self) -> None:
        # "@#DJULIAN@" contains a space in "@#DFRENCH R@"-style escapes, so
        # a token split must rejoin the endpoint intact.
        value = parse_date_value("BET @#DJULIAN@ 1700 AND @#DJULIAN@ 1701")
        assert value.date is not None
        assert value.date.calendar == "JULIAN"
        assert value.date2 is not None
        assert value.date2.calendar == "JULIAN"

    def test_french_republican_escape_with_internal_space_survives(self) -> None:
        value = parse_date_value("BET @#DFRENCH R@ 5 AND @#DFRENCH R@ 6")
        assert value.date is not None
        assert value.date.calendar == "FRENCH_R"
        assert value.date.year == 5
        assert value.date2 is not None
        assert value.date2.year == 6


class TestParseDateValueIsCaseInsensitiveAboutModifiers:
    """Lowercase modifiers are accepted and normalized to the spec's form.

    GEDCOM writes these keywords in uppercase, but a lowercase one used to
    be swallowed as a month name (``"abt 1900"`` parsed as a plain date
    with ``month_name="ABT"``), which looks like success while being
    wrong. No month abbreviation collides with any modifier, so accepting
    either case is free.
    """

    def test_lowercase_abt(self) -> None:
        value = parse_date_value("abt 1900")
        assert value.kind == "approximated"
        assert value.modifier == "ABT"
        assert value.date is not None
        assert value.date.year == 1900
        assert value.date.month_name is None

    def test_mixed_case_modifier(self) -> None:
        value = parse_date_value("Abt 1900")
        assert value.kind == "approximated"
        assert value.modifier == "ABT"

    def test_lowercase_bef(self) -> None:
        value = parse_date_value("bef 1900")
        assert value.kind == "range"
        assert value.modifier == "BEF"

    def test_lowercase_bet_and(self) -> None:
        value = parse_date_value("bet 1904 and 1915")
        assert value.kind == "range"
        assert value.modifier == "BET"
        assert value.date is not None
        assert value.date.year == 1904
        assert value.date2 is not None
        assert value.date2.year == 1915

    def test_lowercase_from_to(self) -> None:
        value = parse_date_value("from 1904 to 1915")
        assert value.kind == "period"
        assert value.modifier == "FROM"
        assert value.date is not None
        assert value.date.year == 1904
        assert value.date2 is not None
        assert value.date2.year == 1915

    def test_lowercase_int(self) -> None:
        value = parse_date_value("int 1900 (turn of the century)")
        assert value.kind == "interpreted"
        assert value.modifier == "INT"
        assert value.date is not None
        assert value.date.year == 1900
        assert value.phrase == "turn of the century"

    def test_a_month_name_is_still_not_mistaken_for_a_modifier(self) -> None:
        # Guards the assumption the case-insensitivity rests on: no month
        # abbreviation collides with a modifier keyword.
        value = parse_date_value("mar 1900")
        assert value.kind == "date"
        assert value.date is not None
        assert value.date.month == 3


class TestParseDateValueTolerance:
    def test_unparseable_inner_date_of_approximated_yields_none_date(self) -> None:
        # Graceful degradation: the modifier is still recognized even
        # though what follows isn't a valid <DATE> — raw is untouched.
        value = parse_date_value("ABT some unparseable garbage")
        assert value.kind == "approximated"
        assert value.modifier == "ABT"
        assert value.date is None
        assert value.raw == "ABT some unparseable garbage"

    def test_completely_unrecognized_text_falls_back_to_plain_date_with_none(self) -> None:
        value = parse_date_value("this is not a date at all")
        assert value.kind == "date"
        assert value.date is None
        assert value.raw == "this is not a date at all"

    def test_surrounding_whitespace_is_stripped_but_raw_is_original(self) -> None:
        value = parse_date_value("  1900  ")
        assert value.date is not None
        assert value.date.year == 1900
        assert value.raw == "  1900  "


class TestFormatDate:
    """``format_date`` is ``parse_date``'s counterpart: GedcomDate -> text.

    Deliberately narrow: only a complete day-month-year date can be
    reformatted without guessing or losing information. Everything else
    (a bare year, an approximate/range/period ``DateValue``, a Hebrew or
    French Republican month never translated to a number) comes back
    ``None`` rather than a best-effort guess — the caller still has
    ``DateValue.raw`` to fall back to, exactly as with ``parse_date``.
    """

    def test_full_date_with_default_format(self) -> None:
        assert format_date(parse_date("15 MAR 1900")) == "1900-03-15"

    def test_full_date_with_custom_format(self) -> None:
        date = parse_date("15 MAR 1900")
        assert format_date(date, "{day:02d}.{month:02d}.{year:04d}") == "15.03.1900"

    def test_single_digit_day_and_month_are_zero_padded_by_default(self) -> None:
        assert format_date(parse_date("5 JUN 1900")) == "1900-06-05"

    def test_none_input_yields_none(self) -> None:
        assert format_date(None) is None

    def test_unparseable_raw_string_yields_none_through_parse_date(self) -> None:
        assert format_date(parse_date("not a date")) is None

    def test_year_only_yields_none(self) -> None:
        assert format_date(parse_date("1900")) is None

    def test_month_and_year_without_day_yields_none(self) -> None:
        assert format_date(parse_date("MAR 1900")) is None

    def test_julian_calendar_full_date_still_formats(self) -> None:
        date = parse_date("@#DJULIAN@ 15 MAR 1900")
        assert format_date(date) == "1900-03-15"

    def test_hebrew_calendar_never_formats(self) -> None:
        # GedcomDate.month is always None for Hebrew (month_name is kept
        # verbatim, never translated to a number), so even a full-looking
        # Hebrew date has nothing format_date can use.
        date = parse_date("@#DHEBREW@ 7 TSH 5661")
        assert date is not None and date.day == 7 and date.year == 5661
        assert format_date(date) is None

    def test_bce_year_formats_the_bare_number(self) -> None:
        # bce isn't reflected in the output — the caller must check
        # date.bce and choose its own convention (a leading "-", a "BCE"
        # suffix, ...), the same way calendar names aren't translated.
        assert format_date(parse_date("15 MAR 100 BCE")) == "0100-03-15"

    def test_unknown_key_in_the_template_raises(self) -> None:
        # The one thing in this module that may raise, and only on a
        # caller-supplied template: swallowing it would hide a bug in
        # the calling code, which is not what the never-raises rule for
        # *file data* is protecting.
        with pytest.raises(KeyError):
            format_date(parse_date("15 MAR 1900"), "{hour:02d}")

    def test_nonsensical_format_code_raises(self) -> None:
        with pytest.raises(ValueError):
            format_date(parse_date("15 MAR 1900"), "{year:s}")

    def test_a_bad_template_is_not_reached_when_there_is_no_date(self) -> None:
        # Nothing to format, so nothing to complain about — the None
        # check comes first.
        assert format_date(None, "{hour:02d}") is None

    def test_composes_with_parse_date_value_for_the_common_case(self) -> None:
        # The pattern a caller actually uses: Event.date is raw text,
        # parse_date_value gets the structured form, format_date renders
        # it — or falls back to the raw text for anything it can't.
        value = parse_date_value("15 MAR 1900")
        assert format_date(value.date) == "1900-03-15"


class TestFormatDateValue:
    """The display counterpart: a raw ``DATE`` line value to printable text.

    Where ``format_date`` refuses to guess and answers ``None``, this one
    has to answer *something* — it exists for output, and printing
    "None" next to a name helps nobody. It degrades instead: the
    formatted date, else the date exactly as the file wrote it, else the
    caller's placeholder.
    """

    def test_full_date_is_formatted(self) -> None:
        assert format_date_value("15 MAR 1900") == "1900-03-15"

    def test_custom_format(self) -> None:
        assert format_date_value("15 MAR 1900", "{day:02d}.{month:02d}.{year:04d}") == "15.03.1900"

    def test_partial_date_falls_back_to_the_original_text(self) -> None:
        assert format_date_value("1868") == "1868"

    def test_approximate_date_falls_back_to_the_original_text(self) -> None:
        # "ABT 1943" carries information that no day/month/year template
        # can express; dropping the ABT would be a lie.
        assert format_date_value("ABT 1943") == "ABT 1943"

    def test_range_falls_back_to_the_original_text(self) -> None:
        assert format_date_value("BET 1900 AND 1905") == "BET 1900 AND 1905"

    def test_unparseable_text_falls_back_to_itself(self) -> None:
        assert format_date_value("sometime after the war") == "sometime after the war"

    def test_missing_date_uses_the_placeholder(self) -> None:
        assert format_date_value(None) == ""

    def test_custom_placeholder(self) -> None:
        assert format_date_value(None, missing="unknown") == "unknown"

    def test_empty_string_is_not_a_date_but_is_not_missing_either(self) -> None:
        # A DATE line with no value is malformed, not absent; report it
        # as the empty text it is rather than as the placeholder.
        assert format_date_value("", missing="unknown") == ""

    def test_never_returns_none_whatever_the_input(self) -> None:
        for raw in ("15 MAR 1900", "1900", "ABT 1900", "", "rubbish", None):
            assert isinstance(format_date_value(raw), str)
