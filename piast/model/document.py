"""GedcomDocument: the typed container for a fully parsed GEDCOM file."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import TypeVar

from piast.model.edit import insert_child
from piast.model.family import Family, require_same_document
from piast.model.individual import Individual
from piast.model.media import Media
from piast.model.note import Note
from piast.model.source import Repository, Source
from piast.parser.node import GedcomNode
from piast.parser.repair import Repair, repair_lines, repair_split_characters
from piast.parser.tokenizer import tokenize
from piast.parser.tree_builder import build_tree
from piast.util.encoding import detect_encoding
from piast.writer.serializer import serialize

# GEDCOM 5.5.5 terminates lines with CR, LF, or CR-LF and nothing else.
# ``str.splitlines`` additionally breaks on VT, FF, NEL (U+0085), LS
# (U+2028), PS (U+2029) and the file/group/record separators, which would
# tear a value that legitimately contains one of those characters; this
# pattern splits only on the terminators the spec actually defines.
_LINE_TERMINATOR = re.compile(r"\r\n|\r|\n")

_AnyRecord = Individual | Family | Note | Source | Repository | Media
_TypedRecord = TypeVar("_TypedRecord", Individual, Family, Note, Source, Repository, Media)


class GedcomDocument:
    """A fully parsed GEDCOM document: raw tree plus the typed record layer.

    Built eagerly by ``parse_file`` — every ``Individual``/``Family`` is
    constructed up front rather than lazily on first access. Holds the
    xref -> record hash map that keeps pointer resolution (``FAMC``,
    ``FAMS``, ``HUSB``, ``WIFE``, ``CHIL``, ...) O(1) instead of an O(n)
    linear scan per lookup.

    Attributes:
        root: The synthetic root ``GedcomNode`` of the raw parse tree (see
            ``piast.parser.tree_builder.build_tree``). Read-only access to
            rare/non-standard structure; never mutate through it directly.
    """

    def __init__(self, root: GedcomNode, repairs: Iterable[Repair] = ()) -> None:
        """Initializes a document from an already-built raw tree.

        Building the typed ``Individual``/``Family`` layer and the xref
        index from ``root`` happens here (eager construction).

        Args:
            root: The synthetic root node produced by ``build_tree``.
            repairs: Changes a lenient parse had to make to the file to
                get this far (see ``parse_file``). Empty for a document
                parsed strictly or built by hand.
        """
        self.root = root
        self._repairs = list(repairs)

        individuals: list[Individual] = []
        families: list[Family] = []
        notes: list[Note] = []
        sources: list[Source] = []
        repositories: list[Repository] = []
        media: list[Media] = []
        xref_map: dict[str, _AnyRecord] = {}

        for node in root.children:
            # A top-level record without an xref id (spec-noncompliant) can
            # never be the target of a FAMS/FAMC/HUSB/WIFE/CHIL/NOTE/SOUR/
            # OBJE pointer, so it is dropped here rather than kept
            # unreferenceable.
            if node.xref_id is None:
                continue
            if node.tag == "INDI":
                individual = Individual(node, self)
                individuals.append(individual)
                xref_map[node.xref_id] = individual
            elif node.tag == "FAM":
                family = Family(node, self)
                families.append(family)
                xref_map[node.xref_id] = family
            elif node.tag == "NOTE":
                note = Note(node)
                notes.append(note)
                xref_map[node.xref_id] = note
            elif node.tag == "SOUR":
                source = Source(node)
                sources.append(source)
                xref_map[node.xref_id] = source
            elif node.tag == "REPO":
                repository = Repository(node)
                repositories.append(repository)
                xref_map[node.xref_id] = repository
            elif node.tag == "OBJE":
                media_item = Media(node)
                media.append(media_item)
                xref_map[node.xref_id] = media_item

        self._individuals = individuals
        self._families = families
        self._notes = notes
        self._sources = sources
        self._repositories = repositories
        self._media = media
        self._xref_map = xref_map
        self._last_xref_number: dict[str, int] = {}

    @property
    def individuals(self) -> list[Individual]:
        """All ``Individual`` records in the document, in file order."""
        return self._individuals

    @property
    def families(self) -> list[Family]:
        """All ``Family`` records in the document, in file order."""
        return self._families

    @property
    def notes(self) -> list[Note]:
        """All top-level ``NOTE`` records in the document, in file order.

        Does not include inline ``NOTE_STRUCTURE`` values (``1 NOTE some
        text`` directly under another record) — those have no xref of
        their own and so are never top-level records; see
        ``Individual.notes`` and friends for those.
        """
        return self._notes

    @property
    def sources(self) -> list[Source]:
        """All ``Source`` (``SOUR``) records in the document, in file order."""
        return self._sources

    @property
    def repositories(self) -> list[Repository]:
        """All ``Repository`` (``REPO``) records in the document, in file order."""
        return self._repositories

    @property
    def media(self) -> list[Media]:
        """All ``Media`` (``OBJE``) records in the document, in file order."""
        return self._media

    @property
    def repairs(self) -> list[Repair]:
        """Changes a lenient parse made to the file to make it readable.

        Empty unless this document came from ``parse_file(...,
        lenient=True)`` on a damaged export. Each entry names what was
        changed and on which line, so it can be checked against the
        original file — see ``piast.parser.repair``.
        """
        return self._repairs

    def add_individual(self) -> Individual:
        """Adds a new, empty ``INDI`` record and returns it.

        Fill it through the setters (``set_name``, ``set_sex``,
        ``set_birth_date``, ...) and link it with ``add_family`` or
        ``Family.add_child``. The record goes after the last existing
        ``INDI`` (or before ``TRLR``), so the rest of the file stays where
        it was.

        Returns:
            The new individual, already resolvable through ``get``.
        """
        node = insert_child(self.root, "INDI", xref_id=self._new_xref("I"))
        individual = Individual(node, self)
        self._individuals.append(individual)
        self._xref_map[individual.xref_id] = individual
        return individual

    def add_family(
        self,
        *,
        husband: Individual | None = None,
        wife: Individual | None = None,
        children: Sequence[Individual] = (),
    ) -> Family:
        """Adds a new ``FAM`` record, linking its members on both sides.

        Each member gets the matching ``FAMS``/``FAMC``, exactly as if added
        one by one through ``Family.set_husband``/``set_wife``/
        ``add_child``.

        Args:
            husband: The family's ``HUSB``, if any.
            wife: The family's ``WIFE``, if any.
            children: Its children, in order.

        Returns:
            The new family, already resolvable through ``get``.

        Raises:
            ValueError: If a member belongs to another document, or a child
                is listed twice. Checked before anything is added, so a
                refused call leaves the document as it was.
        """
        members = [person for person in (husband, wife) if person is not None]
        for person in (*members, *children):
            require_same_document(self, person)
        if len({child.xref_id for child in children}) != len(children):
            raise ValueError("a child is listed twice")

        node = insert_child(self.root, "FAM", xref_id=self._new_xref("F"))
        family = Family(node, self)
        self._families.append(family)
        self._xref_map[family.xref_id] = family
        if husband is not None:
            family.set_husband(husband)
        if wife is not None:
            family.set_wife(wife)
        for child in children:
            family.add_child(child)
        return family

    def _new_xref(self, prefix: str) -> str:
        """A fresh ``@<prefix><n>@``, numbered after the highest in the file.

        After the highest, not into the lowest gap: reusing the number of
        a record deleted in an earlier version would make
        ``diff_documents`` pair a newcomer with a stranger. Every
        top-level xref counts, whatever its record type, so the new one
        cannot collide with a ``NOTE`` or a vendor record either. The file
        is scanned once per prefix; later additions just count on.
        """
        if prefix not in self._last_xref_number:
            pattern = re.compile(rf"@{re.escape(prefix)}(\d+)@")
            numbers = [
                int(match.group(1))
                for node in self.root.children
                if node.xref_id is not None
                and (match := pattern.fullmatch(node.xref_id)) is not None
            ]
            self._last_xref_number[prefix] = max(numbers, default=0)
        self._last_xref_number[prefix] += 1
        return f"@{prefix}{self._last_xref_number[prefix]}@"

    def get(self, xref_id: str) -> _AnyRecord | None:
        """Resolves a cross-reference id to its typed record.

        O(1) hash-map lookup; this is the building block that keeps
        pointer resolution (and therefore graph traversal such as
        ``Individual.ancestors()``) out of O(n^2).

        If an xref id is reused across more than one record (malformed,
        but tolerated rather than rejected), the last record with that
        xref wins; every record still appears in ``individuals``/
        ``families``/``notes``/``sources``/``repositories``/``media``
        regardless.

        Args:
            xref_id: The cross-reference id to resolve (e.g. ``"@I123@"``).

        Returns:
            The matching record (``Individual``, ``Family``, ``Note``,
            ``Source``, ``Repository``, or ``Media``), or ``None`` if no
            record with that xref id exists in the document.
        """
        return self._xref_map.get(xref_id)

    def get_typed(
        self, xref_id: str | None, expected: type[_TypedRecord]
    ) -> _TypedRecord | None:
        """Resolves a pointer's xref, but only if it has the expected type.

        The typed companion to ``get`` used for every ``HUSB``/``WIFE``/
        ``CHIL``/``FAMS``/``FAMC``/``NOTE``/``SOUR``/``OBJE`` pointer: a
        pointer that is empty or absent, dangling (no matching record), or
        resolves to a record of the wrong type (corrupt data, e.g. a
        ``HUSB`` pointing at a ``FAM`` xref) all collapse to ``None``, so a
        caller gets exactly the typed record it asked for or nothing at
        all.

        Args:
            xref_id: The cross-reference id to resolve, or ``None``/empty
                for a pointer line that carries no value.
            expected: The record class the pointer must resolve to.

        Returns:
            The resolved record if it exists and is an instance of
            ``expected``; otherwise ``None``.
        """
        if not xref_id:
            return None
        record = self.get(xref_id)
        return record if isinstance(record, expected) else None

    def save(self, path: str | Path) -> None:
        """Writes this document back out to a GEDCOM file.

        Preserves record/sub-structure order and re-splits any long or
        multi-line values into CONC/CONT (see ``piast.writer.serializer``).

        The output encoding follows this document's own ``HEAD.CHAR``:
        ``"UTF-16"`` writes UTF-16 (with BOM); anything else — including a
        missing ``HEAD``/``CHAR`` — writes UTF-8 (with BOM). GEDCOM 5.5.5
        mandates a BOM on every file, so one is always written regardless
        of whether the file this document was parsed from had one.

        Args:
            path: Destination path for the ``.ged`` file.
        """
        text = serialize(self.root)
        encoding = "utf-16" if self._char() == "UTF-16" else "utf-8-sig"
        Path(path).write_bytes(text.encode(encoding))

    def _char(self) -> str | None:
        """This document's raw ``HEAD.CHAR`` value, or ``None`` if absent."""
        head = self.root.child_by_tag("HEAD")
        if head is None:
            return None
        char_node = head.child_by_tag("CHAR")
        return char_node.value if char_node is not None else None


def parse_file(path: str | Path, *, lenient: bool = False) -> GedcomDocument:
    """Parses a GEDCOM file into a ``GedcomDocument``.

    End-to-end entry point: reads ``path`` with the encoding declared in
    its ``HEAD.CHAR`` (UTF-8/UTF-16 per GEDCOM 5.5.5), tokenizes it,
    builds the raw ``GedcomNode`` tree, and eagerly builds the typed
    record layer on top.

    Args:
        path: Path to a ``.ged`` file.
        lenient: Whether to repair the two malformations real exporters
            produce — a multi-byte character split across a ``CONC``
            line break, and a newline written literally inside a value
            instead of as a ``CONT`` line (see ``piast.parser.repair``).
            Off by default, so a damaged file fails loudly rather than
            being quietly patched. Every change made is listed on the
            returned document's ``repairs``; damage of any other kind
            still raises.

    Returns:
        The parsed document.

    Raises:
        FileNotFoundError: If ``path`` does not exist.
        UnicodeDecodeError: If the file's bytes are not valid in its
            declared encoding.
        ValueError: If the file's structure does not conform to the
            GEDCOM line grammar, or ``HEAD.CHAR`` declares an encoding
            that contradicts the byte-order mark actually found in the
            file.
    """
    data = Path(path).read_bytes()
    encoding = detect_encoding(data)
    repairs: list[Repair] = []

    # The byte-level repair is UTF-8-only by nature: UTF-16 code units
    # routinely contain byte pairs its pattern would match.
    if lenient and encoding != "utf-16":
        data, repairs = repair_split_characters(data)

    lines = _LINE_TERMINATOR.split(data.decode(encoding))
    if lenient:
        lines, line_repairs = repair_lines(lines)
        repairs += line_repairs

    root = build_tree(tokenize(lines))
    _check_char_matches_detected_encoding(root, encoding)
    return GedcomDocument(root, repairs)


def _check_char_matches_detected_encoding(root: GedcomNode, encoding: str) -> None:
    """Cross-checks a declared ``HEAD.CHAR`` against the BOM-detected encoding.

    Only checks when ``CHAR`` is present and holds one of the two values
    GEDCOM 5.5.5 allows (``"UTF-8"``/``"UTF-16"``) — anything else (missing
    ``HEAD``/``CHAR``, or an unrecognized value) is a schema/cardinality
    concern for the validator (Priority 4), not this function's job.

    Args:
        root: The already-built raw tree.
        encoding: The codec name returned by ``detect_encoding``.

    Raises:
        ValueError: If ``CHAR`` names one encoding family while the BOM
            indicates the other.
    """
    head = root.child_by_tag("HEAD")
    if head is None:
        return
    char_node = head.child_by_tag("CHAR")
    if char_node is None or char_node.value not in ("UTF-8", "UTF-16"):
        return

    declared = char_node.value
    detected = "UTF-16" if encoding == "utf-16" else "UTF-8"
    if declared != detected:
        raise ValueError(
            f"HEAD.CHAR declares {declared!r} but the file's byte-order mark "
            f"indicates {detected!r}"
        )
