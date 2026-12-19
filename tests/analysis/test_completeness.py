"""Tests for piast.analysis.completeness: how full a pedigree is, and how folded."""

from __future__ import annotations

import pytest

from piast.analysis.completeness import pedigree_collapse, pedigree_completeness
from piast.model.document import GedcomDocument
from piast.model.individual import Individual
from tests.conftest import BuildDocument

# Proband, both parents, all four grandparents: a full three generations.
FULL = [
    "0 @I1@ INDI",
    "1 FAMC @F1@",
    "0 @F1@ FAM",
    "1 HUSB @IF@",
    "1 WIFE @IM@",
    "0 @IF@ INDI",
    "1 FAMC @F2@",
    "0 @IM@ INDI",
    "1 FAMC @F3@",
    "0 @F2@ FAM",
    "1 HUSB @IPGF@",
    "1 WIFE @IPGM@",
    "0 @F3@ FAM",
    "1 HUSB @IMGF@",
    "1 WIFE @IMGM@",
    "0 @IPGF@ INDI",
    "0 @IPGM@ INDI",
    "0 @IMGF@ INDI",
    "0 @IMGM@ INDI",
]

# Cousins married: @ISHARED@ is grandfather down both the paternal and the
# maternal line, so he holds numbers 4 and 6.
COLLAPSED = [
    "0 @I1@ INDI",
    "1 FAMC @F1@",
    "0 @F1@ FAM",
    "1 HUSB @IF@",
    "1 WIFE @IM@",
    "0 @IF@ INDI",
    "1 FAMC @F2@",
    "0 @IM@ INDI",
    "1 FAMC @F3@",
    "0 @F2@ FAM",
    "1 HUSB @ISHARED@",
    "0 @F3@ FAM",
    "1 HUSB @ISHARED@",
    "0 @ISHARED@ INDI",
]


def root_of(document: GedcomDocument, xref: str = "@I1@") -> Individual:
    person = document.get(xref)
    assert isinstance(person, Individual)
    return person


def rows(document: GedcomDocument, **kwargs: object) -> list[tuple[int, int, int]]:
    """``(generation, known, possible)`` per row — the shape under test."""
    return [
        (row.generation, row.known, row.possible)
        for row in pedigree_completeness(root_of(document), **kwargs)  # type: ignore[arg-type]
    ]


@pytest.fixture
def full(build_document: BuildDocument) -> GedcomDocument:
    return build_document(FULL)


@pytest.fixture
def collapsed(build_document: BuildDocument) -> GedcomDocument:
    return build_document(COLLAPSED)


class TestCompleteness:
    def test_a_full_three_generations(self, full: GedcomDocument) -> None:
        assert rows(full) == [(0, 1, 1), (1, 2, 2), (2, 4, 4)]

    def test_every_ratio_is_one_when_nothing_is_missing(
        self, full: GedcomDocument
    ) -> None:
        assert [row.ratio for row in pedigree_completeness(root_of(full))] == [1.0, 1.0, 1.0]

    def test_a_missing_parent_halves_the_generation(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 FAMC @F1@", "0 @F1@ FAM", "1 HUSB @IF@", "0 @IF@ INDI"]
        )
        assert rows(doc) == [(0, 1, 1), (1, 1, 2)]
        assert pedigree_completeness(root_of(doc))[1].ratio == 0.5

    def test_the_denominator_is_two_to_the_generation_not_what_was_found(
        self, build_document: BuildDocument
    ) -> None:
        # One grandparent known out of four: the missing mother's parents
        # still count against the total, which is the whole point of the
        # measure.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @F1@ FAM",
                "1 HUSB @IF@",
                "0 @IF@ INDI",
                "1 FAMC @F2@",
                "0 @F2@ FAM",
                "1 HUSB @IGF@",
                "0 @IGF@ INDI",
            ]
        )
        assert rows(doc) == [(0, 1, 1), (1, 1, 2), (2, 1, 4)]

    def test_someone_with_no_recorded_parents(self, build_document: BuildDocument) -> None:
        assert rows(build_document(["0 @I1@ INDI"])) == [(0, 1, 1)]

    def test_generations_with_nobody_are_not_reported(
        self, build_document: BuildDocument
    ) -> None:
        # The table stops where the research does; it does not run on
        # printing zeroes for ever.
        doc = build_document(
            ["0 @I1@ INDI", "1 FAMC @F1@", "0 @F1@ FAM", "1 HUSB @IF@", "0 @IF@ INDI"]
        )
        assert [row.generation for row in pedigree_completeness(root_of(doc))] == [0, 1]

    def test_a_generation_limit_truncates_the_table(self, full: GedcomDocument) -> None:
        assert rows(full, generations=1) == [(0, 1, 1), (1, 2, 2)]

    def test_a_pedigree_filter_is_passed_through(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @FADOPT@",
                "2 PEDI adopted",
                "0 @FADOPT@ FAM",
                "1 HUSB @IADOPT@",
                "1 WIFE @IADOPTW@",
                "0 @IADOPT@ INDI",
                "0 @IADOPTW@ INDI",
            ]
        )
        assert rows(doc) == [(0, 1, 1), (1, 2, 2)]
        assert rows(doc, pedigree={"birth"}) == [(0, 1, 1)]

    def test_counting_slots_not_people(self, collapsed: GedcomDocument) -> None:
        # Two of generation 2's four slots are filled, by one man. The
        # completeness row says two, because two positions are accounted
        # for; `distinct` is where the folding shows.
        row = pedigree_completeness(root_of(collapsed))[2]
        assert (row.known, row.possible, row.distinct) == (2, 4, 1)

    def test_a_very_deep_chain_does_not_overflow(
        self, build_document: BuildDocument
    ) -> None:
        # 2**1200 has no float, so the ratio has to survive being a
        # ludicrously small number rather than raising.
        lines = []
        depth = 1200
        for index in range(depth):
            lines += [f"0 @I{index}@ INDI", f"1 FAMC @F{index}@"]
            lines += [f"0 @F{index}@ FAM", f"1 HUSB @I{index + 1}@"]
        lines += [f"0 @I{depth}@ INDI"]
        table = pedigree_completeness(root_of(build_document(lines), "@I0@"))
        assert len(table) == depth + 1
        assert table[-1].possible == 2**depth
        assert table[-1].ratio == 0.0


class TestCollapse:
    def test_a_pedigree_with_no_intermarriage_is_zero(self, full: GedcomDocument) -> None:
        result = pedigree_collapse(root_of(full))
        assert (result.slots, result.distinct) == (7, 7)
        assert result.index == 0.0
        assert result.repeated == []

    def test_a_shared_grandfather_shows_up(self, collapsed: GedcomDocument) -> None:
        result = pedigree_collapse(root_of(collapsed))
        # Numbers 1, 2, 3, 4, 6 are filled by four different people.
        assert (result.slots, result.distinct) == (5, 4)
        assert result.index == pytest.approx(0.2)

    def test_it_names_who_is_doubled_and_where(self, collapsed: GedcomDocument) -> None:
        ((person, numbers),) = pedigree_collapse(root_of(collapsed)).repeated
        assert person.xref_id == "@ISHARED@"
        assert numbers == [4, 6]

    def test_someone_filling_one_slot_is_not_repeated(
        self, collapsed: GedcomDocument
    ) -> None:
        result = pedigree_collapse(root_of(collapsed))
        assert [person.xref_id for person, _ in result.repeated] == ["@ISHARED@"]

    def test_a_lone_person_is_not_a_collapsed_pedigree(
        self, build_document: BuildDocument
    ) -> None:
        # One slot, one person: dividing must not be mistaken for folding.
        result = pedigree_collapse(root_of(build_document(["0 @I1@ INDI"])))
        assert (result.slots, result.distinct, result.index) == (1, 1, 0.0)

    def test_a_generation_limit_can_cut_the_collapse_out(
        self, collapsed: GedcomDocument
    ) -> None:
        # The doubling happens at generation 2; stopping at 1 hides it,
        # which is the honest answer for the pedigree actually examined.
        assert pedigree_collapse(root_of(collapsed), 1).index == 0.0

    def test_several_repeated_ancestors_come_out_by_first_number(
        self, build_document: BuildDocument
    ) -> None:
        # Both lines lead back to the same couple, so *two* people are
        # doubled: he holds 4 and 6, she holds 5 and 7. With only one
        # repeated ancestor the ordering claim cannot be checked at all.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @F1@ FAM",
                "1 HUSB @IF@",
                "1 WIFE @IM@",
                "0 @IF@ INDI",
                "1 FAMC @F2@",
                "0 @IM@ INDI",
                "1 FAMC @F3@",
                "0 @F2@ FAM",
                "1 HUSB @IGF@",
                "1 WIFE @IGM@",
                "0 @F3@ FAM",
                "1 HUSB @IGF@",
                "1 WIFE @IGM@",
                "0 @IGF@ INDI",
                "0 @IGM@ INDI",
            ]
        )
        result = pedigree_collapse(root_of(doc))
        assert [(person.xref_id, numbers) for person, numbers in result.repeated] == [
            ("@IGF@", [4, 6]),
            ("@IGM@", [5, 7]),
        ]
        assert (result.slots, result.distinct) == (7, 5)

    def test_collapse_across_two_different_generations(
        self, build_document: BuildDocument
    ) -> None:
        # @IX@ is both the father's father (4) and the mother's father's
        # father (12) — folding need not be symmetric.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @F1@ FAM",
                "1 HUSB @IF@",
                "1 WIFE @IM@",
                "0 @IF@ INDI",
                "1 FAMC @F2@",
                "0 @IM@ INDI",
                "1 FAMC @F3@",
                "0 @F2@ FAM",
                "1 HUSB @IX@",
                "0 @F3@ FAM",
                "1 HUSB @IMF@",
                "0 @IMF@ INDI",
                "1 FAMC @F4@",
                "0 @F4@ FAM",
                "1 HUSB @IX@",
                "0 @IX@ INDI",
            ]
        )
        ((person, numbers),) = pedigree_collapse(root_of(doc)).repeated
        assert (person.xref_id, numbers) == ("@IX@", [4, 12])
