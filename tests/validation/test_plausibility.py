"""Tests for piast.validation.plausibility: facts that cannot all be true."""

from __future__ import annotations

import pytest

from piast.model.document import GedcomDocument
from piast.validation.plausibility import check_plausibility, source_coverage
from tests.conftest import BuildDocument


def kinds(document: GedcomDocument) -> list[str]:
    return [issue.kind for issue in check_plausibility(document)]


def issues_of(document: GedcomDocument, kind: str) -> list[str | None]:
    return [issue.xref_id for issue in check_plausibility(document) if issue.kind == kind]


def person(
    xref: str, birth: str | None = None, death: str | None = None, **kwargs: str
) -> list[str]:
    lines = [f"0 @{xref}@ INDI", f"1 NAME {xref} /Test/"]
    if "sex" in kwargs:
        lines.append(f"1 SEX {kwargs['sex']}")
    if birth:
        lines += ["1 BIRT", f"2 DATE {birth}"]
    if death:
        lines += ["1 DEAT", f"2 DATE {death}"]
    if "famc" in kwargs:
        lines.append(f"1 FAMC @{kwargs['famc']}@")
    for family in kwargs.get("fams", "").split():
        lines.append(f"1 FAMS @{family}@")
    return lines


def family(xref: str, husband: str | None = None, wife: str | None = None,
           children: tuple[str, ...] = (), marriage: str | None = None) -> list[str]:
    lines = [f"0 @{xref}@ FAM"]
    if husband:
        lines.append(f"1 HUSB @{husband}@")
    if wife:
        lines.append(f"1 WIFE @{wife}@")
    lines += [f"1 CHIL @{child}@" for child in children]
    if marriage:
        lines += ["1 MARR", f"2 DATE {marriage}"]
    return lines


class TestOnePersonsOwnDates:
    def test_death_before_birth(self, build_document: BuildDocument) -> None:
        doc = build_document(person("I1", birth="1900", death="1890"))
        assert issues_of(doc, "death_before_birth") == ["@I1@"]

    def test_death_after_birth_is_fine(self, build_document: BuildDocument) -> None:
        # A one-person file has exactly one thing wrong with it, and the
        # dates are not it.
        doc = build_document(person("I1", birth="1900", death="1970"))
        assert kinds(doc) == ["unconnected_person"]

    def test_death_in_the_same_year_is_not_flagged(
        self, build_document: BuildDocument
    ) -> None:
        # Year-only dates cannot settle the order, and an infant death is
        # the commonest thing in a parish register.
        doc = build_document(person("I1", birth="1900", death="1900"))
        assert "death_before_birth" not in kinds(doc)

    def test_a_year_only_death_spans_the_whole_year(
        self, build_document: BuildDocument
    ) -> None:
        # Born in June, died "1900": the death could be any day of that
        # year, including December. Comparing the two starting points
        # would say he died before he was born.
        doc = build_document(person("I1", birth="5 JUN 1900", death="1900"))
        assert "death_before_birth" not in kinds(doc)

    def test_a_month_only_date_spans_the_whole_month(
        self, build_document: BuildDocument
    ) -> None:
        # "DEC 1900" reaches to the 31st, not just to the 1st, so a death
        # recorded that way cannot be ruled out by a birth on the 15th.
        doc = build_document(person("I1", birth="15 DEC 1900", death="DEC 1900"))
        assert "death_before_birth" not in kinds(doc)

    def test_same_year_with_days_known_is_settled(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(person("I1", birth="5 JUN 1900", death="3 JUN 1900"))
        assert issues_of(doc, "death_before_birth") == ["@I1@"]

    def test_an_approximate_date_that_still_contradicts(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(person("I1", birth="ABT 1900", death="ABT 1850"))
        assert issues_of(doc, "death_before_birth") == ["@I1@"]


class TestImpossibleDates:
    def test_the_thirty_first_of_february(self, build_document: BuildDocument) -> None:
        doc = build_document(person("I1", birth="31 FEB 1900"))
        assert issues_of(doc, "impossible_date") == ["@I1@"]

    def test_a_day_beyond_any_month(self, build_document: BuildDocument) -> None:
        doc = build_document(person("I1", birth="32 JAN 1900"))
        assert issues_of(doc, "impossible_date") == ["@I1@"]

    def test_the_twenty_ninth_of_february_in_a_leap_year_is_fine(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(person("I1", birth="29 FEB 1900"))
        assert "impossible_date" in kinds(doc)  # 1900 was not a leap year
        doc = build_document(person("I1", birth="29 FEB 1904"))
        assert "impossible_date" not in kinds(doc)

    def test_a_date_phrase_is_not_an_impossible_date(
        self, build_document: BuildDocument
    ) -> None:
        # Unparseable is not the same as contradictory; the spec
        # validator has its own opinion about those.
        doc = build_document(person("I1", birth="sometime after the war"))
        assert "impossible_date" not in kinds(doc)

    def test_a_reversed_range(self, build_document: BuildDocument) -> None:
        doc = build_document(person("I1", birth="BET 1900 AND 1890"))
        assert issues_of(doc, "reversed_date_range") == ["@I1@"]

    def test_a_forward_range_is_fine(self, build_document: BuildDocument) -> None:
        doc = build_document(person("I1", birth="BET 1890 AND 1900"))
        assert kinds(doc) == ["unconnected_person"]

    def test_a_reversed_period(self, build_document: BuildDocument) -> None:
        doc = build_document(person("I1", birth="FROM 1900 TO 1890"))
        assert issues_of(doc, "reversed_date_range") == ["@I1@"]


class TestQualifiedDates:
    """``BEF``, ``AFT``, ``ABT`` and the rest widen a date; they never narrow it."""

    @pytest.mark.parametrize("birth", ["BEF 1300", "TO 1300"])
    def test_an_open_start_allows_anything_earlier(
        self, build_document: BuildDocument, birth: str
    ) -> None:
        doc = build_document(
            [
                *person("I1", birth=birth, sex="M", fams="F1"),
                *family("F1", husband="I1", marriage="1299"),
            ]
        )
        assert kinds(doc) == []

    @pytest.mark.parametrize("death", ["AFT 1300", "FROM 1300"])
    def test_an_open_end_allows_anything_later(
        self, build_document: BuildDocument, death: str
    ) -> None:
        doc = build_document(
            [
                *person("I1", death=death, sex="M", fams="F1"),
                *family("F1", husband="I1", marriage="1340"),
            ]
        )
        assert kinds(doc) == []

    @pytest.mark.parametrize(
        ("birth", "death"),
        [("1900", "BEF 1890"), ("1900", "TO 1890"), ("AFT 1900", "1890"), ("FROM 1900", "1890")],
    )
    def test_the_closed_side_still_contradicts(
        self, build_document: BuildDocument, birth: str, death: str
    ) -> None:
        doc = build_document(person("I1", birth=birth, death=death))
        assert issues_of(doc, "death_before_birth") == ["@I1@"]

    @pytest.mark.parametrize(
        ("birth", "death"),
        [("5 JUN 1935", "BEF 1935"), ("AFT 1935", "5 JUN 1935"), ("AFT 1935", "1 JAN 1935")],
    )
    def test_the_named_year_itself_is_still_possible(
        self, build_document: BuildDocument, birth: str, death: str
    ) -> None:
        # "BEF 1935" is what people write for someone a 1935 document
        # already calls dead, so the death may well be in 1935.
        doc = build_document(person("I1", birth=birth, death=death))
        assert "death_before_birth" not in kinds(doc)

    def test_a_mother_born_after_some_year_has_no_known_greatest_age(
        self, build_document: BuildDocument
    ) -> None:
        def births(mother: str) -> list[str]:
            return [
                *person("IMUM", birth=mother, sex="F", fams="F1"),
                *person("IKID", birth="1860", famc="F1"),
                *family("F1", wife="IMUM", children=("IKID",)),
            ]

        assert kinds(build_document(births("AFT 1800"))) == []
        assert kinds(build_document(births("BEF 1800"))) == ["mother_too_old"]

    def test_a_parent_born_before_some_year_has_no_known_least_age(
        self, build_document: BuildDocument
    ) -> None:
        def births(father: str) -> list[str]:
            return [
                *person("IDAD", birth=father, sex="M", fams="F1"),
                *person("IKID", birth="1908", famc="F1"),
                *family("F1", husband="IDAD", children=("IKID",)),
            ]

        assert kinds(build_document(births("BEF 1900"))) == []
        assert kinds(build_document(births("AFT 1900"))) == ["parent_too_young"]

    @pytest.mark.parametrize("word", ["ABT", "CAL", "EST"])
    def test_about_means_ten_years_either_way(
        self, build_document: BuildDocument, word: str
    ) -> None:
        def report(birth: str, death: str) -> list[str | None]:
            return issues_of(
                build_document(person("I1", birth=birth, death=death)), "death_before_birth"
            )

        assert report(f"{word} 1900", "1 JAN 1890") == []
        assert report(f"{word} 1900", "31 DEC 1889") == ["@I1@"]
        assert report("1910", f"{word} 1900") == []
        assert report("1911", f"{word} 1900") == ["@I1@"]

    def test_two_approximate_dates_are_both_widened(self, build_document: BuildDocument) -> None:
        doc = build_document(person("I1", birth="ABT 1900", death="ABT 1885"))
        assert "death_before_birth" not in kinds(doc)

    def test_about_a_day_is_not_that_day(self, build_document: BuildDocument) -> None:
        # Sibling gaps are measured only between exact days.
        doc = build_document(
            [
                *person("IONE", birth="ABT 5 JUN 1900", famc="F1"),
                *person("ITWO", birth="10 SEP 1900", famc="F1"),
                *family("F1", children=("IONE", "ITWO")),
            ]
        )
        assert kinds(doc) == []

    def test_an_interpreted_date_is_taken_as_interpreted(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(person("I1", birth="1900", death="INT 1899 (last Easter)"))
        assert issues_of(doc, "death_before_birth") == ["@I1@"]

    @pytest.mark.parametrize(
        "range_", ["BET 1200 AND 1210", "FROM 1200 TO 1210", "BET 1210 AND 1200"]
    )
    def test_a_range_reaches_to_both_its_ends(
        self, build_document: BuildDocument, range_: str
    ) -> None:
        # Even a reversed one: which end is wrong is not known.
        def report(birth: str, death: str) -> list[str | None]:
            return issues_of(
                build_document(person("I1", birth=birth, death=death)), "death_before_birth"
            )

        assert report(range_, "1200") == []
        assert report(range_, "1199") == ["@I1@"]
        assert report("1210", range_) == []
        assert report("1211", range_) == ["@I1@"]

    @pytest.mark.parametrize(
        "death", ["BET 1200 AND @#DJULIAN@ 1300", "FROM 1200 TO @#DJULIAN@ 1300"]
    )
    def test_a_range_with_one_unreadable_end_is_open_there(
        self, build_document: BuildDocument, death: str
    ) -> None:
        def report(birth: str, marriage: str) -> list[str]:
            return kinds(
                build_document(
                    [
                        *person("I1", birth=birth, death=death, sex="M", fams="F1"),
                        *family("F1", husband="I1", marriage=marriage),
                    ]
                )
            )

        assert report("1180", "1250") == []
        assert report("1180", "1170") == ["marriage_before_birth"]

    def test_a_range_with_only_a_readable_end(self, build_document: BuildDocument) -> None:
        doc = build_document(person("I1", birth="BET @#DJULIAN@ 1200 AND 1300", death="1250"))
        assert "death_before_birth" not in kinds(doc)
        doc = build_document(person("I1", birth="1310", death="BET @#DJULIAN@ 1200 AND 1300"))
        assert issues_of(doc, "death_before_birth") == ["@I1@"]

    @pytest.mark.parametrize(
        ("birth", "death", "contradicts"),
        [
            # February 1750/51 comes after June 1750: the year turned in March.
            ("5 JUN 1750", "11 FEB 1750/51", False),
            ("5 JUN 1751", "11 FEB 1750/51", True),
            # Another line of the same file may count the years the other way.
            ("11 FEB 1750/51", "12 FEB 1750", False),
            ("11 FEB 1750/51", "10 FEB 1750", True),
            ("1751", "1750/51", False),
            ("1750/51", "1750", False),
        ],
    )
    def test_a_dual_year_may_be_either_year(
        self, build_document: BuildDocument, birth: str, death: str, contradicts: bool
    ) -> None:
        doc = build_document(person("I1", birth=birth, death=death))
        assert ("death_before_birth" in kinds(doc)) is contradicts

    def test_a_day_without_a_readable_month_says_only_the_year(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(person("I1", birth="20 XYZ 1900", death="2 JAN 1900"))
        assert "death_before_birth" not in kinds(doc)
        doc = build_document(person("I1", birth="31 DEC 1900", death="2 XYZ 1900"))
        assert "death_before_birth" not in kinds(doc)


class TestDatesFromOtherCalendars:
    """``impossible_date`` is for days that do not exist, not for unusual ones."""

    @pytest.mark.parametrize(
        "date",
        [
            "@#DJULIAN@ 25 JAN 1300",
            "@#DJULIAN@ 29 FEB 1700",  # a leap year there, not in the Gregorian
            "@#DHEBREW@ 2 TVT 5758",
            "@#DFRENCH R@ 6 COMP 3",
            "44 BC",
            "29 FEB 45 BC",
            "29 FEB 1751/52",
            "@#DJULIAN@ 29 FEB 1751/52",
            "9999/00",  # nonsense, but not a reason to crash
            "29 FEB 1500",  # before 1582 an unmarked date is a Julian one
            "BET 1200 AND @#DJULIAN@ 1300",
        ],
    )
    def test_a_real_day_is_not_impossible(self, build_document: BuildDocument, date: str) -> None:
        assert kinds(build_document(person("I1", birth=date))) == ["unconnected_person"]

    @pytest.mark.parametrize(
        "date",
        [
            "@#DJULIAN@ 30 FEB 1300",
            "@#DJULIAN@ 29 FEB 1701",
            "31 APR 44 BC",
            "29 FEB 1750/51",
            "29 FEB 1700",
            "0 JAN 1900",
            "45 XYZ 1900",  # whatever the month, it had no such day
            "ABT 31 FEB 1900",
            "BET 1890 AND 31 FEB 1900",
            "0",  # no calendar has a year 0
            "@#DJULIAN@ 0",
        ],
    )
    def test_a_day_that_never_was_is_reported(
        self, build_document: BuildDocument, date: str
    ) -> None:
        doc = build_document(person("I1", birth=date))
        assert issues_of(doc, "impossible_date") == ["@I1@"]

    @pytest.mark.parametrize(
        ("birth", "death"),
        [
            ("44 BC", "10"),
            ("@#DHEBREW@ 5758", "1999"),
            # 1 JAN 1701 in the Julian calendar was 12 JAN in the Gregorian.
            ("5 JAN 1701", "@#DJULIAN@ 1 JAN 1701"),
        ],
    )
    def test_dates_of_different_reckonings_are_not_compared(
        self, build_document: BuildDocument, birth: str, death: str
    ) -> None:
        doc = build_document(person("I1", birth=birth, death=death))
        assert "death_before_birth" not in kinds(doc)

    def test_an_impossible_date_settles_no_order(self, build_document: BuildDocument) -> None:
        doc = build_document(person("I1", birth="31 FEB 1900", death="1890"))
        assert "death_before_birth" not in kinds(doc)


class TestParentsAndChildren:
    def test_a_child_born_before_its_parent(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                *person("IDAD", birth="1950", sex="M", fams="F1"),
                *person("IKID", birth="1900", famc="F1"),
                *family("F1", husband="IDAD", children=("IKID",)),
            ]
        )
        assert issues_of(doc, "child_born_before_parent") == ["@IKID@"]

    def test_a_parent_far_too_young(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                *person("IDAD", birth="1950", sex="M", fams="F1"),
                *person("IKID", birth="1958", famc="F1"),
                *family("F1", husband="IDAD", children=("IKID",)),
            ]
        )
        assert issues_of(doc, "parent_too_young") == ["@IKID@"]

    def test_a_plausible_young_parent_is_left_alone(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                *person("IMUM", birth="1900", sex="F", fams="F1"),
                *person("IKID", birth="1916", famc="F1"),
                *family("F1", wife="IMUM", children=("IKID",)),
            ]
        )
        assert kinds(doc) == []

    def test_a_parent_who_might_just_have_been_old_enough(
        self, build_document: BuildDocument
    ) -> None:
        # Both years only: the father could have been eleven, but he
        # could equally have been thirteen. The bound has to be taken
        # from the most forgiving reading, or every parish file with a
        # young father in it fills the report with maybes.
        doc = build_document(
            [
                *person("IDAD", birth="1900", sex="M", fams="F1"),
                *person("IKID", birth="1912", famc="F1"),
                *family("F1", husband="IDAD", children=("IKID",)),
            ]
        )
        assert kinds(doc) == []

    def test_a_mother_who_might_still_have_been_under_the_limit(
        self, build_document: BuildDocument
    ) -> None:
        # The mirror image: 1900 to 1955 could be fifty-four years or
        # fifty-six, so the check must use the smallest gap the dates
        # allow before calling her too old.
        doc = build_document(
            [
                *person("IMUM", birth="1900", sex="F", fams="F1"),
                *person("IKID", birth="1955", famc="F1"),
                *family("F1", wife="IMUM", children=("IKID",)),
            ]
        )
        assert kinds(doc) == []

    def test_a_mother_past_childbearing_age(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                *person("IMUM", birth="1900", sex="F", fams="F1"),
                *person("IKID", birth="1965", famc="F1"),
                *family("F1", wife="IMUM", children=("IKID",)),
            ]
        )
        assert issues_of(doc, "mother_too_old") == ["@IKID@"]

    def test_an_old_father_is_not_flagged(self, build_document: BuildDocument) -> None:
        # Biology is not symmetric here, and neither is the check.
        doc = build_document(
            [
                *person("IDAD", birth="1900", sex="M", fams="F1"),
                *person("IKID", birth="1965", famc="F1"),
                *family("F1", husband="IDAD", children=("IKID",)),
            ]
        )
        assert "mother_too_old" not in kinds(doc)

    def test_a_mother_who_died_before_the_birth(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                *person("IMUM", birth="1900", death="1930", sex="F", fams="F1"),
                *person("IKID", birth="1935", famc="F1"),
                *family("F1", wife="IMUM", children=("IKID",)),
            ]
        )
        assert issues_of(doc, "mother_died_before_birth") == ["@IKID@"]

    def test_a_mother_dying_the_same_year_is_not_flagged(
        self, build_document: BuildDocument
    ) -> None:
        # Death in childbirth is common; the year alone cannot order them.
        doc = build_document(
            [
                *person("IMUM", birth="1900", death="1935", sex="F", fams="F1"),
                *person("IKID", birth="1935", famc="F1"),
                *family("F1", wife="IMUM", children=("IKID",)),
            ]
        )
        assert "mother_died_before_birth" not in kinds(doc)

    def test_a_father_dead_well_over_nine_months_before(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                *person("IDAD", birth="1900", death="1930", sex="M", fams="F1"),
                *person("IKID", birth="1935", famc="F1"),
                *family("F1", husband="IDAD", children=("IKID",)),
            ]
        )
        assert issues_of(doc, "father_died_before_conception") == ["@IKID@"]

    def test_a_posthumous_child_is_allowed(self, build_document: BuildDocument) -> None:
        # Born five months after the father's death: entirely possible,
        # and exactly what the nine-month window is for.
        doc = build_document(
            [
                *person("IDAD", birth="1900", death="1 JAN 1935", sex="M", fams="F1"),
                *person("IKID", birth="1 JUN 1935", famc="F1"),
                *family("F1", husband="IDAD", children=("IKID",)),
            ]
        )
        assert "father_died_before_conception" not in kinds(doc)

    def test_an_adoptive_parent_is_not_judged_biologically(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                *person("IMUM", birth="1900", sex="F", fams="F1"),
                "0 @IKID@ INDI",
                "1 BIRT",
                "2 DATE 1965",
                "1 FAMC @F1@",
                "2 PEDI adopted",
                *family("F1", wife="IMUM", children=("IKID",)),
            ]
        )
        assert kinds(doc) == []


class TestSiblings:
    def test_births_too_close_together(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                *person("IMUM", birth="1900", sex="F", fams="F1"),
                *person("IA", birth="1 JAN 1930", famc="F1"),
                *person("IB", birth="1 MAY 1930", famc="F1"),
                *family("F1", wife="IMUM", children=("IA", "IB")),
            ]
        )
        assert "siblings_born_too_close" in kinds(doc)

    def test_twins_on_the_same_day_are_fine(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                *person("IMUM", birth="1900", sex="F", fams="F1"),
                *person("IA", birth="1 JAN 1930", famc="F1"),
                *person("IB", birth="1 JAN 1930", famc="F1"),
                *family("F1", wife="IMUM", children=("IA", "IB")),
            ]
        )
        assert "siblings_born_too_close" not in kinds(doc)

    def test_twins_over_midnight_are_fine(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                *person("IMUM", birth="1900", sex="F", fams="F1"),
                *person("IA", birth="31 DEC 1929", famc="F1"),
                *person("IB", birth="1 JAN 1930", famc="F1"),
                *family("F1", wife="IMUM", children=("IA", "IB")),
            ]
        )
        assert "siblings_born_too_close" not in kinds(doc)

    def test_a_normal_gap_is_fine(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                *person("IMUM", birth="1900", sex="F", fams="F1"),
                *person("IA", birth="1 JAN 1930", famc="F1"),
                *person("IB", birth="1 JAN 1932", famc="F1"),
                *family("F1", wife="IMUM", children=("IA", "IB")),
            ]
        )
        assert kinds(doc) == []

    def test_one_exact_date_and_one_year_is_still_not_enough(
        self, build_document: BuildDocument
    ) -> None:
        # The commonest shape in a real file: one sibling's date known to
        # the day, the other's only to the year. Reading the vague one as
        # 1 January puts them 59 days apart, which is fiction.
        doc = build_document(
            [
                *person("IMUM", birth="1900", sex="F", fams="F1"),
                *person("IA", birth="1 MAR 1930", famc="F1"),
                *person("IB", birth="1930", famc="F1"),
                *family("F1", wife="IMUM", children=("IA", "IB")),
            ]
        )
        assert kinds(doc) == []

    def test_year_only_dates_are_not_guessed_at(
        self, build_document: BuildDocument
    ) -> None:
        # Two siblings both recorded as "1930" may be eleven months
        # apart; without days there is nothing to report.
        doc = build_document(
            [
                *person("IMUM", birth="1900", sex="F", fams="F1"),
                *person("IA", birth="1930", famc="F1"),
                *person("IB", birth="1930", famc="F1"),
                *family("F1", wife="IMUM", children=("IA", "IB")),
            ]
        )
        assert "siblings_born_too_close" not in kinds(doc)


class TestMarriages:
    def test_a_marriage_after_a_spouses_death(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                *person("IH", birth="1900", death="1930", sex="M", fams="F1"),
                *person("IW", birth="1905", sex="F", fams="F1"),
                *family("F1", husband="IH", wife="IW", marriage="1935"),
            ]
        )
        assert issues_of(doc, "marriage_after_death") == ["@F1@"]

    def test_a_marriage_before_a_spouses_birth(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                *person("IH", birth="1900", sex="M", fams="F1"),
                *person("IW", birth="1950", sex="F", fams="F1"),
                *family("F1", husband="IH", wife="IW", marriage="1925"),
            ]
        )
        assert issues_of(doc, "marriage_before_birth") == ["@F1@"]

    def test_an_ordinary_marriage(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                *person("IH", birth="1900", death="1970", sex="M", fams="F1"),
                *person("IW", birth="1905", death="1980", sex="F", fams="F1"),
                *family("F1", husband="IH", wife="IW", marriage="1925"),
            ]
        )
        assert kinds(doc) == []


class TestRolesAndStructure:
    def test_a_woman_recorded_as_husband(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                *person("IH", sex="F", fams="F1"),
                *family("F1", husband="IH"),
            ]
        )
        assert issues_of(doc, "sex_does_not_match_role") == ["@IH@"]

    def test_a_man_recorded_as_wife(self, build_document: BuildDocument) -> None:
        doc = build_document([*person("IW", sex="M", fams="F1"), *family("F1", wife="IW")])
        assert issues_of(doc, "sex_does_not_match_role") == ["@IW@"]

    def test_an_unrecorded_sex_is_not_a_contradiction(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document([*person("IH", fams="F1"), *family("F1", husband="IH")])
        assert kinds(doc) == []

    def test_someone_who_is_their_own_ancestor(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "1 FAMS @F2@",
                "0 @I2@ INDI",
                "1 FAMC @F2@",
                "1 FAMS @F1@",
                "0 @F1@ FAM",
                "1 HUSB @I2@",
                "1 CHIL @I1@",
                "0 @F2@ FAM",
                "1 HUSB @I1@",
                "1 CHIL @I2@",
            ]
        )
        assert sorted(issues_of(doc, "ancestor_cycle")) == ["@I1@", "@I2@"]

    def test_an_ordinary_pedigree_has_no_cycle(self, sample_tree: GedcomDocument) -> None:
        assert "ancestor_cycle" not in kinds(sample_tree)

    def test_a_person_linked_to_nobody(self, build_document: BuildDocument) -> None:
        doc = build_document([*person("I1"), *person("I2", fams="F1"), *family("F1", husband="I2")])
        assert issues_of(doc, "unconnected_person") == ["@I1@"]


class TestTheSampleTree:
    def test_a_sound_file_reports_nothing(self, sample_tree: GedcomDocument) -> None:
        assert check_plausibility(sample_tree) == []


class TestSourceCoverage:
    def test_counts_sourced_and_unsourced_facts(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 NAME Jan /Odonic/",
                "1 BIRT",
                "2 DATE 1900",
                "2 SOUR @S1@",
                "1 DEAT",
                "2 DATE 1970",
                "0 @S1@ SOUR",
                "1 TITL Parish register",
            ]
        )
        coverage = source_coverage(doc)
        assert (coverage.sourced, coverage.total) == (1, 2)
        assert coverage.ratio == 0.5

    def test_lists_what_is_unsourced(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 BIRT", "2 DATE 1900", "1 DEAT", "2 DATE 1970"]
        )
        coverage = source_coverage(doc)
        assert coverage.unsourced == [("@I1@", "BIRT"), ("@I1@", "DEAT")]

    def test_a_record_level_source_covers_nothing_by_itself(
        self, build_document: BuildDocument
    ) -> None:
        # A SOUR on the person says where the person came from, not which
        # event it supports — the point of the measure is per fact.
        doc = build_document(
            ["0 @I1@ INDI", "1 SOUR @S1@", "1 BIRT", "2 DATE 1900", "0 @S1@ SOUR"]
        )
        assert source_coverage(doc).sourced == 0

    def test_family_events_count_too(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                "0 @F1@ FAM",
                "1 MARR",
                "2 DATE 1925",
                "2 SOUR @S1@",
                "0 @S1@ SOUR",
            ]
        )
        coverage = source_coverage(doc)
        assert (coverage.sourced, coverage.total) == (1, 1)

    def test_an_empty_document_has_no_ratio_to_report(
        self, build_document: BuildDocument
    ) -> None:
        coverage = source_coverage(build_document(["0 HEAD", "0 TRLR"]))
        assert (coverage.sourced, coverage.total, coverage.ratio) == (0, 0, None)
