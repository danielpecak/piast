"""Tests for piast.model.individual.Individual."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from piast.model.document import GedcomDocument
from piast.model.family import Family

BuildDocument = Callable[[list[str]], GedcomDocument]


class TestXrefId:
    def test_returns_the_records_xref(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NAME John /Doe/"])
        assert doc.individuals[0].xref_id == "@I1@"


class TestName:
    def test_returns_name_with_value(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NAME John /Doe/"])
        name = doc.individuals[0].name
        assert name is not None
        assert name.value == "John /Doe/"

    def test_none_when_name_absent(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 SEX M"])
        assert doc.individuals[0].name is None

    def test_first_name_wins_when_multiple_present(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NAME John /Doe/", "1 NAME Jack /Doe/"])
        name = doc.individuals[0].name
        assert name is not None
        assert name.value == "John /Doe/"

    def test_exposes_prefix_and_suffix_pieces(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 NAME Joseph /Allen/", "2 NPFX Lt. Cmndr.", "2 NSFX Jr."]
        )
        name = doc.individuals[0].name
        assert name is not None
        assert name.prefix == "Lt. Cmndr."
        assert name.suffix == "Jr."

    def test_prefix_and_suffix_none_when_absent(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NAME John /Doe/"])
        name = doc.individuals[0].name
        assert name is not None
        assert name.prefix is None
        assert name.suffix is None


class TestNames:
    def test_returns_every_name_record_in_order(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 NAME Jan /Odonic/",
                "1 NAME Janek /Odonic/",
            ]
        )
        assert [n.value for n in doc.individuals[0].names] == ["Jan /Odonic/", "Janek /Odonic/"]

    def test_empty_when_no_name(self, build_document: BuildDocument) -> None:
        assert build_document(["0 @I1@ INDI"]).individuals[0].names == []

    def test_first_of_names_is_what_name_returns(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NAME Jan /Odonic/", "1 NAME Janek /Odonic/"])
        person = doc.individuals[0]
        assert person.name is not None
        assert person.names[0].value == person.name.value

    def test_name_pieces_stay_reachable(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NAME Jan /Odonic/", "2 NSFX Jr."])
        assert doc.individuals[0].names[0].suffix == "Jr."


class TestReprAndSummary:
    def test_repr_identifies_the_record(self, build_document: BuildDocument) -> None:
        # The default object repr is useless in a test failure or a
        # debugger, which is where these objects mostly get printed.
        doc = build_document(["0 @I1@ INDI", "1 NAME Jan /Odonic/"])
        text = repr(doc.individuals[0])
        assert "Individual" in text
        assert "@I1@" in text
        assert "Jan /Odonic/" in text

    def test_repr_without_a_name(self, build_document: BuildDocument) -> None:
        assert "@I1@" in repr(build_document(["0 @I1@ INDI"]).individuals[0])

    def test_summary_carries_name_xref_and_birth(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 NAME Jan /Odonic/", "1 BIRT", "2 DATE 11 JUL 1990"]
        )
        assert doc.individuals[0].summary() == "Jan /Odonic/ [@I1@, b. 1990-07-11]"

    def test_summary_uses_the_given_date_format(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 NAME Jan /Odonic/", "1 BIRT", "2 DATE 11 JUL 1990"]
        )
        summary = doc.individuals[0].summary(date_format="{day:02d}.{month:02d}.{year:04d}")
        assert summary == "Jan /Odonic/ [@I1@, b. 11.07.1990]"

    def test_summary_keeps_a_partial_birth_date_as_written(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NAME Jan /Odonic/", "1 BIRT", "2 DATE ABT 1900"])
        assert doc.individuals[0].summary() == "Jan /Odonic/ [@I1@, b. ABT 1900]"

    def test_summary_without_a_birth_date(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NAME Jan /Odonic/"])
        assert doc.individuals[0].summary() == "Jan /Odonic/ [@I1@, b. ?]"

    def test_summary_without_a_name(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 BIRT", "2 DATE 1900"])
        assert doc.individuals[0].summary() == "? [@I1@, b. 1900]"


class TestSex:
    def test_returns_raw_sex_value(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 SEX F"])
        assert doc.individuals[0].sex == "F"

    def test_none_when_sex_absent(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI"])
        assert doc.individuals[0].sex is None


class TestBirth:
    def test_returns_event_with_date_and_place(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 BIRT", "2 DATE 1 JAN 1900", "2 PLAC Warsaw, Poland"]
        )
        birth = doc.individuals[0].birth
        assert birth is not None
        assert birth.date == "1 JAN 1900"
        assert birth.place == "Warsaw, Poland"

    def test_none_when_birt_absent(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI"])
        assert doc.individuals[0].birth is None

    def test_first_birt_wins_when_multiple_conflicting_records(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "1 BIRT", "2 DATE 1900", "1 BIRT", "2 DATE 1901"])
        birth = doc.individuals[0].birth
        assert birth is not None
        assert birth.date == "1900"

    def test_bare_birt_with_no_date_or_place(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 BIRT"])
        birth = doc.individuals[0].birth
        assert birth is not None
        assert birth.date is None
        assert birth.place is None


class TestDeath:
    def test_returns_event_with_date(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 DEAT", "2 DATE 15 MAR 1970"])
        death = doc.individuals[0].death
        assert death is not None
        assert death.date == "15 MAR 1970"

    def test_none_when_deat_absent(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI"])
        assert doc.individuals[0].death is None


class TestFamiliesAsSpouse:
    def test_resolves_single_fams_pointer(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 FAMS @F1@", "0 @F1@ FAM", "1 HUSB @I1@"])
        families = doc.individuals[0].families_as_spouse
        assert len(families) == 1
        assert isinstance(families[0], Family)
        assert families[0].xref_id == "@F1@"

    def test_empty_list_when_no_fams(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI"])
        assert doc.individuals[0].families_as_spouse == []

    def test_multiple_fams_preserve_order(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 FAMS @F1@", "1 FAMS @F2@", "0 @F1@ FAM", "0 @F2@ FAM"]
        )
        xrefs = [f.xref_id for f in doc.individuals[0].families_as_spouse]
        assert xrefs == ["@F1@", "@F2@"]

    def test_dangling_pointer_is_excluded(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 FAMS @F99@"])
        assert doc.individuals[0].families_as_spouse == []

    def test_pointer_to_wrong_record_type_is_excluded(
        self, build_document: BuildDocument
    ) -> None:
        # Corrupted data: FAMS accidentally points at an INDI xref instead of
        # a FAM xref. Treated the same as a dangling pointer rather than
        # surfaced as a type confusion to the caller.
        doc = build_document(["0 @I1@ INDI", "1 FAMS @I1@"])
        assert doc.individuals[0].families_as_spouse == []

    def test_fams_line_with_no_value_is_excluded(self, build_document: BuildDocument) -> None:
        # Malformed: a bare "1 FAMS" pointer with no xref value must be
        # skipped, not resolved to an arbitrary record.
        doc = build_document(["0 @I1@ INDI", "1 FAMS", "1 FAMS @F1@", "0 @F1@ FAM"])
        assert [f.xref_id for f in doc.individuals[0].families_as_spouse] == ["@F1@"]


class TestFamiliesAsChild:
    def test_resolves_single_famc_pointer(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 FAMC @F1@", "0 @F1@ FAM", "1 CHIL @I1@"])
        families = doc.individuals[0].families_as_child
        assert len(families) == 1
        assert families[0].xref_id == "@F1@"

    def test_empty_list_when_no_famc(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI"])
        assert doc.individuals[0].families_as_child == []

    def test_multiple_famc_preserves_order_birth_then_adoptive(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 FAMC @F1@", "1 FAMC @F2@", "0 @F1@ FAM", "0 @F2@ FAM"]
        )
        xrefs = [f.xref_id for f in doc.individuals[0].families_as_child]
        assert xrefs == ["@F1@", "@F2@"]

    def test_dangling_pointer_is_excluded(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 FAMC @F99@"])
        assert doc.individuals[0].families_as_child == []

    def test_pointer_to_wrong_record_type_is_excluded(
        self, build_document: BuildDocument
    ) -> None:
        # Corrupted data: FAMC points at an INDI xref instead of a FAM xref.
        doc = build_document(["0 @I1@ INDI", "1 FAMC @I1@"])
        assert doc.individuals[0].families_as_child == []

    def test_famc_line_with_no_value_is_excluded(self, build_document: BuildDocument) -> None:
        # Malformed: a bare "1 FAMC" pointer with no xref value must be skipped.
        doc = build_document(["0 @I1@ INDI", "1 FAMC", "1 FAMC @F1@", "0 @F1@ FAM"])
        assert [f.xref_id for f in doc.individuals[0].families_as_child] == ["@F1@"]


class TestAncestors:
    def test_no_famc_returns_empty_list(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI"])
        assert doc.get("@I1@").ancestors() == []

    def test_returns_direct_parents(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @F1@ FAM",
                "1 HUSB @IF@",
                "1 WIFE @IM@",
                "0 @IF@ INDI",
                "0 @IM@ INDI",
            ]
        )
        xrefs = [p.xref_id for p in doc.get("@I1@").ancestors()]
        assert xrefs == ["@IF@", "@IM@"]

    def test_only_present_parent_is_included(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 FAMC @F1@", "0 @F1@ FAM", "1 HUSB @IF@", "0 @IF@ INDI"]
        )
        xrefs = [p.xref_id for p in doc.get("@I1@").ancestors()]
        assert xrefs == ["@IF@"]

    def test_multiple_generations_returned_in_bfs_order(
        self, build_document: BuildDocument
    ) -> None:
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
                "0 @F2@ FAM",
                "1 HUSB @IGF@",
                "1 WIFE @IGM@",
                "0 @IGF@ INDI",
                "0 @IGM@ INDI",
            ]
        )
        xrefs = [p.xref_id for p in doc.get("@I1@").ancestors()]
        assert xrefs == ["@IF@", "@IM@", "@IGF@", "@IGM@"]

    def test_generations_limit_excludes_deeper_ancestors(
        self, build_document: BuildDocument
    ) -> None:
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
        xrefs = [p.xref_id for p in doc.get("@I1@").ancestors(generations=1)]
        assert xrefs == ["@IF@"]

    def test_generations_zero_returns_empty_list(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 FAMC @F1@", "0 @F1@ FAM", "1 HUSB @IF@", "0 @IF@ INDI"]
        )
        assert doc.get("@I1@").ancestors(generations=0) == []

    def test_generations_none_is_unlimited(self, build_document: BuildDocument) -> None:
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
        xrefs = [p.xref_id for p in doc.get("@I1@").ancestors(generations=None)]
        assert xrefs == ["@IF@", "@IGF@"]

    def test_negative_generations_raises_value_error(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI"])
        with pytest.raises(ValueError):
            doc.get("@I1@").ancestors(generations=-1)

    def test_pedigree_collapse_ancestor_listed_once(self, build_document: BuildDocument) -> None:
        # First-cousin marriage: father and mother share a grandparent
        # (@ISHARED@), reachable through both lineages.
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
                "1 HUSB @ISHARED@",
                "0 @F3@ FAM",
                "1 HUSB @ISHARED@",
                "0 @ISHARED@ INDI",
            ]
        )
        xrefs = [p.xref_id for p in doc.get("@I1@").ancestors()]
        # The shared ancestor appears exactly once (dedup), and no other
        # ancestor is dropped in the process: parents first, then the single
        # shared grandparent.
        assert xrefs.count("@ISHARED@") == 1
        assert sorted(xrefs) == ["@IF@", "@IM@", "@ISHARED@"]

    def test_multiple_famc_includes_both_families_ancestors(
        self, build_document: BuildDocument
    ) -> None:
        # Spec permits more than one FAMC (e.g. birth family + adoptive
        # family); ancestors() must walk both, not just the first.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "1 FAMC @F2@",
                "0 @F1@ FAM",
                "1 HUSB @IBIRTH@",
                "0 @F2@ FAM",
                "1 HUSB @IADOPT@",
                "0 @IBIRTH@ INDI",
                "0 @IADOPT@ INDI",
            ]
        )
        xrefs = {p.xref_id for p in doc.get("@I1@").ancestors()}
        assert xrefs == {"@IBIRTH@", "@IADOPT@"}

    def test_cyclic_family_data_does_not_infinite_loop(
        self, build_document: BuildDocument
    ) -> None:
        # Corrupt data: @I1@ is recorded as its own ancestor. ancestors()
        # must terminate and must not report @I1@ as its own ancestor.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @F1@ FAM",
                "1 HUSB @I1@",
            ]
        )
        assert doc.get("@I1@").ancestors() == []


class TestDescendants:
    def test_no_fams_returns_empty_list(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI"])
        assert doc.get("@I1@").descendants() == []

    def test_returns_direct_children(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMS @F1@",
                "0 @F1@ FAM",
                "1 CHIL @IC1@",
                "1 CHIL @IC2@",
                "0 @IC1@ INDI",
                "0 @IC2@ INDI",
            ]
        )
        xrefs = [c.xref_id for c in doc.get("@I1@").descendants()]
        assert xrefs == ["@IC1@", "@IC2@"]

    def test_multiple_generations_returned_in_bfs_order(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMS @F1@",
                "0 @F1@ FAM",
                "1 CHIL @IC@",
                "0 @IC@ INDI",
                "1 FAMS @F2@",
                "0 @F2@ FAM",
                "1 CHIL @IGC@",
                "0 @IGC@ INDI",
            ]
        )
        xrefs = [c.xref_id for c in doc.get("@I1@").descendants()]
        assert xrefs == ["@IC@", "@IGC@"]

    def test_generations_limit_excludes_deeper_descendants(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMS @F1@",
                "0 @F1@ FAM",
                "1 CHIL @IC@",
                "0 @IC@ INDI",
                "1 FAMS @F2@",
                "0 @F2@ FAM",
                "1 CHIL @IGC@",
                "0 @IGC@ INDI",
            ]
        )
        xrefs = [c.xref_id for c in doc.get("@I1@").descendants(generations=1)]
        assert xrefs == ["@IC@"]

    def test_generations_zero_returns_empty_list(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 FAMS @F1@", "0 @F1@ FAM", "1 CHIL @IC@", "0 @IC@ INDI"]
        )
        assert doc.get("@I1@").descendants(generations=0) == []

    def test_negative_generations_raises_value_error(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI"])
        with pytest.raises(ValueError):
            doc.get("@I1@").descendants(generations=-1)

    def test_multiple_fams_includes_children_from_all_families(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMS @F1@",
                "1 FAMS @F2@",
                "0 @F1@ FAM",
                "1 CHIL @IC1@",
                "0 @F2@ FAM",
                "1 CHIL @IC2@",
                "0 @IC1@ INDI",
                "0 @IC2@ INDI",
            ]
        )
        xrefs = {c.xref_id for c in doc.get("@I1@").descendants()}
        assert xrefs == {"@IC1@", "@IC2@"}

    def test_duplicate_child_record_across_families_listed_once(
        self, build_document: BuildDocument
    ) -> None:
        # Data-entry duplication: the same child recorded under two FAM
        # records for the same spouse. Must not appear twice.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMS @F1@",
                "1 FAMS @F2@",
                "0 @F1@ FAM",
                "1 CHIL @IC@",
                "0 @F2@ FAM",
                "1 CHIL @IC@",
                "0 @IC@ INDI",
            ]
        )
        xrefs = [c.xref_id for c in doc.get("@I1@").descendants()]
        assert xrefs == ["@IC@"]

    def test_cyclic_family_data_does_not_infinite_loop(
        self, build_document: BuildDocument
    ) -> None:
        # Corrupt data: @I1@ -> child @I2@ -> (via a second family) child
        # @I1@, i.e. a cycle. descendants() must terminate and must not
        # report @I1@ as its own descendant.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMS @F1@",
                "0 @F1@ FAM",
                "1 HUSB @I1@",
                "1 CHIL @I2@",
                "0 @I2@ INDI",
                "1 FAMS @F2@",
                "0 @F2@ FAM",
                "1 HUSB @I2@",
                "1 CHIL @I1@",
            ]
        )
        xrefs = [c.xref_id for c in doc.get("@I1@").descendants()]
        assert xrefs == ["@I2@"]


class TestPedigreeFilteredTraversal:
    """``pedigree=`` restricts both walks to chosen ``PEDI`` link types.

    The filter belongs here rather than in a separate walker: these two
    methods are the library's only graph choke point, and a pedigree-only
    copy of the BFS elsewhere would be a second one.
    """

    @pytest.fixture
    def adopted_and_birth_lines(self, build_document: BuildDocument) -> GedcomDocument:
        # @I1@ has two FAMC: birth family @F1@ (no PEDI, so "birth" by
        # spec default) and adoptive family @F2@ (PEDI adopted).
        return build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "1 FAMC @F2@",
                "2 PEDI adopted",
                "0 @F1@ FAM",
                "1 HUSB @IBIRTH@",
                "1 CHIL @I1@",
                "0 @F2@ FAM",
                "1 HUSB @IADOPT@",
                "1 CHIL @I1@",
                "0 @IBIRTH@ INDI",
                "1 FAMS @F1@",
                "0 @IADOPT@ INDI",
                "1 FAMS @F2@",
            ]
        )

    def test_ancestors_default_follows_every_pedigree(
        self, adopted_and_birth_lines: GedcomDocument
    ) -> None:
        xrefs = {p.xref_id for p in adopted_and_birth_lines.get("@I1@").ancestors()}
        assert xrefs == {"@IBIRTH@", "@IADOPT@"}

    def test_ancestors_birth_only_drops_the_adoptive_line(
        self, adopted_and_birth_lines: GedcomDocument
    ) -> None:
        person = adopted_and_birth_lines.get("@I1@")
        xrefs = [p.xref_id for p in person.ancestors(pedigree={"birth"})]
        assert xrefs == ["@IBIRTH@"]

    def test_ancestors_adopted_only_drops_the_birth_line(
        self, adopted_and_birth_lines: GedcomDocument
    ) -> None:
        person = adopted_and_birth_lines.get("@I1@")
        xrefs = [p.xref_id for p in person.ancestors(pedigree={"adopted"})]
        assert xrefs == ["@IADOPT@"]

    def test_descendants_birth_only_drops_the_adopted_child(
        self, adopted_and_birth_lines: GedcomDocument
    ) -> None:
        # The mirror walk consults the *child's* PEDI for the family it
        # is being reached through: @I1@ is @IADOPT@'s adopted child.
        adoptive_father = adopted_and_birth_lines.get("@IADOPT@")
        assert adoptive_father.descendants(pedigree={"birth"}) == []
        assert [c.xref_id for c in adoptive_father.descendants()] == ["@I1@"]

    def test_descendants_pedigree_is_per_family_not_per_person(
        self, adopted_and_birth_lines: GedcomDocument
    ) -> None:
        # The same child is "birth" in @F1@ and "adopted" in @F2@; the
        # birth father must still see them.
        birth_father = adopted_and_birth_lines.get("@IBIRTH@")
        xrefs = [c.xref_id for c in birth_father.descendants(pedigree={"birth"})]
        assert xrefs == ["@I1@"]

    def test_missing_pedi_counts_as_birth(self, build_document: BuildDocument) -> None:
        # GEDCOM 5.5.5: absent PEDIGREE_LINKAGE_TYPE means official
        # parentage, so a birth-only filter must keep this link.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @F1@ FAM",
                "1 HUSB @I2@",
                "1 CHIL @I1@",
                "0 @I2@ INDI",
                "1 FAMS @F1@",
            ]
        )
        assert [p.xref_id for p in doc.get("@I1@").ancestors(pedigree={"birth"})] == ["@I2@"]
        assert [c.xref_id for c in doc.get("@I2@").descendants(pedigree={"birth"})] == ["@I1@"]

    def test_pedi_value_is_matched_case_insensitively(
        self, build_document: BuildDocument
    ) -> None:
        # Exporters disagree on capitalization; the spec's own vocabulary
        # is lowercase.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "2 PEDI Adopted",
                "0 @F1@ FAM",
                "1 HUSB @I2@",
                "0 @I2@ INDI",
            ]
        )
        assert [p.xref_id for p in doc.get("@I1@").ancestors(pedigree={"adopted"})] == ["@I2@"]

    def test_filter_applies_at_every_generation(
        self, build_document: BuildDocument
    ) -> None:
        # Birth parent, but that parent was adopted: a birth-only walk
        # must stop at the parent instead of continuing upward.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @F1@ FAM",
                "1 HUSB @I2@",
                "1 CHIL @I1@",
                "0 @I2@ INDI",
                "1 FAMS @F1@",
                "1 FAMC @F2@",
                "2 PEDI adopted",
                "0 @F2@ FAM",
                "1 HUSB @I3@",
                "1 CHIL @I2@",
                "0 @I3@ INDI",
                "1 FAMS @F2@",
            ]
        )
        person = doc.get("@I1@")
        assert [p.xref_id for p in person.ancestors()] == ["@I2@", "@I3@"]
        assert [p.xref_id for p in person.ancestors(pedigree={"birth"})] == ["@I2@"]

    def test_several_accepted_types(self, adopted_and_birth_lines: GedcomDocument) -> None:
        person = adopted_and_birth_lines.get("@I1@")
        xrefs = {p.xref_id for p in person.ancestors(pedigree={"birth", "adopted"})}
        assert xrefs == {"@IBIRTH@", "@IADOPT@"}

    def test_empty_collection_accepts_nothing(
        self, adopted_and_birth_lines: GedcomDocument
    ) -> None:
        # An empty allow-list is not the same as no allow-list; a caller
        # passing an accidentally-empty set should see it, not get the
        # full walk back.
        assert adopted_and_birth_lines.get("@I1@").ancestors(pedigree=frozenset()) == []

    def test_combines_with_the_generations_limit(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @F1@ FAM",
                "1 HUSB @I2@",
                "0 @I2@ INDI",
                "1 FAMS @F1@",
                "1 FAMC @F2@",
                "0 @F2@ FAM",
                "1 HUSB @I3@",
                "0 @I3@ INDI",
                "1 FAMS @F2@",
            ]
        )
        person = doc.get("@I1@")
        assert [p.xref_id for p in person.ancestors(pedigree={"birth"})] == ["@I2@", "@I3@"]
        assert [p.xref_id for p in person.ancestors(1, pedigree={"birth"})] == ["@I2@"]

    def test_pedigree_is_keyword_only(self, adopted_and_birth_lines: GedcomDocument) -> None:
        # Guards the signature: a positional second argument would be a
        # silent no-op for anyone passing generations the old way.
        with pytest.raises(TypeError):
            adopted_and_birth_lines.get("@I1@").ancestors(1, {"birth"})  # type: ignore[misc]


class TestPedigree:
    def test_returns_explicit_pedi_value(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 FAMC @F1@", "2 PEDI adopted", "0 @F1@ FAM"])
        individual = doc.get("@I1@")
        family = doc.get("@F1@")
        assert individual.pedigree(family) == "adopted"

    def test_foster_pedigree_value(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 FAMC @F1@", "2 PEDI foster", "0 @F1@ FAM"])
        individual = doc.get("@I1@")
        family = doc.get("@F1@")
        assert individual.pedigree(family) == "foster"

    def test_defaults_to_birth_when_pedi_absent(self, build_document: BuildDocument) -> None:
        # Per GEDCOM 5.5.5: "When PEDIGREE_LINKAGE_TYPE is absent, official
        # parentage (birth) is assumed."
        doc = build_document(["0 @I1@ INDI", "1 FAMC @F1@", "0 @F1@ FAM"])
        individual = doc.get("@I1@")
        family = doc.get("@F1@")
        assert individual.pedigree(family) == "birth"

    def test_none_when_family_is_not_a_famc_of_this_individual(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "0 @F1@ FAM"])
        individual = doc.get("@I1@")
        family = doc.get("@F1@")
        assert individual.pedigree(family) is None

    def test_distinguishes_pedigree_across_multiple_famc(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "2 PEDI birth",
                "1 FAMC @F2@",
                "2 PEDI adopted",
                "0 @F1@ FAM",
                "0 @F2@ FAM",
            ]
        )
        individual = doc.get("@I1@")
        assert individual.pedigree(doc.get("@F1@")) == "birth"
        assert individual.pedigree(doc.get("@F2@")) == "adopted"


class TestAnonymize:
    @pytest.fixture
    def documented_person(self, build_document: BuildDocument) -> GedcomDocument:
        return build_document(
            [
                "0 @I1@ INDI",
                "1 NAME Jan /Odonic/",
                "2 GIVN Jan",
                "2 SURN Odonic",
                "1 SEX M",
                "1 BIRT",
                "2 DATE 1 JAN 1950",
                "2 PLAC Krakow, Poland",
                "1 RESI",
                "2 PLAC Warsaw, Poland",
                "1 NOTE Suffers from a heart condition",
                "1 SOUR @S1@",
                "1 OBJE @O1@",
                "1 _CUSTOM anything at all",
                "1 FAMC @F1@",
                "2 PEDI adopted",
                "1 FAMS @F2@",
                "2 NOTE Marriage in trouble",
                "0 @F1@ FAM",
                "1 CHIL @I1@",
                "0 @F2@ FAM",
                "1 HUSB @I1@",
            ]
        )

    def test_name_is_replaced_with_the_placeholder(
        self, documented_person: GedcomDocument
    ) -> None:
        person = documented_person.get("@I1@")
        person.anonymize()
        assert person.name.value == "Living"

    def test_custom_placeholder(self, documented_person: GedcomDocument) -> None:
        person = documented_person.get("@I1@")
        person.anonymize(placeholder="Zyjacy /Zyjacy/")
        assert person.name.value == "Zyjacy /Zyjacy/"

    def test_name_pieces_are_dropped(self, documented_person: GedcomDocument) -> None:
        # GIVN/SURN would give the whole name back.
        person = documented_person.get("@I1@")
        person.anonymize()
        assert person.name.raw_node.children == []

    def test_every_name_variant_is_replaced(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 NAME Jan /Odonic/", "1 NAME Janek /Odonic/"]
        )
        person = doc.get("@I1@")
        person.anonymize()
        values = [n.value for n in person.raw_node.children_by_tag("NAME")]
        assert values == ["Living", "Living"]

    def test_no_name_line_is_not_invented(self, build_document: BuildDocument) -> None:
        # Adding one would state something the file never said.
        doc = build_document(["0 @I1@ INDI", "1 SEX F"])
        person = doc.get("@I1@")
        person.anonymize()
        assert person.name is None

    def test_events_and_their_details_are_gone(
        self, documented_person: GedcomDocument
    ) -> None:
        person = documented_person.get("@I1@")
        person.anonymize()
        assert person.birth is None
        assert person.raw_node.children_by_tag("RESI") == []

    def test_notes_sources_and_media_are_gone(
        self, documented_person: GedcomDocument
    ) -> None:
        person = documented_person.get("@I1@")
        person.anonymize()
        assert person.notes == []
        assert person.raw_node.children_by_tag("SOUR") == []
        assert person.raw_node.children_by_tag("OBJE") == []

    def test_unknown_and_custom_tags_are_gone(
        self, documented_person: GedcomDocument
    ) -> None:
        # An allow-list, not a block-list: a tag nobody anticipated must
        # not survive by default.
        person = documented_person.get("@I1@")
        person.anonymize()
        assert person.raw_node.children_by_tag("_CUSTOM") == []

    def test_sex_is_kept(self, documented_person: GedcomDocument) -> None:
        person = documented_person.get("@I1@")
        person.anonymize()
        assert person.sex == "M"

    def test_family_links_are_kept(self, documented_person: GedcomDocument) -> None:
        # The point of anonymizing rather than deleting: the shape of the
        # tree survives.
        person = documented_person.get("@I1@")
        person.anonymize()
        assert [f.xref_id for f in person.families_as_child] == ["@F1@"]
        assert [f.xref_id for f in person.families_as_spouse] == ["@F2@"]

    def test_pedigree_of_a_kept_link_survives(
        self, documented_person: GedcomDocument
    ) -> None:
        # Dropping PEDI would not hide the adoption, it would assert the
        # opposite: absent PEDI means "birth" per spec.
        person = documented_person.get("@I1@")
        person.anonymize()
        assert person.pedigree(person.families_as_child[0]) == "adopted"

    def test_notes_under_a_kept_link_are_dropped(
        self, documented_person: GedcomDocument
    ) -> None:
        person = documented_person.get("@I1@")
        person.anonymize()
        fams = person.raw_node.children_by_tag("FAMS")[0]
        assert fams.children == []

    def test_xref_is_kept_so_pointers_still_resolve(
        self, documented_person: GedcomDocument
    ) -> None:
        person = documented_person.get("@I1@")
        person.anonymize()
        assert person.xref_id == "@I1@"
        assert documented_person.get("@I1@") is person
        assert documented_person.get("@F1@").children[0] is person

    def test_running_twice_changes_nothing_further(
        self, documented_person: GedcomDocument
    ) -> None:
        person = documented_person.get("@I1@")
        person.anonymize()
        first = [(c.tag, c.value) for c in person.raw_node.children]
        person.anonymize()
        assert [(c.tag, c.value) for c in person.raw_node.children] == first


class TestNotes:
    def test_resolves_pointer_to_top_level_note(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NOTE @N1@", "0 @N1@ NOTE Some remark"])
        notes = doc.get("@I1@").notes
        assert len(notes) == 1
        assert notes[0].xref_id == "@N1@"
        assert notes[0].text == "Some remark"

    def test_resolves_inline_note(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NOTE An inline remark"])
        notes = doc.get("@I1@").notes
        assert len(notes) == 1
        assert notes[0].xref_id is None
        assert notes[0].text == "An inline remark"

    def test_mix_of_pointer_and_inline_notes_preserves_order(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 NOTE inline first",
                "1 NOTE @N1@",
                "0 @N1@ NOTE pointed-to second",
            ]
        )
        notes = doc.get("@I1@").notes
        assert [n.text for n in notes] == ["inline first", "pointed-to second"]

    def test_empty_list_when_no_notes(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI"])
        assert doc.get("@I1@").notes == []

    def test_dangling_note_pointer_is_excluded(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NOTE @N99@"])
        assert doc.get("@I1@").notes == []

    def test_pointer_to_wrong_record_type_is_excluded(
        self, build_document: BuildDocument
    ) -> None:
        # Corrupted data: NOTE accidentally points at an INDI xref.
        doc = build_document(["0 @I1@ INDI", "1 NOTE @I1@"])
        assert doc.get("@I1@").notes == []

    def test_at_wrapped_text_is_kept_as_inline_note_not_lost(
        self, build_document: BuildDocument
    ) -> None:
        # Regression: any value starting and ending with "@" used to be
        # read as a pointer; when it didn't resolve, the note was dropped
        # entirely. Only a value matching the xref grammar is a pointer.
        doc = build_document(["0 @I1@ INDI", "1 NOTE @unclear date@"])
        notes = doc.get("@I1@").notes
        assert [n.text for n in notes] == ["@unclear date@"]
        assert notes[0].xref_id is None


class TestSources:
    def test_resolves_sour_pointer(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 SOUR @S1@", "0 @S1@ SOUR", "1 TITL Register"])
        sources = doc.get("@I1@").sources
        assert len(sources) == 1
        assert sources[0].xref_id == "@S1@"
        assert sources[0].title == "Register"

    def test_empty_list_when_no_sour(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI"])
        assert doc.get("@I1@").sources == []

    def test_multiple_sour_preserve_order(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 SOUR @S1@", "1 SOUR @S2@", "0 @S1@ SOUR", "0 @S2@ SOUR"]
        )
        xrefs = [s.xref_id for s in doc.get("@I1@").sources]
        assert xrefs == ["@S1@", "@S2@"]

    def test_dangling_sour_pointer_is_excluded(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 SOUR @S99@"])
        assert doc.get("@I1@").sources == []

    def test_pointer_to_wrong_record_type_is_excluded(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "1 SOUR @I1@"])
        assert doc.get("@I1@").sources == []


class TestMedia:
    def test_resolves_obje_pointer(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 OBJE @O1@", "0 @O1@ OBJE", "1 FILE photo.jpg"]
        )
        media = doc.get("@I1@").media
        assert len(media) == 1
        assert media[0].xref_id == "@O1@"
        assert media[0].file == "photo.jpg"

    def test_empty_list_when_no_obje(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI"])
        assert doc.get("@I1@").media == []

    def test_multiple_obje_preserve_order(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 OBJE @O1@", "1 OBJE @O2@", "0 @O1@ OBJE", "0 @O2@ OBJE"]
        )
        xrefs = [m.xref_id for m in doc.get("@I1@").media]
        assert xrefs == ["@O1@", "@O2@"]

    def test_dangling_obje_pointer_is_excluded(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 OBJE @O99@"])
        assert doc.get("@I1@").media == []

    def test_pointer_to_wrong_record_type_is_excluded(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "1 OBJE @I1@"])
        assert doc.get("@I1@").media == []
