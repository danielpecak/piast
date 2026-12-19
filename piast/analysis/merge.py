"""Writing a subset of a GEDCOM file back into the file it came from.

The other direction of ``piast.analysis.extract``: cut a branch out of a
large file, work on it (or hand it to someone who will), then put the
result back. It is also the other half of ``piast.analysis.diff`` — that
module reports what differs between two files and stops there; this one
applies it.

Records are paired by cross-reference id, for the same reason and with
the same consequence as in ``diff``: an xref is the only identifier a
GEDCOM file has, so a record without one cannot be matched across two
files and is left out of the merge entirely. ``HEAD`` and ``TRLR`` fall
out of that rule for free, which is what should happen — the base file's
header belongs to the base file, not to whichever export the subset was
written by.

Two modes, and the difference between them is *what the subset is taken
to claim*:

- ``"soft"`` (the default) reads the subset as **additional** knowledge:
  anything it has that the base lacks is added, anything the base
  already has is left exactly as it was. Nothing is ever removed or
  overwritten, so the worst a soft merge can do is leave a visible
  duplicate — never a silent loss.
- ``"hard"`` reads the subset as the **authoritative** version of every
  record it contains: those records are replaced wholesale, so a field
  the base had and the subset does not is deleted. See the warning in
  ``merge_documents`` about what that means for a subset produced by
  ``extract``.

A third mode, ``"conservative"`` — ask about every conflicting field —
is planned but not implemented; passing it says so rather than quietly
falling back to something less careful.

Neither input document is modified, and the result is a freshly built
``GedcomDocument``: merging edits the record tree, and the typed
``Individual``/``Family`` layer plus the xref map are built from that
tree once, eagerly, at construction. Mutating ``base`` in place would
leave its typed layer describing a tree that no longer exists.
"""

from __future__ import annotations

from typing import Literal

from piast.model.document import GedcomDocument
from piast.parser.line_value import is_pointer
from piast.parser.node import GedcomNode

MergeMode = Literal["soft", "hard"]
"""How much authority the incoming document is given over the base."""

_MODES = ("soft", "hard")

_Signature = tuple[str, str, tuple["_Signature", ...]]
"""A sub-tree's content, independent of the order its lines are written in."""


def merge_documents(
    base: GedcomDocument,
    incoming: GedcomDocument,
    *,
    mode: MergeMode = "soft",
) -> GedcomDocument:
    """Merges ``incoming`` into ``base`` and returns the combined document.

    Records are paired by xref id. Whichever mode is used, three things
    hold:

    - a record only in ``base`` is kept untouched. ``incoming`` is
      expected to be a *subset*, so the absence of a record from it says
      nothing at all — no mode deletes whole records;
    - a record only in ``incoming`` is added, immediately before
      ``TRLR`` so the result is still a well-formed file;
    - a merged record keeps the position it had in ``base``.

    Within a paired record the modes differ:

    ``"soft"`` walks the two record trees together and adds only what is
    missing. A line whose tag appears exactly once on each side is taken
    to be the same field and merged into (so a new ``PLAC`` under an
    existing ``BIRT`` is added), but its value is kept from ``base``
    unless ``base``'s is empty, in which case there is nothing to
    preserve and ``incoming``'s value fills it in. Lines whose value is a
    *pointer* are matched by that value instead: two ``FAMS`` aimed at
    different families are two facts, not two spellings of one, so the
    second is added rather than being read as an edit of the first.
    Repeated structures that carry no value (a second ``RESI``) are
    matched by content, ignoring the order their sub-lines are written
    in; one that matches nothing in ``base`` is appended.

    ``"hard"`` replaces each paired record with ``incoming``'s copy of
    it. **A field ``base`` has and ``incoming`` does not is deleted**,
    including one the subset never had a chance to carry: ``extract``
    prunes pointers to records it dropped, so hard-merging one of its
    outputs back removes exactly those links and leaves the families at
    the other end pointing at a person who no longer points back. That is
    what "the subset is authoritative" means; if it is not what you
    meant, use ``"soft"``. Nothing in this library reports a link left
    one-sided — neither ``validate`` nor ``plausibility`` checks
    ``FAMS``/``FAMC`` against ``HUSB``/``WIFE``/``CHIL`` — so
    ``diff_documents(base, result)`` is the check to run: on a real
    3678-person file, hard-merging an unedited ``direct_ancestors``
    subset back reported 65 modified records whose every change was a
    removed ``FAMS`` or ``CHIL`` pointer, and nothing else.

    Args:
        base: The document being written into — typically the full file.
        incoming: The document being written in — typically a subset of
            ``base`` that has since been edited.
        mode: ``"soft"`` to add without overwriting, ``"hard"`` to let
            ``incoming`` replace the records it contains.

    Returns:
        A new ``GedcomDocument``. Neither argument is modified; every
        record in the result is a copy. What the merge actually did is
        not reported separately — ``diff_documents(base, result)``
        answers that precisely, and in the vocabulary that already
        exists.

    Raises:
        ValueError: If ``mode`` is not a supported mode, or if an xref
            id names a different kind of record in each document (an
            ``INDI`` in one, a ``FAM`` in the other). The two cannot be
            the same record, and picking one of them would be guesswork
            that corrupts the links of whichever file lost.
    """
    _check_mode(mode)
    counterparts = {
        node.xref_id: node for node in incoming.root.children if node.xref_id is not None
    }
    base_xrefs = {node.xref_id for node in base.root.children if node.xref_id is not None}

    merged: list[GedcomNode] = []
    for node in base.root.children:
        counterpart = counterparts.get(node.xref_id) if node.xref_id is not None else None
        if counterpart is None:
            merged.append(node.copy())
            continue
        if counterpart.tag != node.tag:
            raise ValueError(
                f"{node.xref_id} is a {node.tag} record in the base document but a "
                f"{counterpart.tag} record in the incoming one; nothing identifies "
                f"those as the same record"
            )
        if mode == "hard":
            merged.append(counterpart.copy())
            continue
        clone = node.copy()
        _merge_node(clone, counterpart)
        merged.append(clone)

    additions = [
        node.copy() for xref_id, node in counterparts.items() if xref_id not in base_xrefs
    ]

    new_root = GedcomNode(base.root.level, base.root.tag)
    for child in _with_additions(merged, additions):
        new_root.add_child(child)
    return GedcomDocument(new_root)


def _check_mode(mode: str) -> None:
    """Rejects a mode this module does not implement.

    Args:
        mode: The value passed by the caller.

    Raises:
        ValueError: Always, unless ``mode`` is supported.
    """
    if mode in _MODES:
        return
    if mode == "conservative":
        raise ValueError(
            "mode 'conservative' (ask about every conflicting field) is not "
            "implemented yet; use 'soft' to add without overwriting, or 'hard' "
            "to let the incoming document win"
        )
    raise ValueError(f"unknown merge mode {mode!r}; expected one of {_MODES}")


def _with_additions(
    records: list[GedcomNode], additions: list[GedcomNode]
) -> list[GedcomNode]:
    """Places new records inside the file rather than after its end.

    Args:
        records: The base document's records, already merged.
        additions: Records to add, in the incoming document's order.

    Returns:
        The two lists combined, with ``additions`` in front of the first
        ``TRLR`` — anything written after the trailer is not part of the
        file. A base with no trailer (already malformed, and not this
        module's to fix) simply gets them appended.
    """
    if not additions:
        return records
    for index, record in enumerate(records):
        if record.tag == "TRLR":
            return [*records[:index], *additions, *records[index:]]
    return [*records, *additions]


def _merge_node(base: GedcomNode, incoming: GedcomNode) -> None:
    """Adds whatever ``incoming`` has and ``base`` lacks, in place.

    Args:
        base: A node in the (already copied) result. Modified.
        incoming: The node it was paired with.
    """
    if not base.value and incoming.value:
        base.value = incoming.value
    _merge_children(base, incoming)


def _merge_children(base: GedcomNode, incoming: GedcomNode) -> None:
    """Merges ``incoming``'s child lines into ``base``'s, in place.

    Children are handled a tag at a time. A tag appearing exactly once on
    each side is the unambiguous case — one ``BIRT`` against one ``BIRT``
    — and the two are merged into each other, which is what lets a new
    sub-line reach an existing structure. Everything else (a repeated
    tag, or a pointer, where "once each" proves nothing about the two
    being the same fact) is matched by ``_claim`` and appended when no
    match is found.

    Args:
        base: The node whose children are being extended. Modified.
        incoming: The node whose children are the source.
    """
    by_tag: dict[str, list[GedcomNode]] = {}
    for child in base.children:
        by_tag.setdefault(child.tag, []).append(child)

    for tag, group in _by_tag(incoming.children).items():
        candidates = by_tag.get(tag, [])
        if _is_one_field(candidates, group):
            _merge_node(candidates[0], group[0])
            continue
        unclaimed = list(candidates)
        for child in group:
            claimed = _claim(unclaimed, child)
            if claimed is None:
                base.add_child(child.copy())
            else:
                _merge_node(claimed, child)


def _by_tag(nodes: list[GedcomNode]) -> dict[str, list[GedcomNode]]:
    """Groups nodes by tag, keeping first-appearance order."""
    grouped: dict[str, list[GedcomNode]] = {}
    for node in nodes:
        grouped.setdefault(node.tag, []).append(node)
    return grouped


def _is_one_field(candidates: list[GedcomNode], group: list[GedcomNode]) -> bool:
    """Whether one line on each side can be taken to be the same field.

    True only when the tag occurs exactly once in both records *and*
    neither line is a pointer. A pointer's value is its identity — one
    ``FAMS`` against one ``FAMS`` aimed elsewhere is a different family,
    not a corrected one — so those go through value matching instead.

    Args:
        candidates: The base record's lines with this tag.
        group: The incoming record's lines with this tag.

    Returns:
        Whether the two singletons may be merged into each other.
    """
    return (
        len(candidates) == 1
        and len(group) == 1
        and not is_pointer(candidates[0].value)
        and not is_pointer(group[0].value)
    )


def _claim(unclaimed: list[GedcomNode], node: GedcomNode) -> GedcomNode | None:
    """Finds the line in ``unclaimed`` that ``node`` is another copy of.

    A match is removed from ``unclaimed``, so two identical incoming
    lines cannot both claim the same base line — the second is new
    content, exactly as ``diff_documents`` reads a value recorded twice.

    Args:
        unclaimed: Base lines with this tag not yet matched. Modified.
        node: The incoming line to place.

    Returns:
        The matching base line, or ``None`` if this is new content.
    """
    key = _match_key(node)
    for candidate in unclaimed:
        if _match_key(candidate) == key:
            unclaimed.remove(candidate)
            return candidate
    return None


def _match_key(node: GedcomNode) -> str | _Signature:
    """What makes two lines with the same tag the same line.

    A line carrying a value is identified by that value alone: it covers
    pointers, where the value names the target and its sub-lines are mere
    detail (``FAMC @F1@`` with a ``PEDI`` under it is the same link as
    ``FAMC @F1@`` without one), and repeated text lines such as two
    ``NAME``. A line carrying no value — a bare ``RESI`` heading a
    structure — has nothing but its contents to be known by, so its whole
    sub-tree stands in.

    The two kinds of key never compare equal to each other, which is the
    intended answer: a line that has a value and one that does not are
    not the same line.

    Args:
        node: The line to key.

    Returns:
        Its value, or its content signature if it has none.
    """
    return node.value or _signature(node)


def _signature(node: GedcomNode) -> _Signature:
    """The node's contents in a form two orderings of them share.

    Args:
        node: The node to summarize.

    Returns:
        Its tag, its value, and its children's signatures sorted — so
        the same lines written in a different order compare equal, the
        same stance ``diff_documents`` takes.
    """
    return (
        node.tag,
        node.value or "",
        tuple(sorted(_signature(child) for child in node.children)),
    )
