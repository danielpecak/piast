"""Tests for piast.analysis.privacy: who counts as living, and hiding them."""

from __future__ import annotations

import pytest

from piast.analysis.privacy import anonymize_living, is_living, living_individuals
from piast.analysis.sets import IndividualSet
from piast.model.document import GedcomDocument
from piast.model.individual import Individual
from piast.writer.serializer import serialize
from tests.conftest import BuildDocument


def person(document: GedcomDocument, xref_id: str) -> Individual:
    resolved = document.get_typed(xref_id, Individual)
    assert resolved is not None, f"fixture has no {xref_id}"
    return resolved


def ids(individuals: IndividualSet) -> list[str]:
    return sorted(member.xref_id for member in individuals)


def one_person(build_document: BuildDocument, *lines: str) -> Individual:
    doc = build_document(["0 @I1@ INDI", *lines])
    return person(doc, "@I1@")


class TestIsLiving:
    def test_recorded_death_settles_it(self, build_document: BuildDocument) -> None:
        subject = one_person(build_document, "1 BIRT", "2 DATE 1990", "1 DEAT", "2 DATE 2020")
        assert is_living(subject, born_after=1930) is False

    def test_death_without_a_date_still_settles_it(
        self, build_document: BuildDocument
    ) -> None:
        # The tag alone is the statement; requiring a date would resurrect
        # everyone whose death year is unknown.
        subject = one_person(build_document, "1 BIRT", "2 DATE 1990", "1 DEAT")
        assert is_living(subject, born_after=1930) is False

    def test_born_after_the_cutoff_and_no_death(
        self, build_document: BuildDocument
    ) -> None:
        subject = one_person(build_document, "1 BIRT", "2 DATE 1 JAN 1950")
        assert is_living(subject, born_after=1930) is True

    def test_born_before_the_cutoff_and_no_death(
        self, build_document: BuildDocument
    ) -> None:
        subject = one_person(build_document, "1 BIRT", "2 DATE 1850")
        assert is_living(subject, born_after=1930) is False

    def test_cutoff_year_itself_is_not_after_the_cutoff(
        self, build_document: BuildDocument
    ) -> None:
        subject = one_person(build_document, "1 BIRT", "2 DATE 1930")
        assert is_living(subject, born_after=1930) is False

    @pytest.mark.parametrize(
        "birth",
        [
            "BET 1900 AND 1960",
            "FROM 1900 TO 1960",
            "BET 1960 AND 1900",  # reversed, so either may be the wrong one
            "BEF 1960",
            "TO 1960",
            "1930/31",
            "BET 1900 AND 1930/31",
        ],
    )
    def test_the_latest_possible_year_decides(
        self, build_document: BuildDocument, birth: str
    ) -> None:
        # Hiding somebody dead costs a name; showing somebody alive cannot
        # be taken back.
        subject = one_person(build_document, "1 BIRT", f"2 DATE {birth}")
        assert is_living(subject, born_after=1930) is True

    @pytest.mark.parametrize(
        "birth",
        ["BET 1900 AND 1930", "FROM 1900 TO 1930", "BEF 1930", "TO 1930", "INT 1930 (about 1940)"],
    )
    def test_a_latest_year_up_to_the_cutoff_is_not_living(
        self, build_document: BuildDocument, birth: str
    ) -> None:
        subject = one_person(build_document, "1 BIRT", f"2 DATE {birth}")
        assert is_living(subject, born_after=1930) is False

    @pytest.mark.parametrize("word", ["ABT", "CAL", "EST"])
    def test_about_may_be_ten_years_later(self, build_document: BuildDocument, word: str) -> None:
        def living(birth: str) -> bool:
            subject = one_person(build_document, "1 BIRT", f"2 DATE {birth}")
            return is_living(subject, born_after=1930)

        assert living(f"{word} 1921") is True
        assert living(f"{word} 1920") is False

    def test_falls_back_to_the_second_date_when_the_first_is_missing(
        self, build_document: BuildDocument
    ) -> None:
        # Truncated range: "BET AND 1955" parses with date=None and
        # date2=1955, and 1955 is the only evidence there is.
        subject = one_person(build_document, "1 BIRT", "2 DATE BET AND 1955")
        assert is_living(subject, born_after=1930) is True


class TestIsLivingWhenBirthIsUnknown:
    @pytest.mark.parametrize(
        "lines",
        [
            (),
            ("1 BIRT",),
            ("1 BIRT", "2 DATE"),
            ("1 BIRT", "2 DATE sometime in the fifties"),
            ("1 BIRT", "2 PLAC Krakow, Poland"),
        ],
        ids=["no birth", "bare birt", "empty date", "unparsable date", "place only"],
    )
    def test_unknown_birth_counts_as_living_by_default(
        self, build_document: BuildDocument, lines: tuple[str, ...]
    ) -> None:
        # The privacy-safe direction: without evidence, assume the person
        # may still be alive.
        assert is_living(one_person(build_document, *lines), born_after=1930) is True

    def test_unknown_birth_can_be_treated_as_not_living(
        self, build_document: BuildDocument
    ) -> None:
        subject = one_person(build_document)
        assert is_living(subject, born_after=1930, unknown_birth_is_living=False) is False

    def test_the_setting_does_not_touch_people_with_a_known_birth(
        self, build_document: BuildDocument
    ) -> None:
        subject = one_person(build_document, "1 BIRT", "2 DATE 1950")
        assert is_living(subject, born_after=1930, unknown_birth_is_living=False) is True


class TestIsLivingWhenBirthHasNoLatestYear:
    """"AFT 1900" says when it was not, so it is as open as no date at all."""

    @pytest.mark.parametrize(
        "birth", ["AFT 1900", "FROM 1900", "BET 1900 AND", "BET 1900 AND unknown"]
    )
    def test_the_setting_for_unknown_births_decides(
        self, build_document: BuildDocument, birth: str
    ) -> None:
        subject = one_person(build_document, "1 BIRT", f"2 DATE {birth}")
        assert is_living(subject, born_after=1930) is True
        assert is_living(subject, born_after=1930, unknown_birth_is_living=False) is False

    @pytest.mark.parametrize("birth", ["AFT 1950", "FROM 1950", "BET 1950 AND"])
    def test_a_start_past_the_cutoff_needs_no_setting(
        self, build_document: BuildDocument, birth: str
    ) -> None:
        subject = one_person(build_document, "1 BIRT", f"2 DATE {birth}")
        assert is_living(subject, born_after=1930, unknown_birth_is_living=False) is True

    def test_a_recorded_death_still_settles_it(self, build_document: BuildDocument) -> None:
        subject = one_person(build_document, "1 BIRT", "2 DATE AFT 1950", "1 DEAT")
        assert is_living(subject, born_after=1930) is False


class TestLivingIndividuals:
    def test_finds_everyone_without_a_death_born_after_the_cutoff(
        self, sample_tree: GedcomDocument
    ) -> None:
        found = living_individuals(sample_tree, born_after=1930)
        assert ids(found) == [
            "@I10@",
            "@I11@",
            "@I1@",
            "@I6@",
            "@I7@",
            "@I8@",
            "@I9@",
        ]

    def test_respects_the_unknown_birth_setting(self, sample_tree: GedcomDocument) -> None:
        # @I11@ is the one with neither a birth nor a death date.
        found = living_individuals(
            sample_tree, born_after=1930, unknown_birth_is_living=False
        )
        assert "@I11@" not in found

    def test_returns_a_set_that_supports_algebra(
        self, sample_tree: GedcomDocument
    ) -> None:
        living = living_individuals(sample_tree, born_after=1930)
        everyone = IndividualSet(sample_tree.individuals)
        assert ids(everyone - living) == [
            "@I12@",
            "@I13@",
            "@I2@",
            "@I3@",
            "@I4@",
            "@I5@",
        ]

    def test_a_later_cutoff_finds_fewer_people(self, sample_tree: GedcomDocument) -> None:
        assert ids(living_individuals(sample_tree, born_after=1990)) == [
            "@I10@",
            "@I11@",
        ]


class TestAnonymizeLiving:
    def test_reports_who_was_anonymized(self, sample_tree: GedcomDocument) -> None:
        touched = anonymize_living(sample_tree, born_after=1930)
        assert ids(touched) == ids(living_individuals(sample_tree, born_after=1930))

    def test_living_people_lose_their_names_and_dates(
        self, sample_tree: GedcomDocument
    ) -> None:
        anonymize_living(sample_tree, born_after=1930)
        jan = person(sample_tree, "@I1@")
        assert jan.name is not None and jan.name.value == "Living"
        assert jan.birth is None
        assert jan.notes == []

    def test_someone_possibly_born_late_is_hidden_too(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 NAME Jan /Odonic/", "1 BIRT", "2 DATE BET 1900 AND 1960"]
        )
        assert ids(anonymize_living(doc, born_after=1930)) == ["@I1@"]
        assert "Odonic" not in serialize(doc.root)

    def test_the_dead_are_left_alone(self, sample_tree: GedcomDocument) -> None:
        anonymize_living(sample_tree, born_after=1930)
        piotr = person(sample_tree, "@I2@")
        assert piotr.name is not None and piotr.name.value == "Piotr /Odonic/"
        assert piotr.death is not None and piotr.death.date == "1990"

    def test_the_tree_still_walks(self, sample_tree: GedcomDocument) -> None:
        # Anonymizing is not deleting: relationships must survive intact.
        before = [p.xref_id for p in person(sample_tree, "@I1@").ancestors()]
        anonymize_living(sample_tree, born_after=1930)
        assert [p.xref_id for p in person(sample_tree, "@I1@").ancestors()] == before

    def test_custom_placeholder(self, sample_tree: GedcomDocument) -> None:
        anonymize_living(sample_tree, born_after=1930, placeholder="Zyjacy")
        name = person(sample_tree, "@I1@").name
        assert name is not None and name.value == "Zyjacy"

    def test_respects_the_unknown_birth_setting(self, sample_tree: GedcomDocument) -> None:
        anonymize_living(sample_tree, born_after=1930, unknown_birth_is_living=False)
        stefan = person(sample_tree, "@I11@")
        assert stefan.name is not None and stefan.name.value == "Stefan /Adamczyk/"

    def test_family_records_are_deliberately_untouched(
        self, sample_tree: GedcomDocument
    ) -> None:
        # A documented limitation, pinned here so it cannot change by
        # accident: the marriage date of two living spouses is still
        # their personal data, but scrubbing FAM records is a separate
        # decision.
        anonymize_living(sample_tree, born_after=1930)
        marriage = sample_tree.root.children
        family_node = next(node for node in marriage if node.xref_id == "@F1@")
        marr = family_node.child_by_tag("MARR")
        assert marr is not None
        date = marr.child_by_tag("DATE")
        assert date is not None and date.value == "1948"

    def test_nothing_to_do_leaves_the_document_alone(
        self, sample_tree: GedcomDocument
    ) -> None:
        # A cutoff nobody can be born after, and no benefit of the doubt
        # for the one person whose birth year is missing.
        touched = anonymize_living(
            sample_tree, born_after=2100, unknown_birth_is_living=False
        )
        assert len(touched) == 0
        jan = person(sample_tree, "@I1@")
        assert jan.name is not None and jan.name.value == "Jan /Odonic/"
