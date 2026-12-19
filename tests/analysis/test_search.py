"""Tests for piast.analysis.search: finding people by the names they carry."""

from __future__ import annotations

from piast.analysis.search import find_by_name, searchable_names
from piast.analysis.sets import IndividualSet
from piast.model.document import GedcomDocument
from piast.model.individual import Individual
from tests.conftest import BuildDocument


def person(document: GedcomDocument, xref_id: str) -> Individual:
    resolved = document.get_typed(xref_id, Individual)
    assert resolved is not None, f"fixture has no {xref_id}"
    return resolved


def ids(individuals: IndividualSet) -> list[str]:
    return [member.xref_id for member in individuals]


class TestSearchableNames:
    def test_the_plain_name_line(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NAME Jan /Odonic/"])
        assert searchable_names(person(doc, "@I1@")) == ["Jan /Odonic/"]

    def test_every_name_record(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 NAME Jan /Odonic/", "1 NAME Janek /Odonnic/"]
        )
        assert searchable_names(person(doc, "@I1@")) == ["Jan /Odonic/", "Janek /Odonnic/"]

    def test_married_surname_becomes_its_own_searchable_name(
        self, build_document: BuildDocument
    ) -> None:
        # A woman recorded under her maiden name is unfindable by the
        # name everyone actually knew her by without this.
        doc = build_document(
            ["0 @I1@ INDI", "1 NAME Jadwiga /Bolesławówna/", "2 _MARNM Łokietkowa"]
        )
        assert searchable_names(person(doc, "@I1@")) == [
            "Jadwiga /Bolesławówna/",
            "Jadwiga /Łokietkowa/",
        ]

    def test_several_married_surnames(self, build_document: BuildDocument) -> None:
        # Two marriages, two married names — both are hers.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 NAME Ryksa /Przemysłówna/",
                "2 _MARNM Wacławowa",
                "2 _MARNM Rudolfowa",
            ]
        )
        assert searchable_names(person(doc, "@I1@")) == [
            "Ryksa /Przemysłówna/",
            "Ryksa /Wacławowa/",
            "Ryksa /Rudolfowa/",
        ]

    def test_married_surname_without_a_given_name(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NAME /Bolesławówna/", "2 _MARNM Łokietkowa"])
        assert "/Łokietkowa/" in searchable_names(person(doc, "@I1@"))

    def test_a_name_line_with_no_value_is_skipped(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NAME", "1 NAME Jan /Odonic/"])
        assert searchable_names(person(doc, "@I1@")) == ["Jan /Odonic/"]

    def test_person_without_a_name(self, build_document: BuildDocument) -> None:
        assert searchable_names(person(build_document(["0 @I1@ INDI"]), "@I1@")) == []


class TestFindByName:
    def test_finds_by_given_and_surname(self, sample_tree: GedcomDocument) -> None:
        assert ids(find_by_name(sample_tree, "Jan Odonic")) == ["@I1@"]

    def test_middle_names_may_be_left_out(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NAME Jan Maria /Odonic/"])
        assert ids(find_by_name(doc, "Jan Odonic")) == ["@I1@"]

    def test_diacritics_are_folded(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NAME Władysław /Łokietek/"])
        assert ids(find_by_name(doc, "Wladyslaw Lokietek")) == ["@I1@"]

    def test_finds_by_married_name(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 NAME Jadwiga /Bolesławówna/", "2 _MARNM Łokietkowa"]
        )
        assert ids(find_by_name(doc, "Jadwiga Łokietkowa")) == ["@I1@"]

    def test_a_common_name_matches_everyone_who_has_it(
        self, build_document: BuildDocument
    ) -> None:
        # The reason this returns a set rather than one person: names do
        # not identify anybody.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 NAME Bolesław /Mieszkowic/",
                "0 @I2@ INDI",
                "1 NAME Bolesław /Mieszkowic/",
                "0 @I3@ INDI",
                "1 NAME Odon /Mieszkowic/",
            ]
        )
        assert ids(find_by_name(doc, "Bolesław Mieszkowic")) == ["@I1@", "@I2@"]

    def test_results_are_in_document_order(self, sample_tree: GedcomDocument) -> None:
        assert ids(find_by_name(sample_tree, "Odonic")) == [
            "@I1@",
            "@I2@",
            "@I3@",
            "@I4@",
            "@I5@",
            "@I6@",
            "@I8@",
            "@I10@",
        ]

    def test_no_match(self, sample_tree: GedcomDocument) -> None:
        assert len(find_by_name(sample_tree, "Nobody Here")) == 0

    def test_wrong_token_order_does_not_match(self, sample_tree: GedcomDocument) -> None:
        # is_name_subset keeps order; "Odonic Jan" is not "Jan Odonic".
        assert len(find_by_name(sample_tree, "Odonic Jan")) == 0

    def test_result_supports_set_algebra(self, sample_tree: GedcomDocument) -> None:
        odonics = find_by_name(sample_tree, "Odonic")
        assert isinstance(odonics, IndividualSet)
        assert ids(odonics & find_by_name(sample_tree, "Jan")) == ["@I1@"]

    def test_diacritic_folding_can_be_turned_off(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NAME Władysław /Łokietek/"])
        assert len(find_by_name(doc, "Wladyslaw Lokietek", fold_diacritics=False)) == 0
        assert len(find_by_name(doc, "Władysław Łokietek", fold_diacritics=False)) == 1
