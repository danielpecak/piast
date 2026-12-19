"""Tests for piast.validation.schema.

These deliberately do *not* restate the tables' contents. A test that
mirrors ``AT_MOST_ONE``/``POINTER_TARGET_TAG`` entry-for-entry is a
tautology: a wrong entry passes as long as it is wrong in both places,
and a purely additive change (the planned ``NOTE``/``SOUR``/``REPO``/
``OBJE`` extension) breaks the test for no reason.

Instead each test iterates over whatever the table currently holds and
asserts the *property* that makes an entry meaningful — that ``validate()``
actually enforces it. New rows are covered automatically; a row that
exists but is never enforced fails.
"""

from __future__ import annotations

import pytest

from piast.model.document import GedcomDocument
from piast.parser.tokenizer import tokenize
from piast.parser.tree_builder import build_tree
from piast.validation import schema
from piast.validation.validator import validate

_VALID_HEADER = [
    "0 HEAD",
    "1 GEDC",
    "2 VERS 5.5.5",
    "2 FORM LINEAGE-LINKED",
    "3 VERS 5.5.5",
    "1 CHAR UTF-8",
]
_TRAILER = ["0 TRLR"]

_SAFE_VALUES = {"SEX": "M", "PEDI": "birth", "CHAR": "UTF-8"}
"""Values for the tags carrying a closed value set, so a cardinality probe
doesn't also trip the value check and muddy the assertion."""


def _doc(lines: list[str]) -> GedcomDocument:
    return GedcomDocument(build_tree(tokenize([*_VALID_HEADER, *lines, *_TRAILER])))


def _child_line(level: int, tag: str) -> str:
    """A sub-record line for ``tag``, safe to repeat inside a probe document.

    Pointer tags are emitted bare (no value): the validator skips a
    valueless pointer, so the probe measures cardinality alone instead of
    also reporting a dangling pointer.
    """
    if tag in schema.POINTER_TARGET_TAG:
        return f"{level} {tag}"
    return f"{level} {tag} {_SAFE_VALUES.get(tag, 'x')}"


def _required_children(parent_tag: str, level: int) -> list[str]:
    """The sub-records ``parent_tag`` must carry, so a probe isolates one rule.

    Without this, a probe for (say) a pointer rule on a tag that also has
    a mandatory child would report two issues, and the assertion could no
    longer tell which rule fired.
    """
    return [
        _child_line(level, child)
        for parent, child in sorted(schema.REQUIRED_CHILD)
        if parent == parent_tag
    ]


class TestAtMostOneIsEnforced:
    """Every capped pair must actually be rejected past its cap.

    ``AT_MOST_ONE`` is keyed by tag pair alone, independent of ancestor
    path (documented in ``schema.py``), so nesting the parent under a
    throwaway ``INDI`` is a valid probe for every row, including the
    header ones.
    """

    @pytest.mark.parametrize(("pair", "max_allowed"), sorted(schema.AT_MOST_ONE.items()))
    def test_exceeding_the_cap_is_flagged(self, pair: tuple[str, str], max_allowed: int) -> None:
        parent_tag, child_tag = pair
        lines = ["0 @I1@ INDI", f"1 {parent_tag}"]
        lines += [_child_line(2, child_tag) for _ in range(max_allowed + 1)]

        issues = validate(_doc(lines))

        assert len(issues) == 1, f"expected exactly one issue for {pair}, got {issues}"
        assert child_tag in issues[0].message
        assert issues[0].severity == "error"
        assert issues[0].xref_id == "@I1@"

    @pytest.mark.parametrize(("pair", "max_allowed"), sorted(schema.AT_MOST_ONE.items()))
    def test_staying_within_the_cap_is_accepted(
        self, pair: tuple[str, str], max_allowed: int
    ) -> None:
        parent_tag, child_tag = pair
        lines = ["0 @I1@ INDI", f"1 {parent_tag}"]
        lines += [_child_line(2, child_tag) for _ in range(max_allowed)]

        assert validate(_doc(lines)) == []


class TestUncappedPairsStayUncapped:
    @pytest.mark.parametrize(
        "pair", [("INDI", "NAME"), ("INDI", "FAMC"), ("INDI", "FAMS"), ("FAM", "CHIL")]
    )
    def test_repeatable_pair_is_absent_from_the_table(self, pair: tuple[str, str]) -> None:
        # These are {0:M} per GEDCOM 5.5.5; capping them would be a bug the
        # enforcement tests above could never catch.
        assert pair not in schema.AT_MOST_ONE


class TestRulesAreNotSilentlyLost:
    """Anchors a few rules against accidental deletion.

    The enforcement tests above iterate over the tables, so they verify
    every row that *is* there but cannot notice one that disappears — a
    deleted row simply stops being parametrized. This is the one thing a
    literal mirror of the table did well, kept here as a deliberately
    small subset (rules the typed model itself depends on) rather than a
    full copy, so the tables can still grow without touching this file.
    """

    @pytest.mark.parametrize(
        "pair",
        [("INDI", "SEX"), ("FAM", "HUSB"), ("FAM", "WIFE"), ("FAMC", "PEDI")],
    )
    def test_core_cardinality_rule_still_present(self, pair: tuple[str, str]) -> None:
        assert pair in schema.AT_MOST_ONE

    @pytest.mark.parametrize(
        "pointer_tag", ["FAMC", "FAMS", "HUSB", "WIFE", "CHIL"]
    )
    def test_core_pointer_rule_still_present(self, pointer_tag: str) -> None:
        # These five drive Individual.families_as_*/Family.husband/.wife/
        # .children; losing one would silently stop validating the graph
        # the whole library is built on.
        assert pointer_tag in schema.POINTER_TARGET_TAG


class TestPointerTargetTagIsEnforced:
    """Every pointer row must actually reject a pointer to the wrong record type."""

    @pytest.mark.parametrize(
        ("pointer_tag", "target_tag"), sorted(schema.POINTER_TARGET_TAG.items())
    )
    def test_pointer_to_wrong_record_type_is_flagged(
        self, pointer_tag: str, target_tag: str
    ) -> None:
        wrong_tag = "FAM" if target_tag != "FAM" else "INDI"
        issues = validate(
            _doc(
                [
                    "0 @I1@ INDI",
                    f"1 {pointer_tag} @W1@",
                    *_required_children(pointer_tag, 2),
                    f"0 @W1@ {wrong_tag}",
                ]
            )
        )

        assert len(issues) == 1, f"expected exactly one issue for {pointer_tag}, got {issues}"
        assert issues[0].severity == "error"
        assert target_tag in issues[0].message
        assert wrong_tag in issues[0].message

    @pytest.mark.parametrize(
        ("pointer_tag", "target_tag"), sorted(schema.POINTER_TARGET_TAG.items())
    )
    def test_pointer_to_the_right_record_type_is_accepted(
        self, pointer_tag: str, target_tag: str
    ) -> None:
        issues = validate(
            _doc(
                [
                    "0 @I1@ INDI",
                    f"1 {pointer_tag} @T1@",
                    *_required_children(pointer_tag, 2),
                    f"0 @T1@ {target_tag}",
                ]
            )
        )
        assert issues == []

    @pytest.mark.parametrize("pointer_tag", sorted(schema.POINTER_TARGET_TAG))
    def test_dangling_pointer_is_flagged(self, pointer_tag: str) -> None:
        issues = validate(
            _doc(
                [
                    "0 @I1@ INDI",
                    f"1 {pointer_tag} @MISSING@",
                    *_required_children(pointer_tag, 2),
                ]
            )
        )

        assert len(issues) == 1
        assert "@MISSING@" in issues[0].message


class TestRequiredChildIsEnforced:
    """Every mandatory sub-record must actually be demanded.

    ``{1:1}`` in the spec means both "at most one" (``AT_MOST_ONE``) and
    "at least one" — this is the second half.
    """

    @pytest.mark.parametrize("pair", sorted(schema.REQUIRED_CHILD))
    def test_missing_required_child_is_flagged(self, pair: tuple[str, str]) -> None:
        parent_tag, child_tag = pair
        issues = validate(_doc(["0 @I1@ INDI", f"1 {parent_tag} @T1@", "0 @T1@ INDI"]))

        assert len(issues) == 1, f"expected exactly one issue for {pair}, got {issues}"
        assert issues[0].severity == "error"
        assert child_tag in issues[0].message
        assert issues[0].xref_id == "@I1@"

    @pytest.mark.parametrize("pair", sorted(schema.REQUIRED_CHILD))
    def test_present_required_child_is_accepted(self, pair: tuple[str, str]) -> None:
        parent_tag, child_tag = pair
        issues = validate(
            _doc(
                [
                    "0 @I1@ INDI",
                    f"1 {parent_tag} @T1@",
                    _child_line(2, child_tag),
                    "0 @T1@ INDI",
                ]
            )
        )
        assert issues == []


class TestAssociationStructure:
    """ASSOCIATION_STRUCTURE, per the GEDCOM 5.5.5 definition.

    ``n ASSO <XREF:INDI>`` with ``+1 RELA <RELATION_IS_DESCRIPTOR> {1:1}``.
    The spec is explicit that an association pointer only ever links an
    INDI to an INDI, and that ASSO is for relationships the lineage-linked
    form cannot express — a parent-child link must go through FAMC/CHIL,
    not ASSO.
    """

    def test_spec_example_validates_clean(self) -> None:
        # The example given in the spec itself: @I2@ is Fred's godfather.
        issues = validate(
            _doc(
                [
                    "0 @I1@ INDI",
                    "1 NAME Fred /Jones/",
                    "1 ASSO @I2@",
                    "2 RELA Godfather",
                    "0 @I2@ INDI",
                ]
            )
        )
        assert issues == []

    def test_asso_without_rela_is_flagged(self) -> None:
        issues = validate(_doc(["0 @I1@ INDI", "1 ASSO @I2@", "0 @I2@ INDI"]))
        assert len(issues) == 1
        assert "RELA" in issues[0].message

    def test_two_rela_under_one_asso_is_flagged(self) -> None:
        issues = validate(
            _doc(
                [
                    "0 @I1@ INDI",
                    "1 ASSO @I2@",
                    "2 RELA Godfather",
                    "2 RELA Witness",
                    "0 @I2@ INDI",
                ]
            )
        )
        assert len(issues) == 1
        assert "RELA" in issues[0].message

    def test_asso_pointing_at_a_family_is_flagged(self) -> None:
        # "The association pointer only associates INDI records to INDI
        # records" — a FAM target is an error even though @F1@ exists.
        issues = validate(
            _doc(["0 @I1@ INDI", "1 ASSO @F1@", "2 RELA Witness", "0 @F1@ FAM"])
        )
        assert len(issues) == 1
        assert "INDI" in issues[0].message
        assert "FAM" in issues[0].message

    def test_dangling_asso_is_flagged(self) -> None:
        issues = validate(_doc(["0 @I1@ INDI", "1 ASSO @I99@", "2 RELA Witness"]))
        assert len(issues) == 1
        assert "@I99@" in issues[0].message

    def test_several_associations_on_one_person_are_allowed(self) -> None:
        # ASSO itself is {0:M} — a person can have any number of them.
        issues = validate(
            _doc(
                [
                    "0 @I1@ INDI",
                    "1 ASSO @I2@",
                    "2 RELA Godfather",
                    "1 ASSO @I3@",
                    "2 RELA Godmother",
                    "0 @I2@ INDI",
                    "0 @I3@ INDI",
                ]
            )
        )
        assert issues == []

    def test_source_and_note_under_asso_are_unconstrained(self) -> None:
        # SOURCE_CITATION and NOTE_STRUCTURE under ASSO are both {0:M}.
        issues = validate(
            _doc(
                [
                    "0 @I1@ INDI",
                    "1 ASSO @I2@",
                    "2 RELA Godfather",
                    "2 SOUR @S1@",
                    "2 SOUR @S2@",
                    "2 NOTE first remark",
                    "2 NOTE second remark",
                    "0 @I2@ INDI",
                    "0 @S1@ SOUR",
                    "0 @S2@ SOUR",
                ]
            )
        )
        assert issues == []


class TestSourceCitation:
    """SOURCE_CITATION, per the GEDCOM 5.5.5 definition.

    ``n SOUR <XREF:SOUR>`` with ``PAGE``/``EVEN``/``DATA``/``QUAY`` all
    ``{0:1}``, ``EVEN.ROLE`` and ``DATA.DATE`` ``{0:1}``, and
    ``DATA.TEXT``/``MULTIMEDIA_LINK``/``NOTE_STRUCTURE`` ``{0:M}``.
    """

    def _cite(self, *citation_lines: str) -> list[str]:
        return [
            "0 @I1@ INDI",
            "1 SOUR @S1@",
            *citation_lines,
            "0 @S1@ SOUR",
        ]

    def test_fully_populated_citation_validates_clean(self) -> None:
        issues = validate(
            _doc(
                self._cite(
                    "2 PAGE Book 3, page 17",
                    "2 EVEN BIRT",
                    "3 ROLE CHIL",
                    "2 DATA",
                    "3 DATE 3 JAN 1850",
                    "3 TEXT Anno Domini 1850...",
                    "2 QUAY 3",
                )
            )
        )
        assert issues == []

    def test_two_page_entries_are_flagged(self) -> None:
        issues = validate(_doc(self._cite("2 PAGE p. 17", "2 PAGE p. 18")))
        assert len(issues) == 1
        assert "PAGE" in issues[0].message

    def test_two_quay_entries_are_flagged(self) -> None:
        issues = validate(_doc(self._cite("2 QUAY 3", "2 QUAY 2")))
        assert len(issues) == 1
        assert "QUAY" in issues[0].message

    def test_two_role_entries_under_one_even_are_flagged(self) -> None:
        issues = validate(
            _doc(self._cite("2 EVEN BIRT", "3 ROLE CHIL", "3 ROLE HUSB"))
        )
        assert len(issues) == 1
        assert "ROLE" in issues[0].message

    def test_two_date_entries_under_one_data_are_flagged(self) -> None:
        issues = validate(
            _doc(self._cite("2 DATA", "3 DATE 3 JAN 1850", "3 DATE 4 JAN 1850"))
        )
        assert len(issues) == 1
        assert "DATE" in issues[0].message

    def test_repeated_text_under_data_is_allowed(self) -> None:
        # DATA.TEXT is {0:M} — several excerpts from one source are normal.
        issues = validate(
            _doc(self._cite("2 DATA", "3 TEXT first excerpt", "3 TEXT second excerpt"))
        )
        assert issues == []

    def test_repeated_notes_and_media_on_a_citation_are_allowed(self) -> None:
        issues = validate(
            _doc(
                [
                    "0 @I1@ INDI",
                    "1 SOUR @S1@",
                    "2 NOTE first remark",
                    "2 NOTE second remark",
                    "2 OBJE @O1@",
                    "2 OBJE @O2@",
                    "0 @S1@ SOUR",
                    "0 @O1@ OBJE",
                    "1 FILE a.jpg",
                    "0 @O2@ OBJE",
                    "1 FILE b.jpg",
                ]
            )
        )
        assert issues == []


class TestSourceRepositoryCitation:
    """SOURCE_REPOSITORY_CITATION: ``n REPO <XREF:REPO>`` + ``CALN.MEDI``.

    Both ``CALN`` and its ``MEDI`` are ``{0:1}`` in 5.5.5 — narrower than
    5.5.1, which allowed repeating call numbers.
    """

    def test_repository_citation_with_call_number_validates_clean(self) -> None:
        issues = validate(
            _doc(
                [
                    "0 @S1@ SOUR",
                    "1 TITL Parish register",
                    "1 REPO @R1@",
                    "2 CALN 34/1850",
                    "3 MEDI Book",
                    "0 @R1@ REPO",
                    "1 NAME State Archive",
                ]
            )
        )
        assert issues == []

    def test_two_call_numbers_are_flagged(self) -> None:
        issues = validate(
            _doc(
                [
                    "0 @S1@ SOUR",
                    "1 REPO @R1@",
                    "2 CALN 34/1850",
                    "2 CALN 35/1851",
                    "0 @R1@ REPO",
                ]
            )
        )
        assert len(issues) == 1
        assert "CALN" in issues[0].message

    def test_two_media_types_under_one_call_number_are_flagged(self) -> None:
        issues = validate(
            _doc(
                [
                    "0 @S1@ SOUR",
                    "1 REPO @R1@",
                    "2 CALN 34/1850",
                    "3 MEDI Book",
                    "3 MEDI Microfilm",
                    "0 @R1@ REPO",
                ]
            )
        )
        assert len(issues) == 1
        assert "MEDI" in issues[0].message

    def test_repository_record_itself_is_unaffected_by_citation_rules(self) -> None:
        # REPO names two different structures: this record, and the
        # citation above. The record has a NAME and no CALN.
        issues = validate(_doc(["0 @R1@ REPO", "1 NAME State Archive"]))
        assert issues == []


class TestOptionalPointerTargetTagIsEnforced:
    """Pointer-or-text tags: checked when they hold an xref, ignored otherwise.

    The distinction exists because these tags carry literal text in
    perfectly valid files. Treating them as always-pointers reports
    errors on an inline ``NOTE`` and on ``HEAD.SOUR`` (the writing
    program's id) — the false positives these tests exist to prevent.
    """

    @pytest.mark.parametrize(
        ("pointer_tag", "target_tag"), sorted(schema.OPTIONAL_POINTER_TARGET_TAG.items())
    )
    def test_xref_valued_pointer_to_wrong_record_type_is_flagged(
        self, pointer_tag: str, target_tag: str
    ) -> None:
        wrong_tag = "FAM" if target_tag != "FAM" else "INDI"
        issues = validate(
            _doc(["0 @I1@ INDI", f"1 {pointer_tag} @W1@", f"0 @W1@ {wrong_tag}"])
        )
        assert len(issues) == 1
        assert target_tag in issues[0].message

    @pytest.mark.parametrize(
        ("pointer_tag", "target_tag"), sorted(schema.OPTIONAL_POINTER_TARGET_TAG.items())
    )
    def test_xref_valued_pointer_to_right_record_type_is_accepted(
        self, pointer_tag: str, target_tag: str
    ) -> None:
        assert (
            validate(_doc(["0 @I1@ INDI", f"1 {pointer_tag} @T1@", f"0 @T1@ {target_tag}"]))
            == []
        )

    @pytest.mark.parametrize("pointer_tag", sorted(schema.OPTIONAL_POINTER_TARGET_TAG))
    def test_dangling_xref_valued_pointer_is_flagged(self, pointer_tag: str) -> None:
        issues = validate(_doc(["0 @I1@ INDI", f"1 {pointer_tag} @MISSING@"]))
        assert len(issues) == 1
        assert "@MISSING@" in issues[0].message

    @pytest.mark.parametrize("pointer_tag", sorted(schema.OPTIONAL_POINTER_TARGET_TAG))
    def test_literal_text_value_is_not_reported_as_a_broken_pointer(
        self, pointer_tag: str
    ) -> None:
        assert validate(_doc(["0 @I1@ INDI", f"1 {pointer_tag} Some literal text"])) == []

    @pytest.mark.parametrize("pointer_tag", sorted(schema.OPTIONAL_POINTER_TARGET_TAG))
    def test_at_wrapped_text_is_not_reported_as_a_broken_pointer(
        self, pointer_tag: str
    ) -> None:
        # Same trap the model layer had: "@"-wrapped text is not an xref.
        # Unescaped, it breaks the "@@" rule — reported as exactly that,
        # never as a pointer that fails to resolve.
        issues = validate(_doc(["0 @I1@ INDI", f"1 {pointer_tag} @unclear date@"]))
        assert [i.message for i in issues] == [
            f"{pointer_tag} value contains a single '@'; a literal '@' must be written as '@@'"
        ]

    @pytest.mark.parametrize("pointer_tag", sorted(schema.OPTIONAL_POINTER_TARGET_TAG))
    def test_escaped_at_wrapped_text_is_accepted(self, pointer_tag: str) -> None:
        assert validate(_doc(["0 @I1@ INDI", f"1 {pointer_tag} @@unclear date@@"])) == []

    def test_inline_note_on_a_record_is_accepted(self) -> None:
        assert validate(_doc(["0 @I1@ INDI", "1 NOTE Died of typhus in 1915."])) == []

    def test_top_level_note_record_carrying_its_text_is_accepted(self) -> None:
        # A NOTE *record* keeps its text on the record line, so the value
        # of a level-0 NOTE is text and must not be read as a pointer.
        assert validate(_doc(["0 @N1@ NOTE The parish register was destroyed."])) == []

    def test_head_sour_system_id_is_accepted(self) -> None:
        # HEAD.SOUR is <APPROVED_SYSTEM_ID> (the writing program), not a
        # pointer to a SOUR record.
        lines = [
            "0 HEAD",
            "1 SOUR Gramps",
            "1 GEDC",
            "2 VERS 5.5.5",
            "2 FORM LINEAGE-LINKED",
            "3 VERS 5.5.5",
            "1 CHAR UTF-8",
            "0 TRLR",
        ]
        assert validate(GedcomDocument(build_tree(tokenize(lines)))) == []

    def test_source_citation_pointer_is_still_validated(self) -> None:
        # Leniency must not cost real coverage: an xref-shaped SOUR that
        # doesn't resolve is still an error.
        issues = validate(_doc(["0 @I1@ INDI", "1 SOUR @S99@"]))
        assert len(issues) == 1
        assert "@S99@" in issues[0].message


class TestPointerTagKindsAreDisjoint:
    def test_no_tag_is_both_strict_and_optional(self) -> None:
        # The validator consults the strict table first, so an overlap
        # would silently disable the lenient handling.
        assert not (
            set(schema.POINTER_TARGET_TAG) & set(schema.OPTIONAL_POINTER_TARGET_TAG)
        )


class TestClosedValueSetsAreEnforced:
    @pytest.mark.parametrize("value", sorted(schema.VALID_SEX_VALUES))
    def test_every_listed_sex_value_is_accepted(self, value: str) -> None:
        assert validate(_doc(["0 @I1@ INDI", f"1 SEX {value}"])) == []

    def test_sex_value_outside_the_set_is_flagged(self) -> None:
        issues = validate(_doc(["0 @I1@ INDI", "1 SEX Q"]))
        assert len(issues) == 1
        assert "SEX" in issues[0].message

    @pytest.mark.parametrize("value", sorted(schema.VALID_PEDI_VALUES))
    def test_every_listed_pedi_value_is_accepted(self, value: str) -> None:
        lines = ["0 @I1@ INDI", "1 FAMC @F1@", f"2 PEDI {value}", "0 @F1@ FAM"]
        assert validate(_doc(lines)) == []

    def test_pedi_value_outside_the_set_is_flagged(self) -> None:
        lines = ["0 @I1@ INDI", "1 FAMC @F1@", "2 PEDI stepchild", "0 @F1@ FAM"]
        issues = validate(_doc(lines))
        assert len(issues) == 1
        assert "PEDI" in issues[0].message

    @pytest.mark.parametrize("value", sorted(schema.VALID_CHAR_VALUES))
    def test_every_listed_char_value_is_accepted(self, value: str) -> None:
        lines = [
            "0 HEAD",
            "1 GEDC",
            "2 VERS 5.5.5",
            "2 FORM LINEAGE-LINKED",
            "3 VERS 5.5.5",
            f"1 CHAR {value}",
            "0 TRLR",
        ]
        assert validate(GedcomDocument(build_tree(tokenize(lines)))) == []

    def test_char_value_outside_the_set_is_flagged(self) -> None:
        lines = [
            "0 HEAD",
            "1 GEDC",
            "2 VERS 5.5.5",
            "2 FORM LINEAGE-LINKED",
            "3 VERS 5.5.5",
            "1 CHAR ANSEL",
            "0 TRLR",
        ]
        issues = validate(GedcomDocument(build_tree(tokenize(lines))))
        assert len(issues) == 1
        assert "CHAR" in issues[0].message
