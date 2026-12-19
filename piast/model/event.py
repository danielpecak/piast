"""Event: shared structure for GEDCOM life events (BIRT, DEAT, MARR, ...)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from piast.model.edit import insert_child, require_value, set_field
from piast.model.media import Media
from piast.model.note import Note
from piast.model.source import Source
from piast.parser.line_value import encode_text, is_pointer
from piast.parser.node import GedcomNode

if TYPE_CHECKING:
    from piast.model.document import GedcomDocument


class Event:
    """A single GEDCOM event (e.g. ``BIRT``, ``DEAT``).

    Wraps an event-level ``GedcomNode`` (tag ``BIRT``, ``DEAT``, ``MARR``,
    ...) and exposes its common sub-fields as typed properties instead of
    the raw tuples/strings ``python-gedcom`` returns.

    Also exposes ``CAUS`` (a description of the event's cause, e.g. cause
    of death) as ``cause``, and the event's own ``NOTE_STRUCTURE``/
    ``SOURCE_CITATION``/``MULTIMEDIA_LINK`` entries (``EVENT_DETAIL``
    permits all three) — sourcing an individual fact, e.g. "this birth
    date per this baptism record", is core genealogical practice.

    Attributes:
        raw_node: The underlying event ``GedcomNode``. Read-only access to
            rare/non-standard sub-fields; never mutate through it directly.
    """

    def __init__(self, raw_node: GedcomNode, document: GedcomDocument) -> None:
        """Initializes an event wrapping ``raw_node``.

        Args:
            raw_node: The ``GedcomNode`` for this event (e.g. the ``BIRT``
                node under an ``INDI``).
            document: The owning document, used to resolve ``NOTE``/
                ``SOUR``/``OBJE`` pointers via ``GedcomDocument.get_typed``.
        """
        self.raw_node = raw_node
        self._document = document

    @property
    def tag(self) -> str:
        """The event's GEDCOM tag (e.g. ``"BIRT"``, ``"DEAT"``)."""
        return self.raw_node.tag

    @property
    def date(self) -> str | None:
        """The event's raw ``DATE`` value, or ``None`` if absent.

        Returned as the raw GEDCOM date string (e.g. ``"ABT 1850"``,
        ``"BET 1900 AND 1905"``); structured date parsing is provided
        separately by ``piast.util.dates`` (Priority 4).
        """
        node = self.raw_node.child_by_tag("DATE")
        return node.text if node is not None else None

    @property
    def place(self) -> str | None:
        """The event's ``PLAC`` value, or ``None`` if absent."""
        node = self.raw_node.child_by_tag("PLAC")
        return node.text if node is not None else None

    @property
    def cause(self) -> str | None:
        """The event's raw ``CAUS`` value, or ``None`` if absent.

        ``CAUS`` is a general ``EVENT_DETAIL`` sub-tag (e.g. cause of
        death for ``DEAT``, but equally valid on any other event).
        """
        node = self.raw_node.child_by_tag("CAUS")
        return node.text if node is not None else None

    def set_date(self, date: str | None) -> None:
        """Sets the event's ``DATE``, or removes it with ``None``.

        Overwrites the first ``DATE`` line; see ``piast.model.edit.set_field``
        for what happens to duplicates and to a changed line's subordinates.

        Args:
            date: A GEDCOM date value as ``date`` returns one (``"12 MAR
                1850"``, ``"ABT 1850"``, ``"@#DJULIAN@ 1700"``). Stored as
                given — the syntax is not checked here, since
                ``piast.validation`` reports a malformed date and refusing
                one would leave no way to keep a date phrase a source
                states verbatim. A calendar escape stays single; a literal
                ``@`` in a date phrase is escaped.

        Raises:
            ValueError: If ``date`` is an empty string.
        """
        require_value(date, "date")
        set_field(self.raw_node, "DATE", encode_text(date, keep_escapes=True))

    def set_place(self, place: str | None) -> None:
        """Sets the event's ``PLAC``, or removes it with ``None``.

        A new place name drops what hung under the old one — above all a
        ``MAP`` with its coordinates, which would otherwise put the new
        place on the map where the old one was. Setting the same name
        again keeps everything.

        Args:
            place: The place as ``place`` returns one (``"Szczecinek,
                Pomorze Zachodnie, Polska"``).

        Raises:
            ValueError: If ``place`` is an empty string.
        """
        require_value(place, "place")
        set_field(self.raw_node, "PLAC", encode_text(place))

    @property
    def notes(self) -> list[Note]:
        """This event's ``NOTE_STRUCTURE`` entries.

        Each ``NOTE`` sub-line is either a pointer to a top-level ``NOTE``
        record (``@N1@``) or inline text — both resolve to a ``Note``
        here. A pointer that looks like an xref but doesn't resolve to a
        ``Note`` record (dangling, or the wrong record type) is excluded.

        Returns:
            The resolved ``Note`` objects, in ``NOTE`` order.
        """
        notes: list[Note] = []
        for node in self.raw_node.children_by_tag("NOTE"):
            if node.value is None:
                continue
            if is_pointer(node.value):
                note = self._document.get_typed(node.value, Note)
                if note is not None:
                    notes.append(note)
            else:
                notes.append(Note(node))
        return notes

    @property
    def sources(self) -> list[Source]:
        """This event's ``SOURCE_CITATION`` entries, resolved to ``Source`` records.

        Returns:
            The resolved ``Source`` objects, in ``SOUR`` order. Excludes
            any ``SOUR`` pointer that does not resolve to a record in the
            document (dangling pointer, or a pointer to a record that
            isn't a ``Source``).
        """
        sources: list[Source] = []
        for pointer in self.raw_node.children_by_tag("SOUR"):
            source = self._document.get_typed(pointer.value, Source)
            if source is not None:
                sources.append(source)
        return sources

    @property
    def media(self) -> list[Media]:
        """This event's ``MULTIMEDIA_LINK`` entries, resolved to ``Media`` records.

        Returns:
            The resolved ``Media`` objects, in ``OBJE`` order. Excludes
            any ``OBJE`` pointer that does not resolve to a record in the
            document (dangling pointer, or a pointer to a record that
            isn't ``Media``).
        """
        media: list[Media] = []
        for pointer in self.raw_node.children_by_tag("OBJE"):
            item = self._document.get_typed(pointer.value, Media)
            if item is not None:
                media.append(item)
        return media


def event_to_edit(
    record: GedcomNode, tag: str, document: GedcomDocument, *, create: bool
) -> Event | None:
    """The first ``tag`` event of ``record``, created on demand.

    Behind ``Individual.set_birth_date`` and friends: setting a field of
    an event the record does not have yet creates the event, while
    clearing one (``None``) must not — a ``1 BIRT`` with nothing under it
    still states that a birth happened.

    Args:
        record: The ``INDI``/``FAM`` node owning the event.
        tag: The event tag (``"BIRT"``, ``"DEAT"``, ``"MARR"``).
        document: The owning document, for the ``Event`` wrapper.
        create: Whether to add the event line when it is absent.

    Returns:
        The event, or ``None`` when it is absent and ``create`` is false.
    """
    node = record.child_by_tag(tag)
    if node is None:
        if not create:
            return None
        node = insert_child(record, tag)
    return Event(node, document)
