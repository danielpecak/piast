"""Tests for piast.validation.validator.validate and ValidationIssue."""

from __future__ import annotations

import pytest

from piast.model.document import GedcomDocument
from piast.parser.tokenizer import tokenize
from piast.parser.tree_builder import build_tree
from piast.validation.validator import ValidationIssue, validate


def _doc(lines: list[str]) -> GedcomDocument:
    return GedcomDocument(build_tree(tokenize(lines)))


_VALID_HEADER = [
    "0 HEAD",
    "1 GEDC",
    "2 VERS 5.5.5",
    "2 FORM LINEAGE-LINKED",
    "3 VERS 5.5.5",
    "1 CHAR UTF-8",
]
_TRAILER = ["0 TRLR"]


def _wrap(*record_lines: str) -> list[str]:
    """Wraps arbitrary record lines with an otherwise fully spec-valid header/trailer.

    Isolates each test's single violation: with a clean header and trailer,
    any issue found is attributable to the wrapped lines.
    """
    return [*_VALID_HEADER, *record_lines, *_TRAILER]


class TestHeaderRequired:
    def test_missing_head_is_flagged(self) -> None:
        issues = validate(_doc(["0 TRLR"]))
        assert any(i.severity == "error" and "HEAD" in i.message for i in issues)

    def test_head_not_first_record_is_flagged(self) -> None:
        doc = _doc(["0 @I1@ INDI", *_VALID_HEADER, *_TRAILER])
        issues = validate(doc)
        assert any("first" in i.message.lower() for i in issues)

    def test_multiple_head_records_is_flagged(self) -> None:
        doc = _doc([*_VALID_HEADER, *_VALID_HEADER, *_TRAILER])
        issues = validate(doc)
        assert any("HEAD" in i.message and "exactly 1" in i.message for i in issues)

    def test_missing_gedc_is_flagged(self) -> None:
        doc = _doc(["0 HEAD", "1 CHAR UTF-8", "0 TRLR"])
        issues = validate(doc)
        assert any("GEDC" in i.message for i in issues)

    def test_missing_gedc_vers_is_flagged(self) -> None:
        doc = _doc(
            [
                "0 HEAD",
                "1 GEDC",
                "2 FORM LINEAGE-LINKED",
                "3 VERS 5.5.5",
                "1 CHAR UTF-8",
                "0 TRLR",
            ]
        )
        issues = validate(doc)
        assert any("GEDC.VERS" in i.message for i in issues)

    def test_missing_gedc_form_is_flagged(self) -> None:
        doc = _doc(["0 HEAD", "1 GEDC", "2 VERS 5.5.5", "1 CHAR UTF-8", "0 TRLR"])
        issues = validate(doc)
        assert any("GEDC.FORM" in i.message for i in issues)

    def test_missing_gedc_form_vers_is_flagged(self) -> None:
        doc = _doc(
            [
                "0 HEAD",
                "1 GEDC",
                "2 VERS 5.5.5",
                "2 FORM LINEAGE-LINKED",
                "1 CHAR UTF-8",
                "0 TRLR",
            ]
        )
        issues = validate(doc)
        assert any("FORM.VERS" in i.message for i in issues)

    def test_missing_char_is_flagged(self) -> None:
        doc = _doc(
            [
                "0 HEAD",
                "1 GEDC",
                "2 VERS 5.5.5",
                "2 FORM LINEAGE-LINKED",
                "3 VERS 5.5.5",
                "0 TRLR",
            ]
        )
        issues = validate(doc)
        assert any("CHAR" in i.message for i in issues)

    def test_invalid_char_value_is_flagged(self) -> None:
        doc = _doc(
            [
                "0 HEAD",
                "1 GEDC",
                "2 VERS 5.5.5",
                "2 FORM LINEAGE-LINKED",
                "3 VERS 5.5.5",
                "1 CHAR ANSEL",
                "0 TRLR",
            ]
        )
        issues = validate(doc)
        assert any("CHAR" in i.message and "ANSEL" in i.message for i in issues)

    def test_fully_valid_header_and_trailer_produce_no_issues(self) -> None:
        assert validate(_doc([*_VALID_HEADER, *_TRAILER])) == []


class TestTrailerRequired:
    def test_missing_trlr_is_flagged(self) -> None:
        issues = validate(_doc([*_VALID_HEADER]))
        assert any("TRLR" in i.message for i in issues)

    def test_trlr_not_last_record_is_flagged(self) -> None:
        doc = _doc([*_VALID_HEADER, "0 TRLR", "0 @I1@ INDI"])
        issues = validate(doc)
        assert any("last" in i.message.lower() for i in issues)

    def test_multiple_trlr_records_is_flagged(self) -> None:
        doc = _doc([*_VALID_HEADER, "0 TRLR", "0 TRLR"])
        issues = validate(doc)
        assert any("TRLR" in i.message and "exactly 1" in i.message for i in issues)


class TestXrefUniqueness:
    def test_duplicate_xref_across_record_types_is_flagged(self) -> None:
        doc = _doc(_wrap("0 @X1@ INDI", "0 @X1@ FAM"))
        issues = validate(doc)
        assert len(issues) == 1
        assert issues[0].severity == "error"
        assert "@X1@" in issues[0].message
        assert "duplicate" in issues[0].message.lower()

    def test_unique_xrefs_produce_no_duplicate_issue(self) -> None:
        doc = _doc(_wrap("0 @I1@ INDI", "0 @F1@ FAM"))
        assert validate(doc) == []


class TestDanglingPointers:
    def test_famc_pointing_at_nonexistent_family_is_flagged(self) -> None:
        doc = _doc(_wrap("0 @I1@ INDI", "1 FAMC @F99@"))
        issues = validate(doc)
        assert len(issues) == 1
        assert issues[0].severity == "error"
        assert "@F99@" in issues[0].message
        assert issues[0].xref_id == "@I1@"

    def test_fams_pointing_at_nonexistent_family_is_flagged(self) -> None:
        doc = _doc(_wrap("0 @I1@ INDI", "1 FAMS @F99@"))
        issues = validate(doc)
        assert len(issues) == 1
        assert "@F99@" in issues[0].message

    def test_husb_pointing_at_nonexistent_individual_is_flagged(self) -> None:
        doc = _doc(_wrap("0 @F1@ FAM", "1 HUSB @I99@"))
        issues = validate(doc)
        assert len(issues) == 1
        assert "@I99@" in issues[0].message
        assert issues[0].xref_id == "@F1@"

    def test_wife_pointing_at_nonexistent_individual_is_flagged(self) -> None:
        doc = _doc(_wrap("0 @F1@ FAM", "1 WIFE @I99@"))
        issues = validate(doc)
        assert len(issues) == 1

    def test_chil_pointing_at_nonexistent_individual_is_flagged(self) -> None:
        doc = _doc(_wrap("0 @F1@ FAM", "1 CHIL @I99@"))
        issues = validate(doc)
        assert len(issues) == 1

    def test_pointer_to_wrong_record_type_is_flagged(self) -> None:
        # HUSB pointing at a FAM xref instead of an INDI xref: @F1@ exists,
        # so this is a type mismatch, not a dangling pointer.
        doc = _doc(_wrap("0 @F1@ FAM", "1 HUSB @F1@"))
        issues = validate(doc)
        assert len(issues) == 1
        assert "FAM" in issues[0].message
        assert "INDI" in issues[0].message

    def test_bare_pointer_with_no_value_is_not_flagged(self) -> None:
        doc = _doc(_wrap("0 @F1@ FAM", "1 HUSB"))
        assert validate(doc) == []

    def test_valid_pointers_produce_no_issues(self) -> None:
        doc = _doc(
            _wrap(
                "0 @I1@ INDI",
                "1 FAMS @F1@",
                "0 @I2@ INDI",
                "1 FAMC @F1@",
                "0 @F1@ FAM",
                "1 HUSB @I1@",
                "1 CHIL @I2@",
            )
        )
        assert validate(doc) == []


class TestCardinalityViolations:
    """Spot-checks in real record context.

    Exhaustive coverage of every ``AT_MOST_ONE`` row lives in
    ``test_schema.py``, which drives the table itself; these keep a few
    cases written out against realistic records. Each wraps a single
    violation in an otherwise valid document, so the assertion is on the
    *exact* issue list — ``any(...)`` would pass even if the validator
    also emitted a pile of spurious issues.
    """

    def test_multiple_sex_under_individual_is_flagged(self) -> None:
        doc = _doc(_wrap("0 @I1@ INDI", "1 SEX M", "1 SEX F"))
        issues = validate(doc)
        assert len(issues) == 1
        assert "SEX" in issues[0].message
        assert issues[0].xref_id == "@I1@"

    def test_multiple_husb_under_family_is_flagged(self) -> None:
        doc = _doc(
            _wrap("0 @F1@ FAM", "1 HUSB @I1@", "1 HUSB @I2@", "0 @I1@ INDI", "0 @I2@ INDI")
        )
        issues = validate(doc)
        assert len(issues) == 1
        assert "HUSB" in issues[0].message
        assert issues[0].xref_id == "@F1@"

    def test_multiple_wife_under_family_is_flagged(self) -> None:
        doc = _doc(
            _wrap("0 @F1@ FAM", "1 WIFE @I1@", "1 WIFE @I2@", "0 @I1@ INDI", "0 @I2@ INDI")
        )
        issues = validate(doc)
        assert len(issues) == 1
        assert "WIFE" in issues[0].message

    def test_multiple_pedi_under_famc_is_flagged(self) -> None:
        doc = _doc(
            _wrap("0 @I1@ INDI", "1 FAMC @F1@", "2 PEDI birth", "2 PEDI adopted", "0 @F1@ FAM")
        )
        issues = validate(doc)
        assert len(issues) == 1
        assert "PEDI" in issues[0].message
        assert issues[0].xref_id == "@I1@"

    def test_multiple_npfx_under_name_is_flagged(self) -> None:
        doc = _doc(_wrap("0 @I1@ INDI", "1 NAME John /Doe/", "2 NPFX Mr.", "2 NPFX Dr."))
        issues = validate(doc)
        assert len(issues) == 1
        assert "NPFX" in issues[0].message

    def test_multiple_nsfx_under_name_is_flagged(self) -> None:
        doc = _doc(_wrap("0 @I1@ INDI", "1 NAME John /Doe/", "2 NSFX Jr.", "2 NSFX III"))
        issues = validate(doc)
        assert len(issues) == 1
        assert "NSFX" in issues[0].message

    def test_multiple_date_under_birt_is_flagged(self) -> None:
        doc = _doc(_wrap("0 @I1@ INDI", "1 BIRT", "2 DATE 1900", "2 DATE 1901"))
        issues = validate(doc)
        assert len(issues) == 1
        assert "DATE" in issues[0].message

    def test_multiple_plac_under_deat_is_flagged(self) -> None:
        doc = _doc(_wrap("0 @I1@ INDI", "1 DEAT", "2 PLAC Warsaw", "2 PLAC Krakow"))
        issues = validate(doc)
        assert len(issues) == 1
        assert "PLAC" in issues[0].message

    def test_multiple_caus_under_birt_is_flagged(self) -> None:
        doc = _doc(_wrap("0 @I1@ INDI", "1 BIRT", "2 CAUS A", "2 CAUS B"))
        issues = validate(doc)
        assert len(issues) == 1
        assert "CAUS" in issues[0].message

    def test_two_separate_violations_are_reported_separately(self) -> None:
        # Guards against a validator that stops at the first problem, and
        # against one that double-reports a single one.
        doc = _doc(
            _wrap("0 @I1@ INDI", "1 SEX M", "1 SEX F", "1 BIRT", "2 DATE 1900", "2 DATE 1901")
        )
        issues = validate(doc)
        assert len(issues) == 2
        assert {"SEX", "DATE"} == {"SEX" if "SEX" in i.message else "DATE" for i in issues}


class TestUnconstrainedCardinality:
    def test_multiple_name_under_individual_is_not_flagged(self) -> None:
        doc = _doc(_wrap("0 @I1@ INDI", "1 NAME John /Doe/", "1 NAME Jack /Doe/"))
        assert validate(doc) == []

    def test_multiple_chil_under_family_is_not_flagged(self) -> None:
        doc = _doc(
            _wrap("0 @F1@ FAM", "1 CHIL @I1@", "1 CHIL @I2@", "0 @I1@ INDI", "0 @I2@ INDI")
        )
        assert validate(doc) == []

    def test_multiple_famc_under_individual_is_not_flagged(self) -> None:
        doc = _doc(
            _wrap("0 @I1@ INDI", "1 FAMC @F1@", "1 FAMC @F2@", "0 @F1@ FAM", "0 @F2@ FAM")
        )
        assert validate(doc) == []

    def test_multiple_fams_under_individual_is_not_flagged(self) -> None:
        doc = _doc(
            _wrap("0 @I1@ INDI", "1 FAMS @F1@", "1 FAMS @F2@", "0 @F1@ FAM", "0 @F2@ FAM")
        )
        assert validate(doc) == []


class TestValueConstraints:
    def test_invalid_sex_value_is_flagged(self) -> None:
        doc = _doc(_wrap("0 @I1@ INDI", "1 SEX Q"))
        issues = validate(doc)
        assert len(issues) == 1
        assert "SEX" in issues[0].message
        assert "Q" in issues[0].message

    def test_valid_sex_values_are_not_flagged(self) -> None:
        for value in ("M", "F", "X", "U"):
            doc = _doc(_wrap("0 @I1@ INDI", f"1 SEX {value}"))
            assert validate(doc) == []

    def test_invalid_pedi_value_is_flagged(self) -> None:
        doc = _doc(_wrap("0 @I1@ INDI", "1 FAMC @F1@", "2 PEDI stepchild", "0 @F1@ FAM"))
        issues = validate(doc)
        assert len(issues) == 1
        assert "PEDI" in issues[0].message
        assert "stepchild" in issues[0].message
        assert issues[0].xref_id == "@I1@"

    def test_valid_pedi_values_are_not_flagged(self) -> None:
        for value in ("birth", "adopted", "foster"):
            doc = _doc(_wrap("0 @I1@ INDI", "1 FAMC @F1@", f"2 PEDI {value}", "0 @F1@ FAM"))
            assert validate(doc) == []


class TestLoneAtSign:
    """GEDCOM 5.5.5 forbids a single ``@`` in text: it must be ``@@``."""

    @staticmethod
    def _at_sign_issues(*record_lines: str) -> list[ValidationIssue]:
        issues = validate(_doc(_wrap(*record_lines)))
        return [i for i in issues if "'@'" in i.message]

    def test_lone_at_sign_in_text_is_an_error(self) -> None:
        issues = self._at_sign_issues("0 @I1@ INDI", "1 EMAIL jan@example.com")
        assert len(issues) == 1
        assert issues[0].severity == "error"
        assert issues[0].xref_id == "@I1@"
        assert "EMAIL" in issues[0].message

    def test_escaped_at_sign_is_fine(self) -> None:
        assert self._at_sign_issues("0 @I1@ INDI", "1 EMAIL jan@@example.com") == []

    def test_pointer_is_fine(self) -> None:
        assert self._at_sign_issues("0 @I1@ INDI", "1 NOTE @N1@", "0 @N1@ NOTE x") == []

    def test_calendar_escapes_are_fine_anywhere_in_a_date(self) -> None:
        issues = self._at_sign_issues(
            "0 @I1@ INDI",
            "1 BIRT",
            "2 DATE BET @#DJULIAN@ 1700 AND @#DGREGORIAN@ 1710",
            "1 DEAT",
            "2 DATE @#DFRENCH R@ 1 VEND 12",
        )
        assert issues == []

    def test_one_lone_sign_among_pairs_is_still_caught(self) -> None:
        assert len(self._at_sign_issues("0 @S1@ SOUR", "1 TITL a@@b c@d")) == 1

    def test_odd_run_leaves_one_lone_sign(self) -> None:
        assert len(self._at_sign_issues("0 @S1@ SOUR", "1 TITL a@@@b")) == 1

    def test_text_that_only_looks_like_a_pointer_is_caught(self) -> None:
        # Not a pointer (space inside), so the "@"s are text and unescaped.
        assert len(self._at_sign_issues("0 @I1@ INDI", "1 NOTE @see above@")) == 1

    def test_each_offending_line_is_reported(self) -> None:
        issues = self._at_sign_issues(
            "0 @S1@ SOUR", "1 TITL a@b", "1 TEXT c@d", "0 @S2@ SOUR", "1 TITL e@f"
        )
        assert [i.xref_id for i in issues] == ["@S1@", "@S1@", "@S2@"]


class TestEmptyDocument:
    def test_empty_document_reports_missing_head_and_trailer_without_crashing(self) -> None:
        issues = validate(_doc([]))
        messages = [i.message for i in issues]
        assert any("HEAD" in m for m in messages)
        assert any("TRLR" in m for m in messages)


class TestValidationIssue:
    def test_defaults_xref_id_to_none(self) -> None:
        issue = ValidationIssue(severity="error", message="x")
        assert issue.xref_id is None

    def test_is_frozen(self) -> None:
        issue = ValidationIssue(severity="error", message="x")
        with pytest.raises(AttributeError):
            issue.message = "y"  # type: ignore[misc]

    def test_equal_when_fields_match(self) -> None:
        a = ValidationIssue(severity="error", message="x", xref_id="@I1@")
        b = ValidationIssue(severity="error", message="x", xref_id="@I1@")
        assert a == b
