"""What changed between two versions of a GEDCOM file.

The question every genealogist has after re-exporting from a program, or
after someone returns "their" copy of the family file: *what is actually
different?* Existing tools mostly answer it by showing two files side by
side, which is no answer at all for a 100 000-line export.

Records are paired by cross-reference id — the only identifier a GEDCOM
file has — and their contents compared as a multiset of ``path = value``
entries, one per line of the record's sub-structure. Two consequences,
both deliberate:

- reordering is not a change. Exporters reorder records and repeated
  tags freely, and a diff that reported that would bury the real edits;
- a value recorded twice differs from the same value recorded once,
  which is how accidental duplication becomes visible.

Records with no cross-reference id are skipped: nothing identifies them
across two files, so pairing them up would be invention. That covers
``HEAD`` and ``TRLR`` for free, which is just as well — ``HEAD`` carries
the export timestamp and the exporting program, so it differs between
any two exports and says nothing about the family.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from piast.model.document import GedcomDocument
from piast.parser.node import GedcomNode


@dataclass(frozen=True, slots=True)
class FieldChange:
    """One line of a record that differs between the two files.

    Attributes:
        path: Dotted tag path within the record, e.g. ``"BIRT.DATE"``.
            Carries no index: repeated tags are compared as a multiset,
            so the path says *what* the line is, not where it sat.
        old: The value in the first document, or ``None`` if the line is
            new. An empty string is a line that exists but carries no
            value (``1 BIRT``), which is not the same as absent.
        new: The value in the second document, or ``None`` if the line
            was removed.
    """

    path: str
    old: str | None
    new: str | None


@dataclass(frozen=True, slots=True)
class RecordDiff:
    """A record present in both files, with different contents.

    Attributes:
        xref_id: The cross-reference id the two versions share.
        tag: The record's tag (``INDI``, ``FAM``, ...).
        changes: Every differing line, ordered by path.
    """

    xref_id: str
    tag: str
    changes: list[FieldChange]


@dataclass(frozen=True, slots=True)
class RecordPresence:
    """A record that exists in only one of the two files.

    Attributes:
        xref_id: Its cross-reference id.
        tag: Its tag.
        node: The record itself, for a caller that wants to show or copy
            it rather than merely count it.
    """

    xref_id: str
    tag: str
    node: GedcomNode


@dataclass(frozen=True, slots=True)
class DocumentDiff:
    """The full difference between two documents.

    Attributes:
        added: Records in the second document only, in its record order.
        removed: Records in the first document only, in its record order.
        modified: Records in both, with differing contents, in the first
            document's record order.
    """

    added: list[RecordPresence] = field(default_factory=list)
    removed: list[RecordPresence] = field(default_factory=list)
    modified: list[RecordDiff] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        """Whether anything differs at all."""
        return bool(self.added or self.removed or self.modified)


def diff_documents(old: GedcomDocument, new: GedcomDocument) -> DocumentDiff:
    """Compares two documents record by record.

    Args:
        old: The earlier version.
        new: The later one.

    Returns:
        What was added, removed, and changed. A record whose xref is
        reused for a different kind of record (an ``INDI`` becoming a
        ``FAM``) counts as one removal and one addition rather than a
        modification — nothing about it is the same but the label.
    """
    old_records = _records_by_xref(old)
    new_records = _records_by_xref(new)

    result = DocumentDiff()
    for xref_id, node in new_records.items():
        previous = old_records.get(xref_id)
        if previous is None or previous.tag != node.tag:
            result.added.append(RecordPresence(xref_id, node.tag, node))
    for xref_id, node in old_records.items():
        current = new_records.get(xref_id)
        if current is None or current.tag != node.tag:
            result.removed.append(RecordPresence(xref_id, node.tag, node))
            continue
        changes = _compare(node, current)
        if changes:
            result.modified.append(RecordDiff(xref_id, node.tag, changes))
    return result


def _records_by_xref(document: GedcomDocument) -> dict[str, GedcomNode]:
    """The document's identifiable top-level records, in file order.

    An xref is the only thing that survives a re-export, so a record
    without one cannot be paired across two files. ``HEAD`` and ``TRLR``
    never carry one, which is how they stay out of the comparison.
    """
    return {
        node.xref_id: node
        for node in document.root.children
        if node.xref_id is not None
    }


def _compare(old: GedcomNode, new: GedcomNode) -> list[FieldChange]:
    """Every differing line between two versions of one record.

    Flattens both sub-structures to ``path -> value`` multisets and takes
    the difference each way. Where exactly one value went missing at a
    path and exactly one appeared, the two are reported as a single
    change rather than a removal and an addition — that is what a
    corrected date or a re-spelled name actually is.

    Args:
        old: The record as it was.
        new: The record as it is.

    Returns:
        The changes, ordered by path then by value.
    """
    before = Counter(_flatten(old))
    after = Counter(_flatten(new))
    gone = before - after
    arrived = after - before

    changes: list[FieldChange] = []
    for path in sorted({path for path, _ in (*gone, *arrived)}):
        removed = sorted(value for entry_path, value in gone.elements() if entry_path == path)
        added = sorted(value for entry_path, value in arrived.elements() if entry_path == path)
        while removed and added:
            changes.append(FieldChange(path, removed.pop(0), added.pop(0)))
        changes.extend(FieldChange(path, value, None) for value in removed)
        changes.extend(FieldChange(path, None, value) for value in added)
    return changes


def _flatten(record: GedcomNode, prefix: str = "") -> list[tuple[str, str]]:
    """The record's sub-structure as ``(dotted path, value)`` pairs.

    A line with no value contributes an empty string rather than being
    skipped: ``1 BIRT`` with nothing under it still says a birth was
    recorded.

    Args:
        record: The node whose children to flatten.
        prefix: The path built up so far, empty at the record itself.

    Returns:
        One pair per line below ``record``, at any depth.
    """
    entries: list[tuple[str, str]] = []
    for child in record.children:
        path = f"{prefix}{child.tag}"
        entries.append((path, child.value or ""))
        entries.extend(_flatten(child, f"{path}."))
    return entries
