"""Tests for piast.model.family.Family."""

from __future__ import annotations

from collections.abc import Callable

from piast.model.document import GedcomDocument
from piast.model.individual import Individual

BuildDocument = Callable[[list[str]], GedcomDocument]


class TestXrefId:
    def test_returns_the_records_xref(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM"])
        assert doc.families[0].xref_id == "@F1@"


class TestRepr:
    def test_identifies_the_record(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM", "1 HUSB @I1@"])
        assert repr(doc.families[0]) == "Family('@F1@')"


class TestHusband:
    def test_resolves_husb_pointer(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 NAME John /Doe/", "0 @F1@ FAM", "1 HUSB @I1@"]
        )
        husband = doc.families[0].husband
        assert isinstance(husband, Individual)
        assert husband.xref_id == "@I1@"

    def test_none_when_husb_absent(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM"])
        assert doc.families[0].husband is None

    def test_none_when_husb_is_dangling_pointer(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM", "1 HUSB @I99@"])
        assert doc.families[0].husband is None

    def test_none_when_husb_points_at_wrong_record_type(
        self, build_document: BuildDocument
    ) -> None:
        # Corrupted data: HUSB accidentally points at a FAM xref instead of
        # an INDI xref. Treated the same as a dangling pointer.
        doc = build_document(["0 @F1@ FAM", "1 HUSB @F1@"])
        assert doc.families[0].husband is None

    def test_none_when_husb_line_has_no_value(self, build_document: BuildDocument) -> None:
        # Malformed: a bare "1 HUSB" pointer line with no xref value. Must
        # not resolve to an arbitrary record (or crash) — the empty pointer
        # is treated as absent.
        doc = build_document(["0 @F1@ FAM", "1 HUSB"])
        assert doc.families[0].husband is None


class TestWife:
    def test_resolves_wife_pointer(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I2@ INDI", "1 NAME Jane /Doe/", "0 @F1@ FAM", "1 WIFE @I2@"]
        )
        wife = doc.families[0].wife
        assert wife is not None
        assert wife.xref_id == "@I2@"

    def test_none_when_wife_absent(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM"])
        assert doc.families[0].wife is None

    def test_none_when_wife_is_dangling_pointer(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM", "1 WIFE @I99@"])
        assert doc.families[0].wife is None

    def test_none_when_wife_points_at_wrong_record_type(
        self, build_document: BuildDocument
    ) -> None:
        # Corrupted data: WIFE points at a FAM xref instead of an INDI xref.
        doc = build_document(["0 @F1@ FAM", "1 WIFE @F1@"])
        assert doc.families[0].wife is None


class TestChildren:
    def test_resolves_multiple_chil_in_order(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "0 @I2@ INDI", "0 @F1@ FAM", "1 CHIL @I1@", "1 CHIL @I2@"]
        )
        children = doc.families[0].children
        assert [c.xref_id for c in children] == ["@I1@", "@I2@"]

    def test_empty_list_when_no_children(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM"])
        assert doc.families[0].children == []

    def test_dangling_chil_pointer_is_excluded(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM", "1 CHIL @I99@"])
        assert doc.families[0].children == []

    def test_mix_of_valid_and_dangling_chil_keeps_valid_ones(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "0 @F1@ FAM", "1 CHIL @I1@", "1 CHIL @I99@"])
        children = doc.families[0].children
        assert [c.xref_id for c in children] == ["@I1@"]

    def test_chil_pointing_at_wrong_record_type_is_excluded(
        self, build_document: BuildDocument
    ) -> None:
        # Corrupted data: CHIL points at a FAM xref instead of an INDI xref.
        doc = build_document(["0 @F1@ FAM", "1 CHIL @F1@"])
        assert doc.families[0].children == []

    def test_chil_line_with_no_value_is_excluded(self, build_document: BuildDocument) -> None:
        # Malformed: a bare "1 CHIL" with no xref value must be skipped, not
        # resolved to an arbitrary record.
        doc = build_document(["0 @I1@ INDI", "0 @F1@ FAM", "1 CHIL", "1 CHIL @I1@"])
        assert [c.xref_id for c in doc.families[0].children] == ["@I1@"]


class TestMarriage:
    def test_resolves_the_marr_event(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @F1@ FAM", "1 MARR", "2 DATE 12 MAY 1948", "2 PLAC Kraków, Polska"]
        )
        marriage = doc.families[0].marriage
        assert marriage is not None
        assert (marriage.tag, marriage.date, marriage.place) == (
            "MARR",
            "12 MAY 1948",
            "Kraków, Polska",
        )

    def test_none_when_marr_absent(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM", "1 HUSB @I1@"])
        assert doc.families[0].marriage is None

    def test_an_empty_marr_line_is_still_an_event(self, build_document: BuildDocument) -> None:
        # "They married, date and place unknown" is a real assertion and a
        # different one from silence -- the spec allows a bare MARR line.
        doc = build_document(["0 @F1@ FAM", "1 MARR"])
        marriage = doc.families[0].marriage
        assert marriage is not None
        assert marriage.date is None
        assert marriage.place is None

    def test_returns_the_first_of_several_marr_records(
        self, build_document: BuildDocument
    ) -> None:
        # The spec permits several (conflicting sources, or a civil and a
        # church ceremony); first wins, as with Individual.birth/.death.
        doc = build_document(
            ["0 @F1@ FAM", "1 MARR", "2 DATE 1948", "1 MARR", "2 DATE 1949"]
        )
        marriage = doc.families[0].marriage
        assert marriage is not None
        assert marriage.date == "1948"

    def test_a_divorce_is_not_a_marriage(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM", "1 DIV", "2 DATE 1960"])
        assert doc.families[0].marriage is None

    def test_the_event_can_reach_the_document(self, build_document: BuildDocument) -> None:
        # Event resolves NOTE/SOUR/OBJE pointers through the document, so
        # handing it the wrong one would silently lose every citation.
        doc = build_document(
            [
                "0 @S1@ SOUR",
                "1 TITL Parish register",
                "0 @F1@ FAM",
                "1 MARR",
                "2 SOUR @S1@",
            ]
        )
        marriage = doc.families[0].marriage
        assert marriage is not None
        assert [source.xref_id for source in marriage.sources] == ["@S1@"]


class TestNotes:
    def test_resolves_pointer_to_top_level_note(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM", "1 NOTE @N1@", "0 @N1@ NOTE Some remark"])
        notes = doc.families[0].notes
        assert len(notes) == 1
        assert notes[0].xref_id == "@N1@"
        assert notes[0].text == "Some remark"

    def test_resolves_inline_note(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM", "1 NOTE An inline remark"])
        notes = doc.families[0].notes
        assert len(notes) == 1
        assert notes[0].xref_id is None
        assert notes[0].text == "An inline remark"

    def test_empty_list_when_no_notes(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM"])
        assert doc.families[0].notes == []

    def test_dangling_note_pointer_is_excluded(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM", "1 NOTE @N99@"])
        assert doc.families[0].notes == []

    def test_at_wrapped_text_is_kept_as_inline_note_not_lost(
        self, build_document: BuildDocument
    ) -> None:
        # Regression, same as Individual.notes: "@"-wrapped text that
        # isn't a valid xref must stay an inline note, not be dropped.
        doc = build_document(["0 @F1@ FAM", "1 NOTE @married abroad@"])
        assert [n.text for n in doc.families[0].notes] == ["@married abroad@"]


class TestSources:
    def test_resolves_sour_pointer(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM", "1 SOUR @S1@", "0 @S1@ SOUR", "1 TITL Register"])
        sources = doc.families[0].sources
        assert len(sources) == 1
        assert sources[0].xref_id == "@S1@"
        assert sources[0].title == "Register"

    def test_empty_list_when_no_sour(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM"])
        assert doc.families[0].sources == []

    def test_dangling_sour_pointer_is_excluded(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM", "1 SOUR @S99@"])
        assert doc.families[0].sources == []


class TestMedia:
    def test_resolves_obje_pointer(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM", "1 OBJE @O1@", "0 @O1@ OBJE", "1 FILE photo.jpg"])
        media = doc.families[0].media
        assert len(media) == 1
        assert media[0].xref_id == "@O1@"
        assert media[0].file == "photo.jpg"

    def test_empty_list_when_no_obje(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM"])
        assert doc.families[0].media == []

    def test_dangling_obje_pointer_is_excluded(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM", "1 OBJE @O99@"])
        assert doc.families[0].media == []
