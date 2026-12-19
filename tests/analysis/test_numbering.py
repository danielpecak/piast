"""Tests for piast.analysis.numbering: Ahnentafel (Sosa-Stradonitz) numbers."""

from __future__ import annotations

import pytest

from piast.analysis.numbering import ahnentafel
from piast.model.document import GedcomDocument
from tests.conftest import BuildDocument

THREE_GENERATIONS = [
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


def numbered(document: GedcomDocument, root_xref: str = "@I1@", **kwargs: object) -> dict[int, str]:
    """The numbering as ``number -> xref``, which is what tests care about."""
    root = document.get(root_xref)
    assert root is not None
    return {
        number: person.xref_id
        for number, person in ahnentafel(root, **kwargs).items()  # type: ignore[arg-type]
    }


@pytest.fixture
def three_generations(build_document: BuildDocument) -> GedcomDocument:
    return build_document(THREE_GENERATIONS)


class TestTheNumberingItself:
    def test_the_proband_is_one(self, three_generations: GedcomDocument) -> None:
        assert numbered(three_generations)[1] == "@I1@"

    def test_father_is_twice_the_child_mother_one_more(
        self, three_generations: GedcomDocument
    ) -> None:
        table = numbered(three_generations)
        assert (table[2], table[3]) == ("@IF@", "@IM@")

    def test_grandparents_fill_four_through_seven(
        self, three_generations: GedcomDocument
    ) -> None:
        table = numbered(three_generations)
        assert [table[n] for n in (4, 5, 6, 7)] == ["@IPGF@", "@IPGM@", "@IMGF@", "@IMGM@"]

    def test_the_whole_table_is_returned_at_once(
        self, three_generations: GedcomDocument
    ) -> None:
        # The point of the function: one walk, every number, no repeated
        # traversal per person asked about.
        assert sorted(numbered(three_generations)) == [1, 2, 3, 4, 5, 6, 7]

    def test_numbers_come_out_in_increasing_order(
        self, three_generations: GedcomDocument
    ) -> None:
        # Callers write this straight to a CSV; the order is the report.
        assert list(numbered(three_generations)) == [1, 2, 3, 4, 5, 6, 7]

    def test_a_person_with_no_parents_is_a_table_of_one(
        self, build_document: BuildDocument
    ) -> None:
        assert numbered(build_document(["0 @I1@ INDI", "0 @I2@ INDI"])) == {1: "@I1@"}

    def test_only_ancestors_are_numbered_never_collaterals(
        self, build_document: BuildDocument
    ) -> None:
        # The scheme has a slot for a father and a mother and nothing
        # else: a sibling, an uncle and a cousin cannot be numbered at
        # all. This is the property that decides what the function is for.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @F1@ FAM",
                "1 HUSB @IF@",
                "1 CHIL @I1@",
                "1 CHIL @ISIB@",
                "0 @IF@ INDI",
                "1 FAMC @F2@",
                "0 @F2@ FAM",
                "1 HUSB @IGF@",
                "1 CHIL @IF@",
                "1 CHIL @IUNCLE@",
                "0 @ISIB@ INDI",
                "1 FAMC @F1@",
                "0 @IUNCLE@ INDI",
                "1 FAMC @F2@",
                "0 @IGF@ INDI",
            ]
        )
        table = numbered(doc)
        assert set(table.values()) == {"@I1@", "@IF@", "@IGF@"}
        assert "@ISIB@" not in table.values()
        assert "@IUNCLE@" not in table.values()


class TestEmptyAndPartialSlots:
    def test_a_missing_mother_leaves_her_number_unused(
        self, build_document: BuildDocument
    ) -> None:
        # Slot 3 stays empty rather than sliding someone else into it.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @F1@ FAM",
                "1 HUSB @IF@",
                "0 @IF@ INDI",
                "0 @IX@ INDI",
            ]
        )
        table = numbered(doc)
        assert table == {1: "@I1@", 2: "@IF@"}

    def test_a_gap_does_not_renumber_the_generation_above(
        self, build_document: BuildDocument
    ) -> None:
        # Mother unknown, but her parents are not reachable either; the
        # father's parents must still be 4 and 5, not 2 and 3.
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
                "1 WIFE @IGM@",
                "0 @IGF@ INDI",
                "0 @IGM@ INDI",
            ]
        )
        assert numbered(doc) == {1: "@I1@", 2: "@IF@", 4: "@IGF@", 5: "@IGM@"}


class TestGenerationLimit:
    def test_zero_generations_is_the_proband_alone(
        self, three_generations: GedcomDocument
    ) -> None:
        assert numbered(three_generations, generations=0) == {1: "@I1@"}

    def test_one_generation_stops_at_the_parents(
        self, three_generations: GedcomDocument
    ) -> None:
        assert sorted(numbered(three_generations, generations=1)) == [1, 2, 3]

    def test_a_limit_beyond_the_data_is_harmless(
        self, three_generations: GedcomDocument
    ) -> None:
        assert numbered(three_generations, generations=99) == numbered(three_generations)


class TestPedigreeFilter:
    ADOPTED = [
        "0 @I1@ INDI",
        "1 FAMC @FADOPT@",
        "2 PEDI adopted",
        "1 FAMC @FBIRTH@",
        "0 @FADOPT@ FAM",
        "1 HUSB @IADOPT@",
        "0 @FBIRTH@ FAM",
        "1 HUSB @IBIRTH@",
        "0 @IADOPT@ INDI",
        "0 @IBIRTH@ INDI",
    ]

    def test_without_a_filter_the_first_link_wins(
        self, build_document: BuildDocument
    ) -> None:
        # A number has room for one father, so one FAMC has to be chosen;
        # absent any instruction it is the first, as everywhere else in
        # the model.
        assert numbered(build_document(self.ADOPTED))[2] == "@IADOPT@"

    def test_a_birth_filter_skips_to_the_biological_family(
        self, build_document: BuildDocument
    ) -> None:
        # Not "the first link, rejected if adoptive" but "the first link
        # that qualifies" — otherwise a file listing the adoptive family
        # first would lose the blood line entirely.
        table = numbered(build_document(self.ADOPTED), pedigree={"birth"})
        assert table[2] == "@IBIRTH@"

    def test_an_empty_filter_admits_nobody(self, build_document: BuildDocument) -> None:
        assert numbered(build_document(self.ADOPTED), pedigree=set()) == {1: "@I1@"}


class TestPedigreeCollapse:
    COLLAPSE = [
        # @ISHARED@ is a grandparent down both lines: father's father and
        # mother's father. Cousins marrying is why the scheme exists.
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

    def test_a_shared_ancestor_occupies_every_number_he_earns(
        self, build_document: BuildDocument
    ) -> None:
        # He really is both number 4 and number 6. Collapsing him onto
        # one of them would hide the intermarriage, which is the single
        # most interesting thing such a table can show.
        table = numbered(build_document(self.COLLAPSE))
        assert table[4] == "@ISHARED@"
        assert table[6] == "@ISHARED@"

    def test_the_table_can_hold_fewer_people_than_numbers(
        self, build_document: BuildDocument
    ) -> None:
        table = ahnentafel(_root(build_document(self.COLLAPSE)))
        assert len(table) == 5
        assert len({person.xref_id for person in table.values()}) == 4


class TestCorruptData:
    def test_someone_recorded_as_their_own_ancestor_terminates(
        self, build_document: BuildDocument
    ) -> None:
        # Without a guard this walks forever, doubling the number each
        # time round the loop.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @I2@ INDI",
                "1 FAMC @F2@",
                "0 @F1@ FAM",
                "1 HUSB @I2@",
                "0 @F2@ FAM",
                "1 HUSB @I1@",
            ]
        )
        table = numbered(doc)
        assert table == {1: "@I1@", 2: "@I2@"}

    def test_a_family_pointing_at_no_one_is_survivable(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "1 FAMC @F1@", "0 @F1@ FAM"])
        assert numbered(doc) == {1: "@I1@"}

    def test_a_dangling_famc_is_survivable(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 FAMC @FGONE@"])
        assert numbered(doc) == {1: "@I1@"}


class TestAgainstTheSampleTree:
    def test_the_proband_of_the_shared_fixture(self, sample_tree: GedcomDocument) -> None:
        # @I1@ has a birth family (@F1@) listed before the adoptive one,
        # so the unfiltered numbering follows the blood line anyway.
        table = numbered(sample_tree)
        assert table[1] == "@I1@"
        assert (table[2], table[3]) == ("@I2@", "@I3@")
        assert (table[4], table[5]) == ("@I4@", "@I5@")

    def test_the_adoptive_father_appears_only_when_asked_for(
        self, sample_tree: GedcomDocument
    ) -> None:
        blood = numbered(sample_tree, pedigree={"birth"})
        adoptive = numbered(sample_tree, pedigree={"adopted"})
        assert "@I11@" not in blood.values()
        assert adoptive[2] == "@I11@"


def _root(document: GedcomDocument, xref: str = "@I1@"):  # type: ignore[no-untyped-def]
    root = document.get(xref)
    assert root is not None
    return root
