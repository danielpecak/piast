"""Turning a selection of people back into a standalone GEDCOM document."""

from __future__ import annotations

from collections.abc import Iterable

from piast.model.document import GedcomDocument
from piast.model.individual import Individual
from piast.parser.line_value import is_pointer
from piast.parser.node import GedcomNode

_MEMBER_TAGS = ("HUSB", "WIFE", "CHIL")
"""The ``FAM`` sub-tags that make someone a member of a family."""

_ALWAYS_KEPT_TAGS = ("HEAD", "TRLR")
"""Top-level records that are part of the file, not of its contents."""


def extract(document: GedcomDocument, people: Iterable[Individual]) -> GedcomDocument:
    """Builds a new document containing only ``people`` and what they need.

    This is the step that turns any selection — a pedigree from
    ``direct_ancestors``, an ``hourglass``, one island out of
    ``connected_components``, or set algebra over those — into something
    that can be ``save()``d as its own ``.ged`` file.

    Exactly four rules decide what the result contains:

    1. The selected individuals, in their original document order.
       Anyone not selected is gone, and nothing pulls them back in.
    2. Every family that still links **at least two** selected people. A
       family left with a single member records no relationship — only
       the fact that a dropped person existed — so it goes.
    3. ``HEAD`` and ``TRLR``, plus every other record (submitter, note,
       source, repository, object) reachable by pointer from ``HEAD`` or
       from a kept record, following pointers as far as they go. A
       source's repository two hops away comes along; a photo only a
       dropped person referenced does not.
    4. Pointers to records that were in ``document`` but did not survive
       are removed, together with their sub-lines, so the result has no
       new dangling pointers. Pointers that were *already* dangling on
       the way in are left untouched — this is a subsetting tool, not a
       repair tool.

    The source document is not modified: every record is deep-copied
    (``GedcomNode.copy``) before pruning.

    Args:
        document: The document to take records from.
        people: The individuals to keep. Matched against ``document`` by
            ``xref_id``; anyone not in it (for instance an individual
            from a different document) is ignored.

    Returns:
        A new ``GedcomDocument`` holding copies of the kept records.
    """
    records = {
        node.xref_id: node for node in document.root.children if node.xref_id is not None
    }
    selected = {person.xref_id for person in people}
    kept = {
        xref_id
        for xref_id, node in records.items()
        if node.tag == "INDI" and xref_id in selected
    }
    kept |= _families_linking_two(document, kept)
    kept |= _records_reachable_from(document, records, kept)
    dropped = set(records) - kept

    new_root = GedcomNode(document.root.level, document.root.tag)
    for node in document.root.children:
        if node.tag not in _ALWAYS_KEPT_TAGS and node.xref_id not in kept:
            continue
        clone = node.copy()
        _prune_pointers(clone, dropped)
        new_root.add_child(clone)
    return GedcomDocument(new_root)


def _families_linking_two(document: GedcomDocument, kept_people: set[str]) -> set[str]:
    """Xrefs of the families still joining two or more of ``kept_people``.

    Args:
        document: The source document.
        kept_people: Xrefs of the individuals being kept.

    Returns:
        The xrefs of qualifying families. Members are counted distinctly,
        so a family that (through corrupt data) points at the same
        person twice does not qualify on that basis alone.
    """
    qualifying: set[str] = set()
    for family in document.families:
        members = {
            member.xref_id
            for member in (family.husband, family.wife, *family.children)
            if member is not None
        }
        if len(members & kept_people) >= 2:
            qualifying.add(family.xref_id)
    return qualifying


def _records_reachable_from(
    document: GedcomDocument, records: dict[str, GedcomNode], kept: set[str]
) -> set[str]:
    """Xrefs of the supporting records the kept records point at.

    Walks pointers breadth-first from ``HEAD`` and from every kept
    record, collecting only records that are neither ``INDI`` nor ``FAM``
    — reachability is how notes, sources, repositories, objects and the
    submitter come along, never a way for an unselected relative to
    sneak back in.

    Args:
        document: The source document.
        records: Its top-level records, indexed by xref id.
        kept: Xrefs of the individuals and families already kept.

    Returns:
        The xrefs of the additional records to keep.
    """
    reached: set[str] = set()
    frontier = [
        node
        for node in document.root.children
        if node.tag == "HEAD" or node.xref_id in kept
    ]
    while frontier:
        node = frontier.pop()
        for target_xref in _pointer_values(node):
            target = records.get(target_xref)
            if target is None or target.tag in ("INDI", "FAM"):
                continue
            if target_xref in reached:
                continue
            reached.add(target_xref)
            frontier.append(target)
    return reached


def _pointer_values(node: GedcomNode) -> list[str]:
    """Every pointer value in ``node``'s sub-structure, at any depth."""
    pointers: list[str] = []
    stack = list(node.children)
    while stack:
        child = stack.pop()
        if is_pointer(child.value):
            # Narrowed by is_pointer, which rejects None.
            pointers.append(str(child.value))
        stack.extend(child.children)
    return pointers


def _prune_pointers(node: GedcomNode, dropped: set[str]) -> None:
    """Removes, in place, every line under ``node`` pointing at a dropped record.

    Args:
        node: The (already copied) record to prune.
        dropped: Xrefs of records that existed in the source document but
            are not in the result. A pointer to anything else — including
            an xref that was never in the document — is left alone.
    """
    surviving: list[GedcomNode] = []
    for child in node.children:
        if is_pointer(child.value) and child.value in dropped:
            continue
        _prune_pointers(child, dropped)
        surviving.append(child)
    node.children = surviving
