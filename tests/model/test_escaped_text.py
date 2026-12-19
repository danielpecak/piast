"""The typed layer reads ``@@`` as one literal ``@``; the raw tree does not.

GEDCOM 5.5.5 writes every literal ``@`` in text as ``@@`` (an e-mail
address, a URL with a user name, a source title quoting one).
``GedcomNode.value`` keeps that wire form so the writer has nothing to
re-encode; every accessor that hands *text* to a caller must decode it.
One module for the whole layer, because the property being pinned is
"no accessor forgot", not anything about one class.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from piast.analysis.places import event_places
from piast.analysis.search import find_by_name, searchable_names
from piast.export.labels import display_name
from piast.model.document import GedcomDocument
from piast.model.media import Media
from piast.model.note import Note
from piast.model.source import Repository, Source

BuildDocument = Callable[[list[str]], GedcomDocument]


@pytest.fixture
def doc(build_document: BuildDocument) -> GedcomDocument:
    return build_document(
        [
            "0 @I1@ INDI",
            "1 NAME Jan @@ /Odonic@@/",
            "2 NPFX ks.@@",
            "2 NSFX @@jr",
            "2 _MARNM Chrobry@@",
            "1 SEX M",
            "1 BIRT",
            "2 DATE @#DJULIAN@ 1700 (per a@@b)",
            "2 PLAC Kraków@@Podgórze",
            "1 DEAT",
            "2 CAUS tyfus@@",
            "1 NOTE inline a@@b",
            "1 NOTE @@N1@@",
            "1 NOTE @N1@",
            "1 FAMS @F1@",
            "0 @F1@ FAM",
            "1 HUSB @I1@",
            "1 MARR",
            "2 PLAC Kościół@@",
            "0 @N1@ NOTE record x@@y",
            "0 @S1@ SOUR",
            "1 AUTH a@@uthor",
            "1 TITL Księga@@",
            "1 PUBL pub@@",
            "1 TEXT t@@xt",
            "0 @R1@ REPO",
            "1 NAME Archiwum@@",
            "0 @O1@ OBJE",
            "1 FILE http://user@@host/x.jpg",
            "2 FORM jpeg",
            "2 TITL zdj@@cie",
        ]
    )


class TestIndividual:
    def test_name_and_its_pieces(self, doc: GedcomDocument) -> None:
        name = doc.get("@I1@").name
        assert name is not None
        assert (name.value, name.prefix, name.suffix) == ("Jan @ /Odonic@/", "ks.@", "@jr")

    def test_raw_node_keeps_the_wire_form(self, doc: GedcomDocument) -> None:
        name = doc.get("@I1@").name
        assert name is not None
        assert name.raw_node.value == "Jan @@ /Odonic@@/"

    def test_summary_and_repr(self, doc: GedcomDocument) -> None:
        person = doc.get("@I1@")
        assert person.summary().startswith("Jan @ /Odonic@/ ")
        assert "Jan @ /Odonic@/" in repr(person)

    def test_event_fields(self, doc: GedcomDocument) -> None:
        person = doc.get("@I1@")
        assert person.birth is not None and person.death is not None
        # The calendar escape is grammar, not text: it stays.
        assert person.birth.date == "@#DJULIAN@ 1700 (per a@b)"
        assert person.birth.place == "Kraków@Podgórze"
        assert person.death.cause == "tyfus@"


class TestNotes:
    def test_inline_record_and_pointer_shaped_text(self, doc: GedcomDocument) -> None:
        # "@@N1@@" is text that *reads* like a pointer once decoded; it is
        # the reason decoding cannot happen in GedcomNode.value.
        texts = [note.text for note in doc.get("@I1@").notes]
        assert texts == ["inline a@b", "@N1@", "record x@y"]

    def test_note_record(self, doc: GedcomDocument) -> None:
        note = doc.get_typed("@N1@", Note)
        assert note is not None and note.text == "record x@y"


class TestFamily:
    def test_marriage_place(self, doc: GedcomDocument) -> None:
        family = doc.families[0]
        assert family.marriage is not None
        assert family.marriage.place == "Kościół@"

    def test_pointers_still_resolve(self, doc: GedcomDocument) -> None:
        assert doc.families[0].husband is doc.get("@I1@")


class TestSourceRepositoryMedia:
    def test_source(self, doc: GedcomDocument) -> None:
        source = doc.get_typed("@S1@", Source)
        assert source is not None
        assert (source.author, source.title, source.publication_facts, source.text) == (
            "a@uthor",
            "Księga@",
            "pub@",
            "t@xt",
        )

    def test_repository(self, doc: GedcomDocument) -> None:
        repository = doc.get_typed("@R1@", Repository)
        assert repository is not None and repository.name == "Archiwum@"

    def test_media(self, doc: GedcomDocument) -> None:
        media = doc.get_typed("@O1@", Media)
        assert media is not None
        assert (media.file, media.format, media.title) == (
            "http://user@host/x.jpg",
            "jpeg",
            "zdj@cie",
        )


class TestAnalysisAndExport:
    def test_searchable_names_include_the_married_variant(self, doc: GedcomDocument) -> None:
        assert searchable_names(doc.get("@I1@")) == ["Jan @ /Odonic@/", "Jan @ /Chrobry@/"]

    def test_find_by_name_matches_the_decoded_text(self, doc: GedcomDocument) -> None:
        assert [p.xref_id for p in find_by_name(doc, "Odonic@")] == ["@I1@"]

    def test_display_name(self, doc: GedcomDocument) -> None:
        assert display_name(doc.get("@I1@")) == "Jan @ Odonic@"

    def test_event_places(self, doc: GedcomDocument) -> None:
        places = {event.place for event in event_places(doc)}
        assert places == {"Kraków@Podgórze", "Kościół@"}


class TestAnonymize:
    def test_placeholder_is_stored_escaped(self, doc: GedcomDocument) -> None:
        # A mutation writes the wire form, or the next save would emit a
        # lone "@" — a fatal error to a strict 5.5.5 reader.
        person = doc.get("@I1@")
        person.anonymize(placeholder="ukryte@")
        name = person.name
        assert name is not None
        assert name.raw_node.value == "ukryte@@"
        assert name.value == "ukryte@"
