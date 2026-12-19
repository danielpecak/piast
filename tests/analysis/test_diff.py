"""Tests for piast.analysis.diff: what changed between two GEDCOM files."""

from __future__ import annotations

from piast.analysis.diff import diff_documents
from piast.model.document import GedcomDocument
from tests.conftest import BuildDocument

BASE = [
    "0 HEAD",
    "1 CHAR UTF-8",
    "0 @I1@ INDI",
    "1 NAME Jan /Odonic/",
    "1 SEX M",
    "1 BIRT",
    "2 DATE 1 JAN 1900",
    "2 PLAC Krakow",
    "1 FAMS @F1@",
    "0 @I2@ INDI",
    "1 NAME Anna /Przemyślidka/",
    "1 FAMS @F1@",
    "0 @F1@ FAM",
    "1 HUSB @I1@",
    "1 WIFE @I2@",
    "0 TRLR",
]


def changed_paths(document_diff: object, xref_id: str) -> list[tuple[str, str | None, str | None]]:
    modified = {record.xref_id: record for record in document_diff.modified}  # type: ignore[attr-defined]
    record = modified[xref_id]
    return [(change.path, change.old, change.new) for change in record.changes]


class TestUnchangedFiles:
    def test_a_file_against_itself_reports_nothing(
        self, build_document: BuildDocument
    ) -> None:
        result = diff_documents(build_document(BASE), build_document(BASE))
        assert result.added == []
        assert result.removed == []
        assert result.modified == []
        assert not result.has_changes

    def test_record_order_is_not_a_change(self, build_document: BuildDocument) -> None:
        # Exporters reorder records freely; that is not news.
        reordered = [
            "0 HEAD",
            "1 CHAR UTF-8",
            "0 @F1@ FAM",
            "1 HUSB @I1@",
            "1 WIFE @I2@",
            "0 @I2@ INDI",
            "1 NAME Anna /Przemyślidka/",
            "1 FAMS @F1@",
            "0 @I1@ INDI",
            "1 NAME Jan /Odonic/",
            "1 SEX M",
            "1 BIRT",
            "2 DATE 1 JAN 1900",
            "2 PLAC Krakow",
            "1 FAMS @F1@",
            "0 TRLR",
        ]
        assert not diff_documents(build_document(BASE), build_document(reordered)).has_changes

    def test_the_header_is_ignored(self, build_document: BuildDocument) -> None:
        # HEAD carries the export date and the exporting program, so it
        # differs between any two exports and would drown the signal.
        rewritten = ["0 HEAD", "1 CHAR UTF-8", "1 DATE 2 FEB 2026", "1 SOUR Gramps"] + BASE[2:]
        assert not diff_documents(build_document(BASE), build_document(rewritten)).has_changes


class TestAddedAndRemoved:
    def test_a_new_record_is_added(self, build_document: BuildDocument) -> None:
        newer = BASE[:-1] + ["0 @I3@ INDI", "1 NAME Ewa /Odonic/", "0 TRLR"]
        result = diff_documents(build_document(BASE), build_document(newer))
        assert [record.xref_id for record in result.added] == ["@I3@"]
        assert result.removed == []

    def test_a_deleted_record_is_removed(self, build_document: BuildDocument) -> None:
        older = BASE[:-1] + ["0 @I3@ INDI", "1 NAME Ewa /Odonic/", "0 TRLR"]
        result = diff_documents(build_document(older), build_document(BASE))
        assert [record.xref_id for record in result.removed] == ["@I3@"]
        assert result.added == []

    def test_added_records_carry_their_tag_and_node(
        self, build_document: BuildDocument
    ) -> None:
        newer = BASE[:-1] + ["0 @F2@ FAM", "1 HUSB @I1@", "0 TRLR"]
        (record,) = diff_documents(build_document(BASE), build_document(newer)).added
        assert (record.xref_id, record.tag) == ("@F2@", "FAM")
        assert record.node.child_by_tag("HUSB") is not None

    def test_reusing_an_xref_for_a_different_record_type(
        self, build_document: BuildDocument
    ) -> None:
        # Same xref, different kind of record: that is a removal and an
        # addition, not a modification.
        newer = ["0 HEAD", "1 CHAR UTF-8", "0 @I1@ FAM", "1 HUSB @I2@", "0 TRLR"]
        result = diff_documents(build_document(BASE), build_document(newer))
        assert "@I1@" in [record.xref_id for record in result.removed]
        assert "@I1@" in [record.xref_id for record in result.added]


class TestModifiedRecords:
    def test_a_changed_value_pairs_old_with_new(
        self, build_document: BuildDocument
    ) -> None:
        newer = [line.replace("Jan /Odonic/", "Janek /Odonic/") for line in BASE]
        result = diff_documents(build_document(BASE), build_document(newer))
        assert changed_paths(result, "@I1@") == [("NAME", "Jan /Odonic/", "Janek /Odonic/")]

    def test_a_nested_value_reports_its_full_path(
        self, build_document: BuildDocument
    ) -> None:
        newer = [line.replace("1 JAN 1900", "2 JAN 1900") for line in BASE]
        result = diff_documents(build_document(BASE), build_document(newer))
        assert changed_paths(result, "@I1@") == [("BIRT.DATE", "1 JAN 1900", "2 JAN 1900")]

    def test_an_added_field_has_no_old_value(self, build_document: BuildDocument) -> None:
        newer = BASE[:5] + ["1 DEAT", "2 DATE 1970"] + BASE[5:]
        result = diff_documents(build_document(BASE), build_document(newer))
        assert ("DEAT.DATE", None, "1970") in changed_paths(result, "@I1@")

    def test_a_removed_field_has_no_new_value(self, build_document: BuildDocument) -> None:
        older = BASE[:5] + ["1 DEAT", "2 DATE 1970"] + BASE[5:]
        result = diff_documents(build_document(older), build_document(BASE))
        assert ("DEAT.DATE", "1970", None) in changed_paths(result, "@I1@")

    def test_several_changes_in_one_record(self, build_document: BuildDocument) -> None:
        newer = [line.replace("Krakow", "Warsaw").replace("1 SEX M", "1 SEX F") for line in BASE]
        result = diff_documents(build_document(BASE), build_document(newer))
        assert sorted(changed_paths(result, "@I1@")) == [
            ("BIRT.PLAC", "Krakow", "Warsaw"),
            ("SEX", "M", "F"),
        ]

    def test_only_the_records_that_changed_are_listed(
        self, build_document: BuildDocument
    ) -> None:
        newer = [line.replace("Krakow", "Warsaw") for line in BASE]
        result = diff_documents(build_document(BASE), build_document(newer))
        assert [record.xref_id for record in result.modified] == ["@I1@"]

    def test_repeated_tags_are_compared_as_a_set_not_by_position(
        self, build_document: BuildDocument
    ) -> None:
        # Two NAME lines swapped round are the same two names.
        older = ["0 HEAD", "0 @I1@ INDI", "1 NAME A /X/", "1 NAME B /X/", "0 TRLR"]
        newer = ["0 HEAD", "0 @I1@ INDI", "1 NAME B /X/", "1 NAME A /X/", "0 TRLR"]
        assert not diff_documents(build_document(older), build_document(newer)).has_changes

    def test_one_of_two_repeated_tags_changing(self, build_document: BuildDocument) -> None:
        older = ["0 HEAD", "0 @I1@ INDI", "1 NAME A /X/", "1 NAME B /X/", "0 TRLR"]
        newer = ["0 HEAD", "0 @I1@ INDI", "1 NAME A /X/", "1 NAME C /X/", "0 TRLR"]
        result = diff_documents(build_document(older), build_document(newer))
        assert changed_paths(result, "@I1@") == [("NAME", "B /X/", "C /X/")]

    def test_a_duplicated_value_appearing_twice_is_a_change(
        self, build_document: BuildDocument
    ) -> None:
        # Multiset, not set: the same name recorded twice differs from
        # once, which is how accidental duplication shows up.
        older = ["0 HEAD", "0 @I1@ INDI", "1 NAME A /X/", "0 TRLR"]
        newer = ["0 HEAD", "0 @I1@ INDI", "1 NAME A /X/", "1 NAME A /X/", "0 TRLR"]
        result = diff_documents(build_document(older), build_document(newer))
        assert changed_paths(result, "@I1@") == [("NAME", None, "A /X/")]

    def test_a_duplicate_being_cleaned_up_is_a_change(
        self, build_document: BuildDocument
    ) -> None:
        # The other direction of the same rule: deleting one of two
        # identical lines is an edit, and must not cancel out against the
        # copy that remains.
        older = ["0 HEAD", "0 @I1@ INDI", "1 NAME A /X/", "1 NAME A /X/", "0 TRLR"]
        newer = ["0 HEAD", "0 @I1@ INDI", "1 NAME A /X/", "0 TRLR"]
        result = diff_documents(build_document(older), build_document(newer))
        assert changed_paths(result, "@I1@") == [("NAME", "A /X/", None)]

    def test_a_line_with_no_value_still_registers(
        self, build_document: BuildDocument
    ) -> None:
        older = ["0 HEAD", "0 @I1@ INDI", "0 TRLR"]
        newer = ["0 HEAD", "0 @I1@ INDI", "1 BIRT", "0 TRLR"]
        result = diff_documents(build_document(older), build_document(newer))
        assert changed_paths(result, "@I1@") == [("BIRT", None, "")]


class TestSummary:
    def test_counts_every_kind_of_change(self, build_document: BuildDocument) -> None:
        newer = [line.replace("Krakow", "Warsaw") for line in BASE][:-1] + [
            "0 @I3@ INDI",
            "1 NAME Ewa /Odonic/",
            "0 TRLR",
        ]
        result = diff_documents(build_document(BASE), build_document(newer))
        assert (len(result.added), len(result.removed), len(result.modified)) == (1, 0, 1)
        assert result.has_changes

    def test_real_files_round_trip_to_no_difference(
        self, minimal_gedcom_path: object
    ) -> None:
        from piast.model.document import parse_file

        document = parse_file(minimal_gedcom_path)  # type: ignore[arg-type]
        assert not diff_documents(document, document).has_changes


class TestRecordsWithoutXref:
    def test_they_are_skipped_rather_than_guessed_at(
        self, build_document: BuildDocument
    ) -> None:
        # Nothing identifies such a record across two files, so pairing
        # it up would be invention.
        older: list[str] = ["0 HEAD", "0 INDI", "1 NAME Nameless /One/", "0 TRLR"]
        newer: list[str] = ["0 HEAD", "0 INDI", "1 NAME Other /One/", "0 TRLR"]
        assert not diff_documents(build_document(older), build_document(newer)).has_changes

    def test_they_are_skipped_even_as_the_final_record(
        self, build_document: BuildDocument
    ) -> None:
        # Same claim, without a trailing TRLR to stand in front of the
        # nameless record and absorb the comparison.
        older: list[str] = ["0 HEAD", "0 INDI", "1 NAME Nameless /One/"]
        newer: list[str] = ["0 HEAD", "0 INDI", "1 NAME Other /One/"]
        assert not diff_documents(build_document(older), build_document(newer)).has_changes


def _document(build_document: BuildDocument, lines: list[str]) -> GedcomDocument:
    return build_document(lines)
