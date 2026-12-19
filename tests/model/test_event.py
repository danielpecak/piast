"""Tests for piast.model.event.Event."""

from __future__ import annotations

from piast.model.document import GedcomDocument
from piast.model.event import Event
from piast.parser.node import GedcomNode
from piast.parser.tokenizer import tokenize
from piast.parser.tree_builder import build_tree


def _event(
    tag: str,
    date: str | None = None,
    place: str | None = None,
    cause: str | None = None,
) -> Event:
    node = GedcomNode(level=1, tag=tag)
    if date is not None:
        node.add_child(GedcomNode(level=2, tag="DATE", value=date))
    if place is not None:
        node.add_child(GedcomNode(level=2, tag="PLAC", value=place))
    if cause is not None:
        node.add_child(GedcomNode(level=2, tag="CAUS", value=cause))
    # No pointers to resolve here, so an empty document is enough; see
    # _event_in_document for NOTE/SOUR/OBJE pointer-resolution tests.
    empty_document = GedcomDocument(GedcomNode(level=-1, tag="ROOT"))
    return Event(node, empty_document)


def _event_in_document(tag: str, *lines: str) -> Event:
    """Builds an event parsed inside a full document.

    Needed (instead of _event) for NOTE/SOUR/OBJE pointer-resolution
    tests, since resolving a pointer requires the owning document.
    """
    all_lines = ["0 @I1@ INDI", f"1 {tag}", *lines]
    document = GedcomDocument(build_tree(tokenize(all_lines)))
    node = document.individuals[0].raw_node.child_by_tag(tag)
    assert node is not None
    return Event(node, document)


class TestTag:
    def test_returns_the_events_tag(self) -> None:
        assert _event("BIRT").tag == "BIRT"

    def test_reflects_whatever_tag_the_node_carries(self) -> None:
        assert _event("MARR").tag == "MARR"


class TestDate:
    def test_returns_the_date_value(self) -> None:
        assert _event("BIRT", date="1 JAN 1900").date == "1 JAN 1900"

    def test_none_when_date_absent(self) -> None:
        assert _event("BIRT").date is None

    def test_preserves_date_modifiers_verbatim(self) -> None:
        # Structured parsing of ABT/BEF/BET...AND is util.dates' job
        # (Priority 4); Event.date exposes the raw GEDCOM string as-is.
        assert _event("BIRT", date="ABT 1850").date == "ABT 1850"
        assert _event("BIRT", date="BET 1900 AND 1905").date == "BET 1900 AND 1905"


class TestPlace:
    def test_returns_the_place_value(self) -> None:
        assert _event("BIRT", place="Warsaw, Poland").place == "Warsaw, Poland"

    def test_none_when_place_absent(self) -> None:
        assert _event("BIRT").place is None


class TestCause:
    def test_returns_the_cause_value(self) -> None:
        assert _event("DEAT", cause="Pneumonia").cause == "Pneumonia"

    def test_none_when_cause_absent(self) -> None:
        assert _event("DEAT").cause is None

    def test_cause_is_not_specific_to_death(self) -> None:
        # CAUS is a general EVENT_DETAIL sub-tag, not DEAT-specific (e.g.
        # cause of a divorce, or of an emigration).
        assert _event("EMIG", cause="Famine").cause == "Famine"


class TestBareEvent:
    def test_bare_event_with_no_date_or_place(self) -> None:
        # A bare "1 BIRT" with no sub-structure just asserts the event
        # occurred — every field must resolve to None/empty, not raise.
        event = _event("BIRT")
        assert event.date is None
        assert event.place is None
        assert event.cause is None
        assert event.tag == "BIRT"
        assert event.notes == []
        assert event.sources == []
        assert event.media == []


class TestNotes:
    def test_resolves_pointer_to_top_level_note(self) -> None:
        event = _event_in_document("BIRT", "2 NOTE @N1@", "0 @N1@ NOTE Some remark")
        notes = event.notes
        assert len(notes) == 1
        assert notes[0].xref_id == "@N1@"
        assert notes[0].text == "Some remark"

    def test_resolves_inline_note(self) -> None:
        event = _event_in_document("BIRT", "2 NOTE inline remark")
        notes = event.notes
        assert len(notes) == 1
        assert notes[0].xref_id is None
        assert notes[0].text == "inline remark"

    def test_empty_list_when_no_notes(self) -> None:
        assert _event("BIRT").notes == []

    def test_dangling_note_pointer_is_excluded(self) -> None:
        event = _event_in_document("BIRT", "2 NOTE @N99@")
        assert event.notes == []

    def test_at_wrapped_text_is_kept_as_inline_note_not_lost(self) -> None:
        # Regression, same as Individual.notes/Family.notes.
        event = _event_in_document("BIRT", "2 NOTE @date unclear@")
        assert [n.text for n in event.notes] == ["@date unclear@"]


class TestSources:
    def test_resolves_sour_pointer(self) -> None:
        event = _event_in_document("BIRT", "2 SOUR @S1@", "0 @S1@ SOUR", "1 TITL Register")
        sources = event.sources
        assert len(sources) == 1
        assert sources[0].xref_id == "@S1@"
        assert sources[0].title == "Register"

    def test_empty_list_when_no_sour(self) -> None:
        assert _event("BIRT").sources == []

    def test_dangling_sour_pointer_is_excluded(self) -> None:
        event = _event_in_document("BIRT", "2 SOUR @S99@")
        assert event.sources == []


class TestMedia:
    def test_resolves_obje_pointer(self) -> None:
        event = _event_in_document("BIRT", "2 OBJE @O1@", "0 @O1@ OBJE", "1 FILE photo.jpg")
        media = event.media
        assert len(media) == 1
        assert media[0].xref_id == "@O1@"
        assert media[0].file == "photo.jpg"

    def test_empty_list_when_no_obje(self) -> None:
        assert _event("BIRT").media == []

    def test_dangling_obje_pointer_is_excluded(self) -> None:
        event = _event_in_document("BIRT", "2 OBJE @O99@")
        assert event.media == []
