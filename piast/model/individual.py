"""Individual: the typed wrapper around an INDI record."""

from __future__ import annotations

from collections.abc import Collection
from typing import TYPE_CHECKING, cast

from piast.model.edit import (
    insert_child,
    require_value,
    retain_children,
    set_field,
    set_value,
)
from piast.model.event import Event, event_to_edit
from piast.model.media import Media
from piast.model.note import Note
from piast.model.source import Source
from piast.parser.line_value import encode_text, is_pointer
from piast.parser.node import GedcomNode
from piast.util.dates import format_date_value
from piast.validation.schema import VALID_SEX_VALUES

if TYPE_CHECKING:
    from piast.model.document import GedcomDocument
    from piast.model.family import Family


_KEPT_WHEN_ANONYMIZED: dict[str, frozenset[str]] = {
    "NAME": frozenset(),
    "SEX": frozenset(),
    "FAMC": frozenset({"PEDI"}),
    "FAMS": frozenset(),
}
"""What ``Individual.anonymize`` leaves behind: sub-tags of an ``INDI``
record mapped to the sub-tags of *their own* structure that survive.
Deliberately an allow-list — a tag this library has never heard of is
exactly the kind of thing an unknown exporter puts private data in.
"""


def _normalize_pedigree(pedigree: Collection[str] | None) -> frozenset[str] | None:
    """Case-folds a caller's ``PEDI`` allow-list, once per walk."""
    if pedigree is None:
        return None
    return frozenset(value.casefold() for value in pedigree)


def _pedigree_allows(
    allowed: frozenset[str] | None, child: Individual, family: Family
) -> bool:
    """Whether ``child``'s ``FAMC`` link to ``family`` passes the allow-list.

    Args:
        allowed: Case-folded ``PEDI`` values to accept, or ``None`` to
            accept every link (including one whose ``PEDI`` is absent or
            unrecognized).
        child: The individual whose ``FAMC`` link is being tested.
        family: The family at the other end of that link.

    Returns:
        ``True`` if the walk may follow the link. A link that is not a
        ``FAMC`` of ``child`` at all (``pedigree()`` returns ``None``)
        never passes a non-``None`` allow-list — that only happens on
        corrupt data where a ``CHIL`` pointer has no matching ``FAMC``.
    """
    if allowed is None:
        return True
    linkage = child.pedigree(family)
    return linkage is not None and linkage.casefold() in allowed


class Name:
    """A single ``PERSONAL_NAME_STRUCTURE`` (a ``NAME`` record and its pieces).

    Wraps a ``NAME`` ``GedcomNode`` and exposes ``NPFX``/``NSFX`` alongside
    the raw name line value, instead of the bare string
    ``python-gedcom`` returns.

    Attributes:
        raw_node: The underlying ``NAME`` ``GedcomNode``. Read-only access
            to rare/non-standard sub-fields (e.g. ``GIVN``, ``SURN``);
            never mutate through it directly.
    """

    def __init__(self, raw_node: GedcomNode) -> None:
        """Initializes a name wrapping ``raw_node``.

        Args:
            raw_node: The ``GedcomNode`` for this record (tag ``NAME``).
        """
        self.raw_node = raw_node

    @property
    def value(self) -> str | None:
        """The whole ``NAME`` line value as text (e.g. ``"John /Doe/"``).

        Unsplit into given name and surname, but read: an escaped ``@@``
        comes back as ``@`` (``raw_node.value`` keeps the file's form).
        ``None`` if the ``NAME`` line itself carries no value — malformed
        per spec (``NAME_PERSONAL`` is mandatory on the line), but
        tolerated rather than raised.
        """
        return self.raw_node.text

    @property
    def prefix(self) -> str | None:
        """The name's ``NPFX`` (e.g. ``"Lt. Cmndr."`` in "Lt. Cmndr. Joseph
        /Allen/ Jr."), or ``None`` if absent.
        """
        node = self.raw_node.child_by_tag("NPFX")
        return node.text if node is not None else None

    @property
    def suffix(self) -> str | None:
        """The name's ``NSFX`` (e.g. ``"Jr."`` in "Lt. Cmndr. Joseph
        /Allen/ Jr."), or ``None`` if absent.
        """
        node = self.raw_node.child_by_tag("NSFX")
        return node.text if node is not None else None

    @property
    def given(self) -> str | None:
        """The name's ``GIVN`` piece, or ``None`` if the file has none.

        Never derived from ``value``: GEDCOM 5.5.5 says a reader "must
        split a name as specified by the GEDCOM file, must not split a
        name any other way", and a 5.5.1 export without pieces says
        nothing about where the given names end.
        """
        node = self.raw_node.child_by_tag("GIVN")
        return node.text if node is not None else None

    @property
    def surname(self) -> str | None:
        """The name's ``SURN`` piece, or ``None`` if the file has none.

        Not taken from between the slashes of ``value``, for the reason
        given under ``given``.
        """
        node = self.raw_node.child_by_tag("SURN")
        return node.text if node is not None else None


class Individual:
    """A single person (``INDI`` record).

    Wraps the record's ``GedcomNode`` and exposes its most common fields
    as typed properties/objects (e.g. ``birth.date``, ``birth.place``)
    rather than the raw tuples/strings ``python-gedcom`` returns.

    Graph traversal (``ancestors()``, ``descendants()``) lives on this
    class as the single choke point for walking the family graph.

    Attributes:
        raw_node: The underlying ``INDI`` ``GedcomNode``. Read-only access
            to rare/non-standard sub-fields; never mutate through it
            directly — use this class's methods instead so future
            caching (e.g. memoized ``ancestors()``) has a single place to
            hook into.
    """

    def __init__(self, raw_node: GedcomNode, document: GedcomDocument) -> None:
        """Initializes an individual wrapping ``raw_node``.

        Args:
            raw_node: The ``GedcomNode`` for this record (tag ``INDI``).
            document: The owning document, used to resolve ``FAMS``/
                ``FAMC`` pointers to ``Family`` objects via
                ``GedcomDocument.get``.
        """
        self.raw_node = raw_node
        self._document = document

    @property
    def xref_id(self) -> str:
        """This record's cross-reference id (e.g. ``"@I1@"``)."""
        # Guaranteed non-None: GedcomDocument only wraps top-level INDI
        # nodes that have an xref id (see GedcomDocument.__init__).
        return cast(str, self.raw_node.xref_id)

    @property
    def name(self) -> Name | None:
        """The individual's primary ``NAME`` record, or ``None`` if absent.

        If multiple ``NAME`` records are present, returns the first one;
        callers needing all name variants should use ``raw_node``.
        """
        node = self.raw_node.child_by_tag("NAME")
        return Name(node) if node is not None else None

    @property
    def names(self) -> list[Name]:
        """Every ``NAME`` record of this individual, in document order.

        The spec allows more than one — a birth name and a religious
        name, a transliteration, a name as it appears in one particular
        source. ``name`` returns the first of these, which is the
        primary one by convention.
        """
        return [Name(node) for node in self.raw_node.children_by_tag("NAME")]

    def summary(self, *, date_format: str = "{year:04d}-{month:02d}-{day:02d}") -> str:
        """A one-line description of this person, for logs and CLI output.

        Names alone do not identify anybody — the Piast dynasty alone
        counts thirteen men called Bolesław — so this pairs the
        name with the xref that does identify them, and the birth date
        that lets a human tell them apart.

        Deliberately a plain convenience, not a presentation layer:
        anything user-facing (a different language, a different date
        style, a name assembled from ``GIVN``/``SURN``) should build its
        own string from the fields.

        Args:
            date_format: How to render a full birth date; a partial or
                approximate one is kept exactly as the file wrote it.
                See ``piast.util.dates.format_date_value``.

        Returns:
            Something like ``"Judyta Maria /Salicka/ [@I41@, b. 1047-04-09]"``,
            with ``?`` standing in for a missing name or birth date.
        """
        name = self.name.value if self.name is not None and self.name.value else "?"
        birth_date = self.birth.date if self.birth is not None else None
        born = format_date_value(birth_date, date_format, missing="?") or "?"
        return f"{name} [{self.xref_id}, b. {born}]"

    def __repr__(self) -> str:
        name = self.name.value if self.name is not None else None
        return f"Individual({self.xref_id!r}, {name!r})"

    @property
    def sex(self) -> str | None:
        """The raw ``SEX`` value (e.g. ``"M"``, ``"F"``, ``"U"``), or ``None``."""
        node = self.raw_node.child_by_tag("SEX")
        return node.text if node is not None else None

    def set_name(
        self,
        *,
        given: str | None = None,
        surname: str | None = None,
        prefix: str | None = None,
        suffix: str | None = None,
    ) -> None:
        """Sets this person's primary name: the ``NAME`` line and its pieces together.

        Takes the parts rather than a ready ``"Judyta Maria /Salicka/"``
        string because GEDCOM 5.5.5 makes the pieces (``GIVN``, ``SURN``, ...)
        mandatory and requires them to agree with the ``NAME`` value — a
        reader "must report a fatal error and abort import" when they do
        not. Writing both from one set of arguments is the only way they
        cannot disagree.

        Overwrites the first ``NAME`` (the one ``name`` returns) or adds
        one. The value is composed as the spec has it, the way the name is
        spoken: ``prefix given /surname/ suffix``, with no slashes at all
        when there is no surname (``"Mieszko I"``). What hangs under the
        name and describes it as a record — ``TYPE``, citations, notes,
        ``_MARNM`` — stays; every name piece is rewritten from the
        arguments, so ``NICK`` and ``SPFX``, which this method does not
        take, are removed with the old name they described.

        Args:
            given: Given name(s), e.g. ``"Jan Maria"``.
            surname: Surname, written between the slashes.
            prefix: Name prefix (``NPFX``), e.g. ``"ks."``.
            suffix: Name suffix (``NSFX``), e.g. ``"Jr."``.

        Raises:
            ValueError: If no part is given, or a part is empty, contains
                a line break, or contains ``/`` (which marks the surname
                in the ``NAME`` value). Nothing is changed in that case.
        """
        pieces = {"NPFX": prefix, "GIVN": given, "SURN": surname, "NSFX": suffix}
        if all(part is None for part in pieces.values()):
            raise ValueError("a name needs at least one part")
        for part in pieces.values():
            if part is None:
                continue
            require_value(part, "name part")
            if "\n" in part or "\r" in part:
                raise ValueError(f"name part {part!r} contains a line break")
            if "/" in part:
                raise ValueError(
                    f"name part {part!r} contains '/', which marks the surname in a NAME value"
                )

        encoded = {tag: encode_text(part) for tag, part in pieces.items()}
        spoken = [
            encoded["NPFX"],
            encoded["GIVN"],
            f"/{encoded['SURN']}/" if encoded["SURN"] is not None else None,
            encoded["NSFX"],
        ]
        value = " ".join(part for part in spoken if part is not None)

        node = self.raw_node.child_by_tag("NAME")
        if node is None:
            node = insert_child(self.raw_node, "NAME", value)
        else:
            set_value(node, value)
        for tag in ("NPFX", "GIVN", "NICK", "SPFX", "SURN", "NSFX"):
            set_field(node, tag, encoded.get(tag))

    def set_sex(self, sex: str | None) -> None:
        """Sets ``SEX``, or removes it with ``None``.

        Args:
            sex: One of GEDCOM 5.5.5's values, exactly as the spec spells
                them: ``"M"``, ``"F"``, ``"X"`` (intersex), ``"U"``
                (unknown).

        Raises:
            ValueError: For any other value, ``"m"`` and ``"male"``
                included — guessing what an unknown code meant is the
                one thing a setter must not do.
        """
        if sex is not None and sex not in VALID_SEX_VALUES:
            raise ValueError(f"SEX must be one of {sorted(VALID_SEX_VALUES)}, got {sex!r}")
        set_field(self.raw_node, "SEX", sex)

    def set_birth_date(self, date: str | None) -> None:
        """Sets the date of the first ``BIRT``, adding the event if there is none.

        ``None`` clears the date but never adds an event; see
        ``Event.set_date`` for the value.
        """
        require_value(date, "date")
        event = event_to_edit(self.raw_node, "BIRT", self._document, create=date is not None)
        if event is not None:
            event.set_date(date)

    def set_birth_place(self, place: str | None) -> None:
        """Sets the place of the first ``BIRT``, adding the event if there is none.

        ``None`` clears the place but never adds an event; see
        ``Event.set_place`` for the value.
        """
        require_value(place, "place")
        event = event_to_edit(self.raw_node, "BIRT", self._document, create=place is not None)
        if event is not None:
            event.set_place(place)

    def set_death_date(self, date: str | None) -> None:
        """Sets the date of the first ``DEAT``; see ``set_birth_date``."""
        require_value(date, "date")
        event = event_to_edit(self.raw_node, "DEAT", self._document, create=date is not None)
        if event is not None:
            event.set_date(date)

    def set_death_place(self, place: str | None) -> None:
        """Sets the place of the first ``DEAT``; see ``set_birth_place``."""
        require_value(place, "place")
        event = event_to_edit(self.raw_node, "DEAT", self._document, create=place is not None)
        if event is not None:
            event.set_place(place)

    @property
    def birth(self) -> Event | None:
        """The individual's ``BIRT`` event, or ``None`` if absent.

        If multiple ``BIRT`` records are present (e.g. conflicting source
        data), returns the first one.
        """
        node = self.raw_node.child_by_tag("BIRT")
        return Event(node, self._document) if node is not None else None

    @property
    def death(self) -> Event | None:
        """The individual's ``DEAT`` event, or ``None`` if absent.

        If multiple ``DEAT`` records are present, returns the first one.
        """
        node = self.raw_node.child_by_tag("DEAT")
        return Event(node, self._document) if node is not None else None

    @property
    def families_as_spouse(self) -> list[Family]:
        """Families in which this individual is a spouse/partner (``FAMS``).

        Returns:
            The resolved ``Family`` objects, in ``FAMS`` order. Excludes
            any ``FAMS`` pointer that does not resolve to a record in the
            document (dangling pointer, or a pointer to a record that
            isn't a ``Family``).
        """
        from piast.model.family import Family

        families: list[Family] = []
        for pointer in self.raw_node.children_by_tag("FAMS"):
            family = self._document.get_typed(pointer.value, Family)
            if family is not None:
                families.append(family)
        return families

    @property
    def families_as_child(self) -> list[Family]:
        """Families in which this individual is a child (``FAMC``).

        A list rather than a single value because the spec permits more
        than one ``FAMC`` (e.g. birth family plus adoptive family).

        Returns:
            The resolved ``Family`` objects, in ``FAMC`` order. Excludes
            any ``FAMC`` pointer that does not resolve to a record in the
            document (dangling pointer, or a pointer to a record that
            isn't a ``Family``).
        """
        from piast.model.family import Family

        families: list[Family] = []
        for pointer in self.raw_node.children_by_tag("FAMC"):
            family = self._document.get_typed(pointer.value, Family)
            if family is not None:
                families.append(family)
        return families

    def pedigree(self, family: Family) -> str | None:
        """This individual's ``PEDI`` (pedigree linkage type) for ``family``.

        ``PEDI`` (e.g. ``"birth"``, ``"adopted"``, ``"foster"``) sits on
        the ``FAMC`` pointer itself, not on ``Family``, since the same
        family can be a birth family for one child and an adoptive family
        for another.

        Args:
            family: One of this individual's ``families_as_child``.

        Returns:
            The explicit ``PEDI`` value if present; ``"birth"`` if
            ``family`` is a ``FAMC`` of this individual but carries no
            ``PEDI`` (per GEDCOM 5.5.5: "When PEDIGREE_LINKAGE_TYPE is
            absent, official parentage (birth) is assumed"); ``None`` if
            ``family`` is not a ``FAMC`` of this individual at all.
        """
        for pointer in self.raw_node.children_by_tag("FAMC"):
            if pointer.value == family.xref_id:
                pedi_node = pointer.child_by_tag("PEDI")
                return pedi_node.text if pedi_node is not None else "birth"
        return None

    @property
    def notes(self) -> list[Note]:
        """This individual's ``NOTE_STRUCTURE`` entries.

        Each ``NOTE`` sub-line is either a pointer to a top-level ``NOTE``
        record (``@N1@``) or inline text — both resolve to a ``Note``
        here. A pointer that looks like an xref but doesn't resolve to a
        ``Note`` record (dangling, or the wrong record type) is excluded,
        the same as a dangling ``FAMC``/``FAMS`` pointer.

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
        """This individual's ``SOURCE_CITATION`` entries, resolved to ``Source`` records.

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
        """This individual's ``MULTIMEDIA_LINK`` entries, resolved to ``Media`` records.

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

    def anonymize(self, placeholder: str = "Living") -> None:
        """Strips this record down to the tree's shape, in place.

        The privacy operation: everything that says *who* this person is
        — names, events with their dates and places, notes, sources,
        objects, and any tag this library does not know — is deleted;
        everything that says *where they sit in the tree* stays. What
        survives is exactly:

        - each ``NAME`` line, its value replaced by ``placeholder`` and
          its pieces (``GIVN``, ``SURN``, ``NPFX``, ...) dropped. A
          record with no ``NAME`` does not gain one — that would state
          something the file never said;
        - ``SEX``, which the ``HUSB``/``WIFE`` roles already imply;
        - ``FAMC``/``FAMS`` links, keeping ``PEDI`` (dropping it would
          not hide an adoption, it would assert a birth link, since an
          absent ``PEDI`` means "birth" per GEDCOM 5.5.5) but dropping
          notes and anything else hanging off the link.

        The xref id is untouched, so every pointer aimed at this record
        still resolves. Running the method twice is the same as running
        it once.

        Args:
            placeholder: The text every ``NAME`` line is replaced with.
                Defaults to the conventional ``"Living"``.
        """
        retain_children(self.raw_node, lambda child: child.tag in _KEPT_WHEN_ANONYMIZED)
        for child in self.raw_node.children:
            if child.tag == "NAME":
                set_value(child, encode_text(placeholder))
            kept = _KEPT_WHEN_ANONYMIZED[child.tag]
            # Safe late binding: retain_children calls the predicate before
            # it returns and never stores it, so `kept` cannot change under it.
            retain_children(child, lambda sub: sub.tag in kept)  # noqa: B023

    def ancestors(
        self, generations: int | None = None, *, pedigree: Collection[str] | None = None
    ) -> list[Individual]:
        """Walks this individual's ancestors (parents, grandparents, ...).

        BFS over ``FAMC`` pointers, using a visited-set keyed by
        ``xref_id``. The visited-set serves two purposes: it keeps a
        pedigree-collapse ancestor (reachable through more than one
        lineage) in the result exactly once, and it makes the walk
        immune to a cycle in corrupt data (e.g. someone recorded as
        their own ancestor) — the choke point mentioned on this class's
        docstring is what future memoization would hook into.

        Every ``FAMC`` pointer is followed (not just the first), so an
        individual with both a birth and an adoptive family contributes
        ancestors from both — unless ``pedigree`` says otherwise.

        Args:
            generations: Maximum number of steps to walk upward (``1`` =
                parents only, ``2`` = parents + grandparents, ...). ``0``
                yields an empty list. ``None`` (the default) walks the
                full ancestry.
            pedigree: Which ``PEDI`` linkage types to walk through, e.g.
                ``{"birth"}`` for the blood line only. Compared
                case-insensitively against each ``FAMC``'s ``PEDI`` —
                which defaults to ``"birth"`` when absent, per spec (see
                ``pedigree()``). ``None`` (the default) follows every
                link regardless of type; an empty collection follows
                none.

        Returns:
            Ancestors in BFS order (closest generation first), each
            appearing at most once.

        Raises:
            ValueError: If ``generations`` is negative.
        """
        if generations is not None and generations < 0:
            raise ValueError("generations must be a non-negative integer or None")
        allowed = _normalize_pedigree(pedigree)

        result: list[Individual] = []
        visited = {self.xref_id}
        frontier: list[Individual] = [self]
        depth = 0
        while frontier and (generations is None or depth < generations):
            next_frontier: list[Individual] = []
            for person in frontier:
                for family in person.families_as_child:
                    if not _pedigree_allows(allowed, person, family):
                        continue
                    for parent in (family.husband, family.wife):
                        if parent is not None and parent.xref_id not in visited:
                            visited.add(parent.xref_id)
                            result.append(parent)
                            next_frontier.append(parent)
            frontier = next_frontier
            depth += 1
        return result

    def descendants(
        self, generations: int | None = None, *, pedigree: Collection[str] | None = None
    ) -> list[Individual]:
        """Walks this individual's descendants (children, grandchildren, ...).

        The mirror image of ``ancestors()``: BFS over ``FAMS`` pointers
        with the same visited-set guarantees (each descendant appears at
        most once, and a cycle in corrupt data cannot cause an infinite
        loop). Every ``FAMS`` pointer is followed, so children from every
        spousal family are included.

        Args:
            generations: Maximum number of steps to walk downward (``1``
                = children only, ``2`` = children + grandchildren, ...).
                ``0`` yields an empty list. ``None`` (the default) walks
                the full descent.
            pedigree: Which ``PEDI`` linkage types to walk through, e.g.
                ``{"birth"}`` to skip adopted and foster children. The
                type read is the *child's* ``PEDI`` for the family it is
                reached through, so the same person can be a birth child
                in one family and an adopted one in another. ``None``
                (the default) follows every link regardless of type; an
                empty collection follows none.

        Returns:
            Descendants in BFS order (closest generation first), each
            appearing at most once.

        Raises:
            ValueError: If ``generations`` is negative.
        """
        if generations is not None and generations < 0:
            raise ValueError("generations must be a non-negative integer or None")
        allowed = _normalize_pedigree(pedigree)

        result: list[Individual] = []
        visited = {self.xref_id}
        frontier: list[Individual] = [self]
        depth = 0
        while frontier and (generations is None or depth < generations):
            next_frontier: list[Individual] = []
            for person in frontier:
                for family in person.families_as_spouse:
                    for child in family.children:
                        if child.xref_id in visited:
                            continue
                        if not _pedigree_allows(allowed, child, family):
                            continue
                        visited.add(child.xref_id)
                        result.append(child)
                        next_frontier.append(child)
            frontier = next_frontier
            depth += 1
        return result
