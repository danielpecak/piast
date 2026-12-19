"""Family: the typed wrapper around a FAM record."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from piast.model.edit import insert_child, remove_children, require_value, set_field
from piast.model.event import Event, event_to_edit
from piast.model.media import Media
from piast.model.note import Note
from piast.model.source import Source
from piast.parser.line_value import is_pointer
from piast.parser.node import GedcomNode
from piast.validation.schema import VALID_PEDI_VALUES

if TYPE_CHECKING:
    from piast.model.document import GedcomDocument
    from piast.model.individual import Individual


class Family:
    """A single family unit (``FAM`` record).

    Wraps the record's ``GedcomNode`` and exposes ``HUSB``/``WIFE``/
    ``CHIL`` as resolved ``Individual`` objects rather than raw xref
    strings.

    Attributes:
        raw_node: The underlying ``FAM`` ``GedcomNode``. Read-only access
            to rare/non-standard sub-fields; never mutate through it
            directly — use this class's methods instead.
    """

    def __init__(self, raw_node: GedcomNode, document: GedcomDocument) -> None:
        """Initializes a family wrapping ``raw_node``.

        Args:
            raw_node: The ``GedcomNode`` for this record (tag ``FAM``).
            document: The owning document, used to resolve ``HUSB``/
                ``WIFE``/``CHIL`` pointers to ``Individual`` objects via
                ``GedcomDocument.get``.
        """
        self.raw_node = raw_node
        self._document = document

    @property
    def xref_id(self) -> str:
        """This record's cross-reference id (e.g. ``"@F1@"``)."""
        # Guaranteed non-None: GedcomDocument only wraps top-level FAM
        # nodes that have an xref id (see GedcomDocument.__init__).
        return cast(str, self.raw_node.xref_id)

    def __repr__(self) -> str:
        return f"Family({self.xref_id!r})"

    @property
    def husband(self) -> Individual | None:
        """The family's ``HUSB``, or ``None`` if absent or unresolved.

        The spec permits at most one ``HUSB`` per family (unlike
        ``CHIL``); a dangling pointer (xref with no matching record, or a
        record that isn't an ``Individual``) is treated the same as
        absent.
        """
        from piast.model.individual import Individual

        pointer = self.raw_node.child_by_tag("HUSB")
        return self._document.get_typed(pointer.value, Individual) if pointer else None

    @property
    def wife(self) -> Individual | None:
        """The family's ``WIFE``, or ``None`` if absent or unresolved.

        A dangling pointer, or one pointing at a record that isn't an
        ``Individual``, is treated the same as absent.
        """
        from piast.model.individual import Individual

        pointer = self.raw_node.child_by_tag("WIFE")
        return self._document.get_typed(pointer.value, Individual) if pointer else None

    @property
    def children(self) -> list[Individual]:
        """The family's ``CHIL`` members, in ``CHIL`` order.

        Returns:
            The resolved ``Individual`` objects. Excludes any ``CHIL``
            pointer that does not resolve to a record in the document
            (dangling pointer, or a pointer to a record that isn't an
            ``Individual``).
        """
        from piast.model.individual import Individual

        children: list[Individual] = []
        for pointer in self.raw_node.children_by_tag("CHIL"):
            child = self._document.get_typed(pointer.value, Individual)
            if child is not None:
                children.append(child)
        return children

    def set_husband(self, person: Individual | None) -> None:
        """Makes ``person`` this family's ``HUSB``, or removes the husband with ``None``.

        The link is kept two-sided: the new husband gets a ``FAMS`` to
        this family (unless he already has one), and the one replaced
        loses his — unless he still sits in this family as ``WIFE``, in
        which case it still tells the truth. The ``HUSB`` line keeps its
        place in the record. ``None`` removes every ``HUSB`` line (a
        duplicate left behind would become the answer of ``husband``).

        Args:
            person: An individual of this same document, or ``None``.

        Raises:
            ValueError: If ``person`` belongs to another document.
        """
        self._set_spouse("HUSB", person)

    def set_wife(self, person: Individual | None) -> None:
        """Makes ``person`` this family's ``WIFE``, or removes her with ``None``.

        Works exactly like ``set_husband``, for the ``WIFE`` line.

        Raises:
            ValueError: If ``person`` belongs to another document.
        """
        self._set_spouse("WIFE", person)

    def _set_spouse(self, tag: str, person: Individual | None) -> None:
        """``set_husband``/``set_wife`` for the role named by ``tag``."""
        from piast.model.individual import Individual

        if person is not None:
            require_same_document(self._document, person)
        previous = [
            self._document.get_typed(line.value, Individual)
            for line in self.raw_node.children_by_tag(tag)
        ]

        if person is None:
            remove_children(self.raw_node, tag)
        else:
            set_field(self.raw_node, tag, person.xref_id)
            if not _links(person.raw_node, "FAMS", self.xref_id):
                insert_child(person.raw_node, "FAMS", self.xref_id)

        for old in previous:
            # Everyone who held the role before is checked, not just the one
            # replaced: whoever still holds it (the person just set, a
            # duplicate line left alone, the same person in the other role)
            # keeps their FAMS through _has_spouse, without a special case.
            if old is not None and not self._has_spouse(old):
                remove_children(old.raw_node, "FAMS", self.xref_id)

    def _has_spouse(self, person: Individual) -> bool:
        """Whether ``person`` is still this family's ``HUSB`` or ``WIFE``."""
        return _links(self.raw_node, "HUSB", person.xref_id) or _links(
            self.raw_node, "WIFE", person.xref_id
        )

    def add_child(self, person: Individual, *, pedigree: str | None = None) -> None:
        """Adds ``person`` as a child: ``CHIL`` here, ``FAMC`` on them.

        The new ``CHIL`` goes after the existing ones. A link the file
        has on one side only is completed rather than duplicated — that
        is how such a link gets repaired.

        Args:
            person: An individual of this same document.
            pedigree: The ``PEDI`` to put on the child's ``FAMC``:
                ``"birth"``, ``"adopted"`` or ``"foster"``. ``None``
                writes none, which GEDCOM reads as ``"birth"``; on an
                existing one-sided link it leaves any ``PEDI`` alone.

        Raises:
            ValueError: If ``person`` belongs to another document, is
                already linked as a child on both sides, or ``pedigree``
                is not one of the spec's values. Nothing is changed in
                that case.
        """
        require_same_document(self._document, person)
        if pedigree is not None and pedigree not in VALID_PEDI_VALUES:
            raise ValueError(
                f"PEDI must be one of {sorted(VALID_PEDI_VALUES)}, got {pedigree!r}"
            )
        listed = _links(self.raw_node, "CHIL", person.xref_id)
        family_link = _first_link(person.raw_node, "FAMC", self.xref_id)
        if listed and family_link is not None:
            raise ValueError(f"{person.xref_id} is already a child of {self.xref_id}")

        if not listed:
            insert_child(self.raw_node, "CHIL", person.xref_id)
        if family_link is None:
            family_link = insert_child(person.raw_node, "FAMC", self.xref_id)
        if pedigree is not None:
            set_field(family_link, "PEDI", pedigree)

    def remove_child(self, person: Individual) -> None:
        """Unlinks ``person`` as a child of this family, on both sides.

        Every ``CHIL`` naming them and every ``FAMC`` of theirs naming
        this family goes, duplicates included; their links to other
        families stay.

        Args:
            person: An individual of this same document.

        Raises:
            ValueError: If ``person`` belongs to another document, or is
                not linked as a child of this family on either side.
        """
        require_same_document(self._document, person)
        if not _links(self.raw_node, "CHIL", person.xref_id) and not _links(
            person.raw_node, "FAMC", self.xref_id
        ):
            raise ValueError(f"{person.xref_id} is not a child of {self.xref_id}")
        remove_children(self.raw_node, "CHIL", person.xref_id)
        remove_children(person.raw_node, "FAMC", self.xref_id)

    def set_marriage_date(self, date: str | None) -> None:
        """Sets the date of the first ``MARR``, adding the event if there is none.

        ``None`` clears the date but never adds an event; see
        ``Event.set_date`` for the value.
        """
        require_value(date, "date")
        event = event_to_edit(self.raw_node, "MARR", self._document, create=date is not None)
        if event is not None:
            event.set_date(date)

    def set_marriage_place(self, place: str | None) -> None:
        """Sets the place of the first ``MARR``, adding the event if there is none.

        ``None`` clears the place but never adds an event; see
        ``Event.set_place`` for the value.
        """
        require_value(place, "place")
        event = event_to_edit(self.raw_node, "MARR", self._document, create=place is not None)
        if event is not None:
            event.set_place(place)

    @property
    def marriage(self) -> Event | None:
        """The family's ``MARR`` event, or ``None`` if absent.

        The counterpart of ``Individual.birth``/``.death``, and needed for
        the same reason: without it the marriage — date, place, sources —
        is reachable only through ``raw_node``, which is meant for rare
        and non-standard fields rather than for one of the three events
        every tree is built on.

        If several ``MARR`` records are present (conflicting sources, or a
        civil and a church ceremony recorded separately), returns the
        first, consistently with ``Individual.birth``.
        """
        node = self.raw_node.child_by_tag("MARR")
        return Event(node, self._document) if node is not None else None

    @property
    def notes(self) -> list[Note]:
        """This family's ``NOTE_STRUCTURE`` entries.

        Each ``NOTE`` sub-line is either a pointer to a top-level ``NOTE``
        record (``@N1@``) or inline text — both resolve to a ``Note``
        here. A pointer that looks like an xref but doesn't resolve to a
        ``Note`` record (dangling, or the wrong record type) is excluded,
        the same as a dangling ``HUSB``/``WIFE``/``CHIL`` pointer.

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
        """This family's ``SOURCE_CITATION`` entries, resolved to ``Source`` records.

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
        """This family's ``MULTIMEDIA_LINK`` entries, resolved to ``Media`` records.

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


def require_same_document(document: GedcomDocument, person: Individual) -> None:
    """Refuses a person who is not a record of ``document``.

    A link is written as an xref, and an xref means something only in its
    own file: linking an individual from another document (a copy made by
    ``extract()``, say) would point at whoever holds that xref here.

    Raises:
        ValueError: If ``person`` is not this document's record.
    """
    if document.get(person.xref_id) is not person:
        raise ValueError(f"{person.xref_id} belongs to another document")


def _first_link(record: GedcomNode, tag: str, xref_id: str) -> GedcomNode | None:
    """The first ``tag`` pointer line of ``record`` aimed at ``xref_id``."""
    for line in record.children_by_tag(tag):
        if line.value == xref_id:
            return line
    return None


def _links(record: GedcomNode, tag: str, xref_id: str) -> bool:
    """Whether ``record`` has a ``tag`` pointer aimed at ``xref_id``."""
    return _first_link(record, tag, xref_id) is not None
