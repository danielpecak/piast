"""Tests for piast.model.document.GedcomDocument and parse_file."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from piast.model.document import GedcomDocument, parse_file
from piast.model.family import Family
from piast.model.individual import Individual
from piast.model.media import Media
from piast.model.note import Note
from piast.model.source import Repository, Source
from piast.writer.serializer import serialize

BuildDocument = Callable[[list[str]], GedcomDocument]


class TestIndividuals:
    def test_returns_all_individuals_in_file_order(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "0 @I2@ INDI", "0 @I3@ INDI"])
        assert [i.xref_id for i in doc.individuals] == ["@I1@", "@I2@", "@I3@"]

    def test_empty_list_when_no_individuals(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 HEAD", "0 TRLR"])
        assert doc.individuals == []

    def test_ignores_non_indi_top_level_records(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 HEAD", "0 @I1@ INDI", "0 @F1@ FAM", "0 TRLR"])
        assert len(doc.individuals) == 1


class TestFamilies:
    def test_returns_all_families_in_file_order(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM", "0 @F2@ FAM"])
        assert [f.xref_id for f in doc.families] == ["@F1@", "@F2@"]

    def test_empty_list_when_no_families(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 HEAD"])
        assert doc.families == []


class TestNotes:
    def test_returns_all_top_level_notes_in_file_order(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @N1@ NOTE First", "0 @N2@ NOTE Second"])
        assert [n.xref_id for n in doc.notes] == ["@N1@", "@N2@"]

    def test_empty_list_when_no_notes(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 HEAD"])
        assert doc.notes == []

    def test_inline_notes_are_not_top_level_records(self, build_document: BuildDocument) -> None:
        # An inline "1 NOTE ..." under an INDI is not itself a top-level
        # record and must not appear in doc.notes.
        doc = build_document(["0 @I1@ INDI", "1 NOTE inline remark"])
        assert doc.notes == []


class TestSources:
    def test_returns_all_sources_in_file_order(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @S1@ SOUR", "0 @S2@ SOUR"])
        assert [s.xref_id for s in doc.sources] == ["@S1@", "@S2@"]

    def test_empty_list_when_no_sources(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 HEAD"])
        assert doc.sources == []


class TestRepositories:
    def test_returns_all_repositories_in_file_order(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @R1@ REPO", "0 @R2@ REPO"])
        assert [r.xref_id for r in doc.repositories] == ["@R1@", "@R2@"]

    def test_empty_list_when_no_repositories(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 HEAD"])
        assert doc.repositories == []


class TestMedia:
    def test_returns_all_media_in_file_order(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @O1@ OBJE", "0 @O2@ OBJE"])
        assert [m.xref_id for m in doc.media] == ["@O1@", "@O2@"]

    def test_empty_list_when_no_media(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 HEAD"])
        assert doc.media == []


class TestGet:
    def test_resolves_individual_by_xref(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI"])
        result = doc.get("@I1@")
        assert isinstance(result, Individual)
        assert result is doc.individuals[0]

    def test_resolves_family_by_xref(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @F1@ FAM"])
        result = doc.get("@F1@")
        assert isinstance(result, Family)
        assert result is doc.families[0]

    def test_returns_none_for_unknown_xref(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI"])
        assert doc.get("@I99@") is None

    def test_returns_none_for_xref_of_untyped_record(self, build_document: BuildDocument) -> None:
        # SUBM has an xref but no typed wrapper — get() only resolves the
        # record types this library models, so it must not raise or
        # return something odd for a record type it doesn't index.
        doc = build_document(["0 @U1@ SUBM"])
        assert doc.get("@U1@") is None

    def test_resolves_note_by_xref(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @N1@ NOTE text"])
        result = doc.get("@N1@")
        assert isinstance(result, Note)
        assert result is doc.notes[0]

    def test_resolves_source_by_xref(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @S1@ SOUR"])
        result = doc.get("@S1@")
        assert isinstance(result, Source)
        assert result is doc.sources[0]

    def test_resolves_repository_by_xref(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @R1@ REPO"])
        result = doc.get("@R1@")
        assert isinstance(result, Repository)
        assert result is doc.repositories[0]

    def test_resolves_media_by_xref(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @O1@ OBJE"])
        result = doc.get("@O1@")
        assert isinstance(result, Media)
        assert result is doc.media[0]

    def test_last_record_wins_when_xref_id_is_reused(self, build_document: BuildDocument) -> None:
        # A reused xref across two records is data corruption, tolerated
        # rather than rejected: both records still surface in .individuals,
        # and get() resolves to the last one seen, matching plain
        # dict-assignment semantics.
        doc = build_document(
            ["0 @I1@ INDI", "1 NAME First /Doe/", "0 @I1@ INDI", "1 NAME Second /Doe/"]
        )
        assert len(doc.individuals) == 2
        resolved = doc.get("@I1@")
        assert isinstance(resolved, Individual)
        assert resolved.name.value == "Second /Doe/"


class TestMalformedRecordsWithoutXref:
    def test_indi_without_xref_is_skipped_entirely(self, build_document: BuildDocument) -> None:
        # Spec-noncompliant: a top-level INDI without an xref can never be
        # the target of FAMS/FAMC/HUSB/WIFE/CHIL, so it is dropped rather
        # than kept unreferenceable — construction must not crash on it.
        doc = build_document(["0 INDI", "1 NAME Ghost /Doe/"])
        assert doc.individuals == []


class TestParseFile:
    def test_parses_minimal_fixture_end_to_end(self, minimal_gedcom_path: Path) -> None:
        doc = parse_file(minimal_gedcom_path)
        assert len(doc.individuals) == 3
        assert len(doc.families) == 1

    def test_accepts_str_path_as_well_as_path_object(self, minimal_gedcom_path: Path) -> None:
        doc = parse_file(str(minimal_gedcom_path))
        assert len(doc.individuals) == 3

    def test_missing_file_raises_file_not_found_error(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            parse_file(tmp_path / "does_not_exist.ged")

    def test_resolved_relations_work_after_full_parse(self, minimal_gedcom_path: Path) -> None:
        doc = parse_file(minimal_gedcom_path)
        john = doc.get("@I1@")
        assert john is not None
        assert isinstance(john, Individual)
        assert john.name.value == "John /Doe/"
        wife = john.families_as_spouse[0].wife
        assert wife is not None
        assert wife.name.value == "Jane /Doe/"

    def test_utf8_bom_is_decoded_correctly(self, tmp_path: Path) -> None:
        content = "0 HEAD\n1 CHAR UTF-8\n0 @I1@ INDI\n1 NAME Zoe /Boe/\n0 TRLR\n"
        path = tmp_path / "utf8_bom.ged"
        path.write_bytes(b"\xef\xbb\xbf" + content.encode("utf-8"))
        doc = parse_file(path)
        assert doc.individuals[0].name.value == "Zoe /Boe/"

    def test_utf16_with_bom_is_decoded_correctly(self, tmp_path: Path) -> None:
        content = "0 HEAD\n1 CHAR UTF-16\n0 @I1@ INDI\n1 NAME Zoe /Boe/\n0 TRLR\n"
        path = tmp_path / "utf16.ged"
        path.write_bytes(content.encode("utf-16"))  # writes a BOM
        doc = parse_file(path)
        assert doc.individuals[0].name.value == "Zoe /Boe/"

    def test_utf16_big_endian_bom_is_decoded_correctly(self, tmp_path: Path) -> None:
        # ``.encode("utf-16")`` emits little-endian on every platform pytest
        # runs on, so the big-endian branch of the BOM detection is only
        # exercised by building the BE BOM + payload explicitly.
        content = "0 HEAD\n1 CHAR UTF-16\n0 @I1@ INDI\n1 NAME Bee /Boe/\n0 TRLR\n"
        path = tmp_path / "utf16_be.ged"
        path.write_bytes(b"\xfe\xff" + content.encode("utf-16-be"))
        doc = parse_file(path)
        assert doc.individuals[0].name.value == "Bee /Boe/"

    def test_char_declares_utf8_but_file_has_utf16_bom_raises(self, tmp_path: Path) -> None:
        content = "0 HEAD\n1 CHAR UTF-8\n0 TRLR\n"
        path = tmp_path / "mismatch.ged"
        path.write_bytes(content.encode("utf-16"))
        with pytest.raises(ValueError):
            parse_file(path)

    def test_char_declares_utf16_but_file_has_no_bom_raises(self, tmp_path: Path) -> None:
        content = "0 HEAD\n1 CHAR UTF-16\n0 TRLR\n"
        path = tmp_path / "mismatch2.ged"
        path.write_bytes(content.encode("utf-8"))
        with pytest.raises(ValueError):
            parse_file(path)

    def test_missing_char_does_not_crash_uses_detected_encoding(self, tmp_path: Path) -> None:
        content = "0 HEAD\n0 @I1@ INDI\n1 NAME No /Char/\n0 TRLR\n"
        path = tmp_path / "no_char.ged"
        path.write_bytes(content.encode("utf-8"))
        doc = parse_file(path)
        assert doc.individuals[0].name.value == "No /Char/"

    def test_unrecognized_char_value_does_not_trigger_encoding_mismatch(
        self, tmp_path: Path
    ) -> None:
        # A CHAR value outside {UTF-8, UTF-16} (e.g. the 5.5-era ANSEL) is a
        # schema concern for the validator, not parse_file's — the BOM
        # cross-check must skip it rather than raise on the non-match.
        content = "0 HEAD\n1 CHAR ANSEL\n0 @I1@ INDI\n1 NAME An /Sel/\n0 TRLR\n"
        path = tmp_path / "ansel.ged"
        path.write_bytes(content.encode("utf-8"))
        doc = parse_file(path)
        assert doc.individuals[0].name.value == "An /Sel/"

    def test_crlf_line_endings_are_parsed(self, tmp_path: Path) -> None:
        content = "0 HEAD\r\n0 @I1@ INDI\r\n1 NAME Win /Doe/\r\n0 TRLR\r\n"
        path = tmp_path / "crlf.ged"
        path.write_bytes(content.encode("utf-8"))
        doc = parse_file(path)
        assert doc.individuals[0].name.value == "Win /Doe/"

    def test_lone_cr_line_endings_are_parsed(self, tmp_path: Path) -> None:
        # GEDCOM 5.5.5 permits CR, LF, or CR-LF as the line terminator.
        content = "0 HEAD\r0 @I1@ INDI\r1 NAME Mac /Doe/\r0 TRLR\r"
        path = tmp_path / "cr.ged"
        path.write_bytes(content.encode("utf-8"))
        doc = parse_file(path)
        assert doc.individuals[0].name.value == "Mac /Doe/"

    def test_value_containing_unicode_line_separator_is_not_split(
        self, tmp_path: Path
    ) -> None:
        # A NAME value may legitimately contain characters that ``str.
        # splitlines`` would treat as line boundaries (here U+2028 LINE
        # SEPARATOR). Only CR/LF are GEDCOM terminators, so the value must
        # survive as a single logical line rather than being torn in two.
        content = "0 HEAD\n0 @I1@ INDI\n1 NAME A\u2028B /Doe/\n0 TRLR\n"
        path = tmp_path / "linesep.ged"
        path.write_bytes(content.encode("utf-8"))
        doc = parse_file(path)
        assert doc.individuals[0].name.value == "A\u2028B /Doe/"


class TestLenientParsing:
    """``lenient=True`` for exports no strict reader will touch.

    Both defects below are taken from a real MyHeritage export: it splits
    long values at a byte count (cutting multi-byte characters in half)
    and writes newlines inside a value literally instead of as ``CONT``.
    """

    @staticmethod
    def _write(path: Path, *chunks: bytes) -> Path:
        path.write_bytes(b"".join(chunks))
        return path

    def _split_character_file(self, tmp_path: Path) -> Path:
        return self._write(
            tmp_path / "split.ged",
            b"0 HEAD\n1 CHAR UTF-8\n0 @I1@ INDI\n1 NAME Mieszko /Pl\xc4\n",
            b"2 CONC \x85tonogi/\n0 TRLR\n",
        )

    def _literal_newline_file(self, tmp_path: Path) -> Path:
        return self._write(
            tmp_path / "newline.ged",
            b"0 HEAD\n1 CHAR UTF-8\n0 @N1@ NOTE Kazimierz III Wielki\n",
            b"Data urodzenia: 30 kwi 1310\nSmierc: 5 lis 1370\n0 TRLR\n",
        )

    def test_strict_parse_still_rejects_a_split_character(self, tmp_path: Path) -> None:
        # The default must not change: a caller who says nothing gets the
        # loud failure, not a silently patched-up document.
        with pytest.raises(UnicodeDecodeError):
            parse_file(self._split_character_file(tmp_path))

    def test_strict_parse_still_rejects_a_literal_newline(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError):
            parse_file(self._literal_newline_file(tmp_path))

    def test_lenient_parse_recovers_the_split_character(self, tmp_path: Path) -> None:
        doc = parse_file(self._split_character_file(tmp_path), lenient=True)
        assert doc.individuals[0].name.value == "Mieszko /Plątonogi/"

    def test_lenient_parse_recovers_the_literal_newline(self, tmp_path: Path) -> None:
        doc = parse_file(self._literal_newline_file(tmp_path), lenient=True)
        assert doc.notes[0].text == (
            "Kazimierz III Wielki\nData urodzenia: 30 kwi 1310\nSmierc: 5 lis 1370"
        )

    def test_repairs_are_reported_on_the_document(self, tmp_path: Path) -> None:
        doc = parse_file(self._split_character_file(tmp_path), lenient=True)
        assert [(r.kind, r.line_number) for r in doc.repairs] == [("split_character", 4)]
        assert doc.repairs[0].detail == "ą"

    def test_every_repair_is_reported_not_just_the_first(self, tmp_path: Path) -> None:
        doc = parse_file(self._literal_newline_file(tmp_path), lenient=True)
        assert [r.kind for r in doc.repairs] == ["folded_line", "folded_line"]
        assert [r.line_number for r in doc.repairs] == [4, 5]

    def test_a_clean_file_parsed_leniently_reports_nothing(
        self, minimal_gedcom_path: Path
    ) -> None:
        doc = parse_file(minimal_gedcom_path, lenient=True)
        assert doc.repairs == []

    def test_lenient_parse_of_a_clean_file_matches_the_strict_one(
        self, minimal_gedcom_path: Path
    ) -> None:
        strict = parse_file(minimal_gedcom_path)
        lenient = parse_file(minimal_gedcom_path, lenient=True)
        assert [i.xref_id for i in lenient.individuals] == [i.xref_id for i in strict.individuals]
        assert serialize(lenient.root) == serialize(strict.root)

    def test_strict_parse_reports_no_repairs(self, minimal_gedcom_path: Path) -> None:
        assert parse_file(minimal_gedcom_path).repairs == []

    def test_a_document_built_by_hand_reports_no_repairs(
        self, build_document: BuildDocument
    ) -> None:
        assert build_document(["0 HEAD", "0 TRLR"]).repairs == []

    def test_utf16_is_never_byte_repaired(self, tmp_path: Path) -> None:
        # UTF-16 code units routinely contain byte pairs the split-
        # character pattern matches; running it would corrupt the file.
        content = "0 HEAD\n1 CHAR UTF-16\n0 @I1@ INDI\n1 NAME Zażółć /Gęślą/\n0 TRLR\n"
        path = tmp_path / "utf16.ged"
        path.write_bytes(content.encode("utf-16"))
        doc = parse_file(path, lenient=True)
        assert doc.individuals[0].name.value == "Zażółć /Gęślą/"
        assert doc.repairs == []

    def test_lenient_parse_still_raises_on_damage_it_cannot_explain(
        self, tmp_path: Path
    ) -> None:
        # A stray byte that is not a split character stays an error:
        # lenient means "repair the two known defects", not "accept
        # anything".
        path = tmp_path / "garbage.ged"
        path.write_bytes(b"0 HEAD\n1 NOTE \xff\xfe\xfd\n0 TRLR\n")
        with pytest.raises(UnicodeDecodeError):
            parse_file(path, lenient=True)


class TestSave:
    def test_round_trips_through_parse_file(
        self, minimal_gedcom_path: Path, tmp_path: Path
    ) -> None:
        doc = parse_file(minimal_gedcom_path)
        out_path = tmp_path / "out.ged"
        doc.save(out_path)
        reloaded = parse_file(out_path)
        assert len(reloaded.individuals) == len(doc.individuals)
        assert len(reloaded.families) == len(doc.families)
        assert reloaded.get("@I1@").name.value == doc.get("@I1@").name.value

    def test_accepts_str_path_as_well_as_path_object(
        self, build_document: BuildDocument, tmp_path: Path
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NAME John /Doe/"])
        out_path = tmp_path / "out.ged"
        doc.save(str(out_path))
        assert out_path.exists()

    def test_writes_utf8_bom_by_default(
        self, build_document: BuildDocument, tmp_path: Path
    ) -> None:
        doc = build_document(["0 @I1@ INDI"])
        out_path = tmp_path / "out.ged"
        doc.save(out_path)
        assert out_path.read_bytes().startswith(b"\xef\xbb\xbf")

    def test_preserves_utf16_char_declaration(
        self, build_document: BuildDocument, tmp_path: Path
    ) -> None:
        doc = build_document(["0 HEAD", "1 CHAR UTF-16", "0 @I1@ INDI", "0 TRLR"])
        out_path = tmp_path / "out.ged"
        doc.save(out_path)
        raw = out_path.read_bytes()
        assert raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff")
        # Must still round-trip cleanly through the CHAR/BOM cross-check.
        reloaded = parse_file(out_path)
        assert len(reloaded.individuals) == 1

    def test_preserves_long_note_via_conc(
        self, build_document: BuildDocument, tmp_path: Path
    ) -> None:
        long_note = "n" * 400
        doc = build_document(["0 @I1@ INDI", f"1 NOTE {long_note}"])
        out_path = tmp_path / "out.ged"
        doc.save(out_path)
        reloaded = parse_file(out_path)
        note_node = reloaded.get("@I1@").raw_node.child_by_tag("NOTE")
        assert note_node is not None
        assert note_node.value == long_note
