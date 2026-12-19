"""Tests for piast.analysis.merge: writing a subset back into a full file."""

from __future__ import annotations

import pytest

from piast.analysis.diff import diff_documents
from piast.analysis.extract import extract
from piast.analysis.merge import merge_documents
from piast.model.document import GedcomDocument
from piast.model.individual import Individual
from piast.parser.node import GedcomNode
from piast.writer.serializer import serialize
from tests.conftest import BuildDocument

BASE = [
    "0 HEAD",
    "1 CHAR UTF-8",
    "0 @I1@ INDI",
    "1 NAME Jan /Odonic/",
    "1 SEX M",
    "1 BIRT",
    "2 DATE 1 JAN 1900",
    "1 FAMS @F1@",
    "0 @I2@ INDI",
    "1 NAME Anna /Przemyślidka/",
    "1 FAMS @F1@",
    "0 @F1@ FAM",
    "1 HUSB @I1@",
    "1 WIFE @I2@",
    "0 TRLR",
]


def record(document: GedcomDocument, xref_id: str) -> GedcomNode:
    """The document's top-level record with that xref."""
    return next(node for node in document.root.children if node.xref_id == xref_id)


def flatten(node: GedcomNode, prefix: str = "") -> list[str]:
    """The node's sub-structure as ``PATH=value`` strings, in document order."""
    entries: list[str] = []
    for child in node.children:
        path = f"{prefix}{child.tag}"
        entries.append(f"{path}={child.value or ''}")
        entries.extend(flatten(child, f"{path}."))
    return entries


def xrefs(document: GedcomDocument) -> list[str | None]:
    """Every top-level record's xref, in file order."""
    return [node.xref_id for node in document.root.children]


class TestSoftAddsWithoutOverwriting:
    def test_a_record_only_in_the_subset_is_added(
        self, build_document: BuildDocument
    ) -> None:
        incoming = ["0 HEAD", "0 @I3@ INDI", "1 NAME Ewa /Odonic/", "0 TRLR"]
        result = merge_documents(build_document(BASE), build_document(incoming))
        assert flatten(record(result, "@I3@")) == ["NAME=Ewa /Odonic/"]

    def test_a_record_only_in_the_base_is_untouched(
        self, build_document: BuildDocument
    ) -> None:
        # The subset says nothing about what it does not contain.
        incoming = ["0 HEAD", "0 @I1@ INDI", "1 NAME Jan /Odonic/", "0 TRLR"]
        result = merge_documents(build_document(BASE), build_document(incoming))
        assert flatten(record(result, "@I2@")) == ["NAME=Anna /Przemyślidka/", "FAMS=@F1@"]

    def test_an_existing_value_is_not_overwritten(
        self, build_document: BuildDocument
    ) -> None:
        incoming = ["0 HEAD", "0 @I1@ INDI", "1 NAME Janek /Odonnic/", "0 TRLR"]
        result = merge_documents(build_document(BASE), build_document(incoming))
        assert "NAME=Jan /Odonic/" in flatten(record(result, "@I1@"))
        assert "NAME=Janek /Odonnic/" not in flatten(record(result, "@I1@"))

    def test_a_new_field_under_an_existing_structure_is_added(
        self, build_document: BuildDocument
    ) -> None:
        # The whole point of recursing: BIRT exists on both sides, but the
        # place under it is new information.
        incoming = [
            "0 HEAD",
            "0 @I1@ INDI",
            "1 BIRT",
            "2 DATE 1 JAN 1900",
            "2 PLAC Krakow",
            "0 TRLR",
        ]
        result = merge_documents(build_document(BASE), build_document(incoming))
        assert flatten(record(result, "@I1@")) == [
            "NAME=Jan /Odonic/",
            "SEX=M",
            "BIRT=",
            "BIRT.DATE=1 JAN 1900",
            "BIRT.PLAC=Krakow",
            "FAMS=@F1@",
        ]

    def test_a_whole_new_structure_is_added_with_its_children(
        self, build_document: BuildDocument
    ) -> None:
        incoming = ["0 HEAD", "0 @I1@ INDI", "1 DEAT", "2 DATE 1970", "0 TRLR"]
        result = merge_documents(build_document(BASE), build_document(incoming))
        assert flatten(record(result, "@I1@"))[-2:] == ["DEAT=", "DEAT.DATE=1970"]

    def test_an_empty_value_is_filled_in(self, build_document: BuildDocument) -> None:
        # A line that exists but carries no value has nothing to preserve,
        # so filling it in overwrites nothing.
        base = ["0 HEAD", "0 @I1@ INDI", "1 NAME", "1 SEX", "0 TRLR"]
        incoming = ["0 HEAD", "0 @I1@ INDI", "1 NAME Jan /Odonic/", "1 SEX M", "0 TRLR"]
        result = merge_documents(build_document(base), build_document(incoming))
        assert flatten(record(result, "@I1@")) == ["NAME=Jan /Odonic/", "SEX=M"]

    def test_nothing_from_the_base_is_ever_lost(
        self, build_document: BuildDocument
    ) -> None:
        # The defining property of soft mode, stated as a property rather
        # than as one example.
        incoming = [
            "0 HEAD",
            "0 @I1@ INDI",
            "1 NAME Janek /Odonnic/",
            "1 DEAT",
            "2 DATE 1970",
            "0 TRLR",
        ]
        base_document = build_document(BASE)
        before = flatten(record(base_document, "@I1@"))
        result = merge_documents(base_document, build_document(incoming))
        after = flatten(record(result, "@I1@"))
        assert all(entry in after for entry in before)


class TestSoftAndRepeatedTags:
    def test_a_different_pointer_becomes_a_second_link(
        self, build_document: BuildDocument
    ) -> None:
        # Two FAMS with different targets are two facts, not two spellings
        # of one: keeping only the base's would drop a family link.
        incoming = ["0 HEAD", "0 @I1@ INDI", "1 FAMS @F4@", "0 TRLR"]
        result = merge_documents(build_document(BASE), build_document(incoming))
        assert [
            entry for entry in flatten(record(result, "@I1@")) if entry.startswith("FAMS")
        ] == ["FAMS=@F1@", "FAMS=@F4@"]

    def test_the_same_pointer_gains_a_sub_line_without_duplicating(
        self, build_document: BuildDocument
    ) -> None:
        base = ["0 HEAD", "0 @I1@ INDI", "1 FAMC @F1@", "0 TRLR"]
        incoming = ["0 HEAD", "0 @I1@ INDI", "1 FAMC @F1@", "2 PEDI adopted", "0 TRLR"]
        result = merge_documents(build_document(base), build_document(incoming))
        assert flatten(record(result, "@I1@")) == ["FAMC=@F1@", "FAMC.PEDI=adopted"]

    def test_an_identical_repeated_structure_is_not_duplicated(
        self, build_document: BuildDocument
    ) -> None:
        lines = [
            "0 HEAD",
            "0 @I1@ INDI",
            "1 RESI",
            "2 PLAC Krakow",
            "1 RESI",
            "2 PLAC Warszawa",
            "0 TRLR",
        ]
        result = merge_documents(build_document(lines), build_document(lines))
        assert flatten(record(result, "@I1@")) == [
            "RESI=",
            "RESI.PLAC=Krakow",
            "RESI=",
            "RESI.PLAC=Warszawa",
        ]

    def test_a_new_repeated_structure_is_appended(
        self, build_document: BuildDocument
    ) -> None:
        base = ["0 HEAD", "0 @I1@ INDI", "1 RESI", "2 PLAC Krakow", "0 TRLR"]
        incoming = [
            "0 HEAD",
            "0 @I1@ INDI",
            "1 RESI",
            "2 PLAC Krakow",
            "1 RESI",
            "2 PLAC Warszawa",
            "0 TRLR",
        ]
        result = merge_documents(build_document(base), build_document(incoming))
        assert flatten(record(result, "@I1@")) == [
            "RESI=",
            "RESI.PLAC=Krakow",
            "RESI=",
            "RESI.PLAC=Warszawa",
        ]

    def test_reordered_sub_lines_do_not_look_like_new_data(
        self, build_document: BuildDocument
    ) -> None:
        # Same stance as diff_documents: exporters reorder freely, and a
        # merge that treated that as new content would duplicate the lot.
        base = ["0 HEAD", "0 @I1@ INDI", "1 RESI", "2 PLAC Krakow", "2 DATE 1900", "0 TRLR"]
        incoming = [
            "0 HEAD",
            "0 @I1@ INDI",
            "1 RESI",
            "2 DATE 1900",
            "2 PLAC Krakow",
            "0 TRLR",
        ]
        result = merge_documents(build_document(base), build_document(incoming))
        assert flatten(record(result, "@I1@")) == [
            "RESI=",
            "RESI.PLAC=Krakow",
            "RESI.DATE=1900",
        ]

    def test_repeated_structures_are_matched_by_content_not_by_position(
        self, build_document: BuildDocument
    ) -> None:
        # The one that matters: pairing the lists off in order would merge
        # Warszawa into Krakow, keep Krakow (soft never overwrites), and
        # then quietly drop Gdansk for want of a slot.
        base = [
            "0 HEAD",
            "0 @I1@ INDI",
            "1 RESI",
            "2 PLAC Krakow",
            "1 RESI",
            "2 PLAC Warszawa",
            "0 TRLR",
        ]
        incoming = [
            "0 HEAD",
            "0 @I1@ INDI",
            "1 RESI",
            "2 PLAC Warszawa",
            "1 RESI",
            "2 PLAC Gdansk",
            "0 TRLR",
        ]
        result = merge_documents(build_document(base), build_document(incoming))
        assert flatten(record(result, "@I1@")) == [
            "RESI=",
            "RESI.PLAC=Krakow",
            "RESI=",
            "RESI.PLAC=Warszawa",
            "RESI=",
            "RESI.PLAC=Gdansk",
        ]

    def test_a_repeated_structure_matches_despite_reordered_sub_lines(
        self, build_document: BuildDocument
    ) -> None:
        base = [
            "0 HEAD",
            "0 @I1@ INDI",
            "1 RESI",
            "2 PLAC Krakow",
            "2 DATE 1900",
            "1 RESI",
            "2 PLAC Warszawa",
            "0 TRLR",
        ]
        incoming = [
            "0 HEAD",
            "0 @I1@ INDI",
            "1 RESI",
            "2 DATE 1900",
            "2 PLAC Krakow",
            "1 RESI",
            "2 PLAC Warszawa",
            "0 TRLR",
        ]
        result = merge_documents(build_document(base), build_document(incoming))
        assert flatten(record(result, "@I1@")).count("RESI=") == 2

    def test_a_line_duplicated_in_the_subset_is_added_once_more(
        self, build_document: BuildDocument
    ) -> None:
        # Same multiset stance as diff_documents: recorded twice is not
        # the same as recorded once, so the second copy is new content and
        # must not claim the base line the first one already took.
        base = ["0 HEAD", "0 @I1@ INDI", "1 NAME A /X/", "0 TRLR"]
        incoming = ["0 HEAD", "0 @I1@ INDI", "1 NAME A /X/", "1 NAME A /X/", "0 TRLR"]
        result = merge_documents(build_document(base), build_document(incoming))
        assert flatten(record(result, "@I1@")) == ["NAME=A /X/", "NAME=A /X/"]

    def test_a_valueless_structure_duplicated_in_the_subset(
        self, build_document: BuildDocument
    ) -> None:
        # The same claim for structures matched by content rather than by
        # value, which is a separate code path.
        base = ["0 HEAD", "0 @I1@ INDI", "1 RESI", "2 PLAC Krakow", "0 TRLR"]
        incoming = [
            "0 HEAD",
            "0 @I1@ INDI",
            "1 RESI",
            "2 PLAC Krakow",
            "1 RESI",
            "2 PLAC Krakow",
            "0 TRLR",
        ]
        result = merge_documents(build_document(base), build_document(incoming))
        assert flatten(record(result, "@I1@")).count("RESI.PLAC=Krakow") == 2

    def test_two_names_on_each_side_are_matched_by_value(
        self, build_document: BuildDocument
    ) -> None:
        base = ["0 HEAD", "0 @I1@ INDI", "1 NAME A /X/", "1 NAME B /X/", "0 TRLR"]
        incoming = ["0 HEAD", "0 @I1@ INDI", "1 NAME B /X/", "1 NAME C /X/", "0 TRLR"]
        result = merge_documents(build_document(base), build_document(incoming))
        assert flatten(record(result, "@I1@")) == [
            "NAME=A /X/",
            "NAME=B /X/",
            "NAME=C /X/",
        ]


class TestHardReplacesWholesale:
    def test_the_record_is_replaced_and_extra_fields_go(
        self, build_document: BuildDocument
    ) -> None:
        incoming = ["0 HEAD", "0 @I1@ INDI", "1 NAME Janek /Odonnic/", "0 TRLR"]
        result = merge_documents(
            build_document(BASE), build_document(incoming), mode="hard"
        )
        assert flatten(record(result, "@I1@")) == ["NAME=Janek /Odonnic/"]

    def test_a_record_only_in_the_base_is_still_untouched(
        self, build_document: BuildDocument
    ) -> None:
        # Hard replaces the records the subset carries; it never deletes
        # whole records the subset merely omits.
        incoming = ["0 HEAD", "0 @I1@ INDI", "1 NAME Janek /Odonnic/", "0 TRLR"]
        result = merge_documents(
            build_document(BASE), build_document(incoming), mode="hard"
        )
        assert flatten(record(result, "@I2@")) == ["NAME=Anna /Przemyślidka/", "FAMS=@F1@"]

    def test_a_record_only_in_the_subset_is_added(
        self, build_document: BuildDocument
    ) -> None:
        incoming = ["0 HEAD", "0 @I3@ INDI", "1 NAME Ewa /Odonic/", "0 TRLR"]
        result = merge_documents(
            build_document(BASE), build_document(incoming), mode="hard"
        )
        assert flatten(record(result, "@I3@")) == ["NAME=Ewa /Odonic/"]

    def test_an_emptied_record_is_emptied(self, build_document: BuildDocument) -> None:
        incoming = ["0 HEAD", "0 @I1@ INDI", "0 TRLR"]
        result = merge_documents(
            build_document(BASE), build_document(incoming), mode="hard"
        )
        assert flatten(record(result, "@I1@")) == []


class TestDocumentStructure:
    def test_new_records_are_inserted_before_the_trailer(
        self, build_document: BuildDocument
    ) -> None:
        # A record after TRLR is not a GEDCOM file.
        incoming = ["0 HEAD", "0 @I3@ INDI", "1 NAME Ewa /Odonic/", "0 TRLR"]
        result = merge_documents(build_document(BASE), build_document(incoming))
        assert [node.tag for node in result.root.children][-1] == "TRLR"
        assert xrefs(result) == [None, "@I1@", "@I2@", "@F1@", "@I3@", None]

    def test_a_merged_record_keeps_its_position(
        self, build_document: BuildDocument
    ) -> None:
        incoming = ["0 HEAD", "0 @F1@ FAM", "1 MARR", "0 TRLR"]
        result = merge_documents(build_document(BASE), build_document(incoming))
        assert xrefs(result) == [None, "@I1@", "@I2@", "@F1@", None]

    def test_a_base_without_a_trailer_still_gains_the_record(
        self, build_document: BuildDocument
    ) -> None:
        base = ["0 HEAD", "0 @I1@ INDI", "1 NAME Jan /Odonic/"]
        incoming = ["0 HEAD", "0 @I3@ INDI", "1 NAME Ewa /Odonic/", "0 TRLR"]
        result = merge_documents(build_document(base), build_document(incoming))
        assert xrefs(result) == [None, "@I1@", "@I3@"]

    def test_the_base_header_is_kept_and_not_merged(
        self, build_document: BuildDocument
    ) -> None:
        # HEAD has no xref, so nothing identifies it across two files; it
        # also belongs to the file rather than to the family.
        incoming = ["0 HEAD", "1 CHAR UTF-16", "1 SOUR MyHeritage", "0 TRLR"]
        result = merge_documents(build_document(BASE), build_document(incoming))
        head = next(node for node in result.root.children if node.tag == "HEAD")
        assert flatten(head) == ["CHAR=UTF-8"]

    def test_records_without_an_xref_are_ignored(
        self, build_document: BuildDocument
    ) -> None:
        incoming = ["0 HEAD", "0 INDI", "1 NAME Nameless /One/", "0 TRLR"]
        result = merge_documents(build_document(BASE), build_document(incoming))
        assert xrefs(result) == [None, "@I1@", "@I2@", "@F1@", None]

    @pytest.mark.parametrize("mode", ["soft", "hard"])
    def test_neither_source_document_is_modified(
        self, build_document: BuildDocument, mode: str
    ) -> None:
        incoming_lines = ["0 HEAD", "0 @I1@ INDI", "1 DEAT", "2 DATE 1970", "0 TRLR"]
        base_document = build_document(BASE)
        incoming_document = build_document(incoming_lines)
        base_before = flatten(base_document.root)
        incoming_before = flatten(incoming_document.root)

        merge_documents(base_document, incoming_document, mode=mode)  # type: ignore[arg-type]

        assert flatten(base_document.root) == base_before
        assert flatten(incoming_document.root) == incoming_before

    def test_the_result_shares_no_nodes_with_either_input(
        self, build_document: BuildDocument
    ) -> None:
        # Not modifying the inputs during the merge is only half of it:
        # a result that aliases their nodes turns any later edit into a
        # change to the file it came from.
        incoming_lines = ["0 HEAD", "0 @I1@ INDI", "1 DEAT", "2 DATE 1970", "0 TRLR"]
        base_document = build_document(BASE)
        incoming_document = build_document(incoming_lines)
        result = merge_documents(base_document, incoming_document)

        # A record the subset never mentioned, carried over untouched...
        record(result, "@I2@").add_child(GedcomNode(1, "OCCU", "kowal"))
        # ...and a structure that came from the subset.
        death = record(result, "@I1@").child_by_tag("DEAT")
        assert death is not None
        death.add_child(GedcomNode(2, "PLAC", "Krakow"))

        assert "OCCU=kowal" not in flatten(record(base_document, "@I2@"))
        assert "DEAT.PLAC=Krakow" not in flatten(record(incoming_document, "@I1@"))

    def test_the_typed_layer_reflects_the_merged_tree(
        self, build_document: BuildDocument
    ) -> None:
        # The result is a fresh GedcomDocument, so Individual/Family and
        # the xref map are rebuilt rather than left pointing at old nodes.
        incoming = ["0 HEAD", "0 @I3@ INDI", "1 NAME Ewa /Odonic/", "0 TRLR"]
        result = merge_documents(build_document(BASE), build_document(incoming))
        assert [person.xref_id for person in result.individuals] == [
            "@I1@",
            "@I2@",
            "@I3@",
        ]
        added = result.get("@I3@")
        assert isinstance(added, Individual)
        assert added.name.value == "Ewa /Odonic/"


class TestRejectedInput:
    def test_an_unknown_mode_is_refused(self, build_document: BuildDocument) -> None:
        with pytest.raises(ValueError, match="mode"):
            merge_documents(
                build_document(BASE), build_document(BASE), mode="sideways"  # type: ignore[arg-type]
            )

    def test_conservative_says_it_is_not_implemented_yet(
        self, build_document: BuildDocument
    ) -> None:
        with pytest.raises(ValueError, match="not implemented"):
            merge_documents(
                build_document(BASE),
                build_document(BASE),
                mode="conservative",  # type: ignore[arg-type]
            )

    @pytest.mark.parametrize("mode", ["soft", "hard"])
    def test_the_same_xref_holding_a_different_record_type(
        self, build_document: BuildDocument, mode: str
    ) -> None:
        # Not a mergeable situation: silently picking one of the two would
        # be guesswork, and either choice corrupts the other file's links.
        incoming = ["0 HEAD", "0 @I1@ FAM", "1 HUSB @I2@", "0 TRLR"]
        with pytest.raises(ValueError, match="@I1@"):
            merge_documents(
                build_document(BASE), build_document(incoming), mode=mode  # type: ignore[arg-type]
            )


class TestExtractRoundTrip:
    """The workflow the whole module exists for: cut a subset, put it back."""

    def test_soft_merging_an_untouched_subset_changes_nothing(
        self, sample_tree: GedcomDocument
    ) -> None:
        people = [
            person
            for person in sample_tree.individuals
            if person.xref_id in ("@I1@", "@I2@", "@I3@")
        ]
        subset = extract(sample_tree, people)
        result = merge_documents(sample_tree, subset, mode="soft")
        assert not diff_documents(sample_tree, result).has_changes

    def test_soft_merging_carries_an_edit_back(
        self, sample_tree: GedcomDocument, build_document: BuildDocument
    ) -> None:
        # The subset goes out as a file, someone edits it, it comes back:
        # round-tripping through the writer is what that actually is.
        people = [person for person in sample_tree.individuals if person.xref_id == "@I1@"]
        subset = extract(sample_tree, people)
        edited: list[str] = []
        for line in serialize(subset.root).splitlines():
            edited.append(line)
            if line == "0 @I1@ INDI":
                edited.append("1 OCCU kowal")

        result = merge_documents(sample_tree, build_document(edited), mode="soft")
        assert "OCCU=kowal" in flatten(record(result, "@I1@"))

    def test_hard_merging_a_pruned_subset_drops_the_pruned_pointers(
        self, sample_tree: GedcomDocument
    ) -> None:
        # The documented hazard: extract() prunes pointers to records it
        # dropped, and hard mode believes the subset about what a record
        # contains — so those links do not come back.
        people = [
            person
            for person in sample_tree.individuals
            if person.xref_id in ("@I1@", "@I2@", "@I3@")
        ]
        subset = extract(sample_tree, people)
        assert "FAMS=@F3@" in flatten(record(sample_tree, "@I1@"))

        result = merge_documents(sample_tree, subset, mode="hard")
        assert "FAMS=@F3@" not in flatten(record(result, "@I1@"))
        # ...while the family it pointed at is still there, now one-sided.
        assert "HUSB=@I1@" in flatten(record(result, "@F3@"))
