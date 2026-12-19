"""Tests for piast.analysis.extract: a selection of people -> a new document."""

from __future__ import annotations

from pathlib import Path

from piast.analysis.components import connected_components
from piast.analysis.extract import extract
from piast.analysis.subset import direct_ancestors
from piast.model.document import GedcomDocument, parse_file
from piast.model.family import Family
from piast.model.individual import Individual
from tests.conftest import BuildDocument


def person(document: GedcomDocument, xref_id: str) -> Individual:
    resolved = document.get_typed(xref_id, Individual)
    assert resolved is not None, f"fixture has no {xref_id}"
    return resolved


def people(document: GedcomDocument, *xref_ids: str) -> list[Individual]:
    return [person(document, xref_id) for xref_id in xref_ids]


def record_tags(document: GedcomDocument) -> list[str]:
    return [node.tag for node in document.root.children]


def xrefs(records: list[Individual]) -> list[str]:
    return [record.xref_id for record in records]


class TestSelectedRecords:
    def test_keeps_exactly_the_selected_individuals(
        self, sample_tree: GedcomDocument
    ) -> None:
        result = extract(sample_tree, people(sample_tree, "@I1@", "@I2@", "@I3@"))
        assert xrefs(result.individuals) == ["@I1@", "@I2@", "@I3@"]

    def test_records_keep_their_document_order(self, sample_tree: GedcomDocument) -> None:
        result = extract(sample_tree, people(sample_tree, "@I3@", "@I1@"))
        assert xrefs(result.individuals) == ["@I1@", "@I3@"]

    def test_keeps_a_family_that_still_links_two_selected_people(
        self, sample_tree: GedcomDocument
    ) -> None:
        result = extract(sample_tree, people(sample_tree, "@I2@", "@I3@"))
        assert [f.xref_id for f in result.families] == ["@F1@"]

    def test_drops_a_family_left_with_a_single_member(
        self, sample_tree: GedcomDocument
    ) -> None:
        # @F3@ would keep only @I1@ (his wife and son are not selected):
        # a family with one member records no relationship at all.
        result = extract(sample_tree, direct_ancestors(person(sample_tree, "@I1@")))
        assert [f.xref_id for f in result.families] == ["@F1@", "@F2@", "@F9@"]

    def test_two_siblings_keep_their_parentless_family(
        self, build_document: BuildDocument
    ) -> None:
        # "At least two members" counts children too, not just spouses.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @I2@ INDI",
                "1 FAMC @F1@",
                "0 @F1@ FAM",
                "1 CHIL @I1@",
                "1 CHIL @I2@",
            ]
        )
        result = extract(doc, people(doc, "@I1@", "@I2@"))
        assert [f.xref_id for f in result.families] == ["@F1@"]

    def test_a_person_listed_twice_in_one_family_does_not_keep_it(
        self, build_document: BuildDocument
    ) -> None:
        # Corrupt data: the same child pointed at twice is still one
        # person, so the family links nobody to anybody.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @I2@ INDI",
                "1 FAMC @F1@",
                "0 @F1@ FAM",
                "1 CHIL @I1@",
                "1 CHIL @I1@",
                "1 CHIL @I2@",
            ]
        )
        result = extract(doc, people(doc, "@I1@"))
        assert result.families == []

    def test_empty_selection_yields_an_empty_but_valid_document(
        self, sample_tree: GedcomDocument
    ) -> None:
        result = extract(sample_tree, [])
        assert result.individuals == []
        assert result.families == []
        # The header and its submitter survive — HEAD.SUBM must not be
        # left pointing at nothing — but no content does.
        assert record_tags(result) == ["HEAD", "SUBM", "TRLR"]

    def test_individual_from_another_document_is_ignored(
        self, sample_tree: GedcomDocument, build_document: BuildDocument
    ) -> None:
        stranger = build_document(["0 @IX@ INDI", "1 NAME Nobody /Here/"])
        result = extract(sample_tree, [person(stranger, "@IX@")])
        assert result.individuals == []


class TestPointerPruning:
    def test_drops_pointers_to_records_left_behind(
        self, sample_tree: GedcomDocument
    ) -> None:
        result = extract(sample_tree, direct_ancestors(person(sample_tree, "@I1@")))
        jan = person(result, "@I1@")
        assert [f.xref_id for f in jan.families_as_spouse] == []
        assert [n.value for n in jan.raw_node.children_by_tag("FAMS")] == []

    def test_keeps_pointers_to_records_that_survived(
        self, sample_tree: GedcomDocument
    ) -> None:
        result = extract(sample_tree, direct_ancestors(person(sample_tree, "@I1@")))
        jan = person(result, "@I1@")
        assert [f.xref_id for f in jan.families_as_child] == ["@F1@", "@F9@"]

    def test_pruning_takes_the_whole_sub_structure(
        self, sample_tree: GedcomDocument
    ) -> None:
        # @I6@ is dropped, so @F1@'s CHIL line for her goes — and a
        # pointer's own sub-lines must go with it, never orphaned up a
        # level.
        result = extract(sample_tree, people(sample_tree, "@I1@", "@I2@", "@I3@"))
        family = result.get_typed("@F1@", Family)
        assert family is not None
        children = [node.value for node in family.raw_node.children_by_tag("CHIL")]
        assert children == ["@I1@"]

    def test_surviving_pointer_keeps_its_own_sub_lines(
        self, sample_tree: GedcomDocument
    ) -> None:
        result = extract(sample_tree, direct_ancestors(person(sample_tree, "@I1@")))
        jan = person(result, "@I1@")
        adoptive = jan.families_as_child[1]
        assert jan.pedigree(adoptive) == "adopted"

    def test_already_dangling_pointers_are_left_alone(
        self, build_document: BuildDocument
    ) -> None:
        # Extraction is a subsetting tool, not a repair tool: a pointer
        # that was broken on the way in stays exactly as it was, so a
        # later validate() still reports it.
        doc = build_document(["0 @I1@ INDI", "1 FAMS @FX@", "1 NOTE @NX@"])
        result = extract(doc, people(doc, "@I1@"))
        node = person(result, "@I1@").raw_node
        assert [n.value for n in node.children_by_tag("FAMS")] == ["@FX@"]
        assert [n.value for n in node.children_by_tag("NOTE")] == ["@NX@"]

    def test_prunes_pointers_between_individuals(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 ASSO @I2@",
                "2 RELA godfather",
                "0 @I2@ INDI",
            ]
        )
        result = extract(doc, people(doc, "@I1@"))
        assert person(result, "@I1@").raw_node.children_by_tag("ASSO") == []

    def test_inline_note_text_is_not_mistaken_for_a_pointer(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NOTE Died of typhus", "0 @I2@ INDI"])
        result = extract(doc, people(doc, "@I1@"))
        notes = person(result, "@I1@").raw_node.children_by_tag("NOTE")
        assert [n.value for n in notes] == ["Died of typhus"]


class TestSupportingRecords:
    def test_keeps_head_and_trlr(self, sample_tree: GedcomDocument) -> None:
        result = extract(sample_tree, people(sample_tree, "@I1@"))
        tags = record_tags(result)
        assert tags[0] == "HEAD"
        assert tags[-1] == "TRLR"

    def test_keeps_records_reachable_from_head(self, sample_tree: GedcomDocument) -> None:
        # HEAD.SUBM must not be left dangling just because no individual
        # points at the submitter.
        result = extract(sample_tree, people(sample_tree, "@I1@"))
        assert "SUBM" in record_tags(result)

    def test_keeps_a_note_cited_by_a_kept_individual(
        self, sample_tree: GedcomDocument
    ) -> None:
        result = extract(sample_tree, people(sample_tree, "@I1@"))
        assert [n.xref_id for n in result.notes] == ["@N1@"]

    def test_follows_pointers_transitively(self, sample_tree: GedcomDocument) -> None:
        # @I2@ -> @S1@ -> @R1@: the repository is two hops away and must
        # still come along.
        result = extract(sample_tree, people(sample_tree, "@I2@"))
        assert [s.xref_id for s in result.sources] == ["@S1@"]
        assert [r.xref_id for r in result.repositories] == ["@R1@"]

    def test_drops_records_only_the_dropped_people_referenced(
        self, sample_tree: GedcomDocument
    ) -> None:
        # @O1@ is sister @I6@'s photo; leaving her out must leave her
        # photo out too, or a "living relatives removed" export leaks it.
        result = extract(sample_tree, people(sample_tree, "@I1@"))
        assert result.media == []
        assert result.sources == []

    def test_does_not_pull_in_unselected_relatives(
        self, sample_tree: GedcomDocument
    ) -> None:
        # Reachability collects supporting records, never people: @F1@
        # points at @I6@, but she was not selected.
        result = extract(sample_tree, people(sample_tree, "@I1@", "@I2@", "@I3@"))
        assert xrefs(result.individuals) == ["@I1@", "@I2@", "@I3@"]


class TestSourceDocumentIsUntouched:
    def test_source_keeps_its_records(self, sample_tree: GedcomDocument) -> None:
        before = len(sample_tree.individuals), len(sample_tree.families)
        extract(sample_tree, people(sample_tree, "@I1@"))
        assert (len(sample_tree.individuals), len(sample_tree.families)) == before

    def test_source_keeps_pointers_pruned_from_the_copy(
        self, sample_tree: GedcomDocument
    ) -> None:
        extract(sample_tree, direct_ancestors(person(sample_tree, "@I1@")))
        jan = person(sample_tree, "@I1@")
        assert [f.xref_id for f in jan.families_as_spouse] == ["@F3@"]

    def test_editing_the_copy_does_not_reach_back(
        self, sample_tree: GedcomDocument
    ) -> None:
        result = extract(sample_tree, people(sample_tree, "@I1@"))
        name = person(result, "@I1@").raw_node.child_by_tag("NAME")
        assert name is not None
        name.value = "Rewritten /Name/"
        original_name = person(sample_tree, "@I1@").name
        assert original_name is not None
        assert original_name.value == "Jan /Odonic/"


class TestExtractedDocumentIsUsable:
    def test_graph_walks_work_inside_the_copy(self, sample_tree: GedcomDocument) -> None:
        result = extract(sample_tree, direct_ancestors(person(sample_tree, "@I1@")))
        assert xrefs(person(result, "@I1@").ancestors()) == [
            "@I2@",
            "@I3@",
            "@I11@",
            "@I4@",
            "@I5@",
        ]

    def test_round_trips_through_a_file(
        self, sample_tree: GedcomDocument, tmp_path: Path
    ) -> None:
        result = extract(sample_tree, direct_ancestors(person(sample_tree, "@I1@")))
        path = tmp_path / "pedigree.ged"
        result.save(path)
        reloaded = parse_file(path)
        assert xrefs(reloaded.individuals) == xrefs(result.individuals)
        assert [f.xref_id for f in reloaded.families] == [f.xref_id for f in result.families]
        birth = person(reloaded, "@I1@").birth
        assert birth is not None and birth.date == "1 JAN 1950"

    def test_component_extraction_gives_one_file_per_island(
        self, sample_tree: GedcomDocument
    ) -> None:
        # The "cut the tree in two" workflow end to end.
        parts = [
            extract(sample_tree, component)
            for component in connected_components(
                sample_tree, exclude_individuals=[person(sample_tree, "@I2@")]
            )
        ]
        assert [len(part.individuals) for part in parts] == [8, 2, 2]
        assert [f.xref_id for f in parts[1].families] == ["@F2@"]
        assert parts[1].get("@I2@") is None
