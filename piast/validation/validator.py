"""Document validation against schema.py, producing a list of issues."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal

from piast.model.document import GedcomDocument
from piast.parser.line_value import ESCAPE_SEQUENCE, is_pointer
from piast.parser.node import GedcomNode
from piast.validation import schema


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    """A single GEDCOM 5.5.5 compliance problem found in a document.

    Attributes:
        severity: ``"error"`` for a hard spec violation (the spec's
            "must"); ``"warning"`` for a softer one (the spec's "should").
        message: Human-readable description of the problem, self-contained
            even without ``xref_id`` (e.g. a missing ``HEAD`` has no
            owning record to report).
        xref_id: The xref of the record the issue belongs to, or ``None``
            for a document-wide issue (a missing/misplaced ``HEAD``/
            ``TRLR``, or a duplicated xref that has no single owner).
    """

    severity: Literal["error", "warning"]
    message: str
    xref_id: str | None = None


def validate(document: GedcomDocument) -> list[ValidationIssue]:
    """Validates a document against the GEDCOM 5.5.5 rules this library models.

    Not a full grammar validator — it covers the Basic GEDCOM header,
    ``TRLR`` placement, xref uniqueness, resolution of the pointer tags
    the model follows (``FAMC``/``FAMS``/``HUSB``/``WIFE``/``CHIL``), and
    the cardinality/value constraints on the tags ``piast.model`` exposes
    (see ``piast.validation.schema``), and the ``@@`` escaping of a literal
    ``@`` in every text value.

    Args:
        document: The parsed document to validate.

    Returns:
        All issues found, in a fixed check order (header, trailer, xref
        registry/pointers, cardinality/values, required sub-records, ``@``
        escaping); empty if none.
    """
    root = document.root
    issues: list[ValidationIssue] = []
    issues.extend(_check_header(root))
    issues.extend(_check_trailer(root))
    registry = _build_xref_registry(root, issues)
    issues.extend(_check_pointers(root, registry))
    issues.extend(_check_cardinality_and_values(root))
    issues.extend(_check_required_children(root))
    issues.extend(_check_at_signs(root))
    return issues


_ESCAPED_AT_OR_ESCAPE = re.compile(rf"@@|{ESCAPE_SEQUENCE}")
"""The legitimate uses of ``@`` inside text: an escaped literal ``@@``, or
an escape sequence such as ``@#DJULIAN@``. Escapes are accepted anywhere
in the value, not just at its start as the line grammar has it, because
a date range carries one per date (``BET @#DJULIAN@ 1700 AND ...``) —
a narrower rule would flag every such date.
"""


def _check_at_signs(root: GedcomNode) -> list[ValidationIssue]:
    """Checks no text value carries a lone ``@`` (GEDCOM 5.5.5 demands ``@@``).

    The spec calls a lone ``@`` "a serious GEDCOM grammar mistake" that a
    strict reader must refuse. ``parse_file`` reads it anyway, as the
    literal character (see ``piast.parser.line_value.decode_text``) —
    real exports write e-mail addresses and source titles that way — so
    this is where it is reported instead.
    """
    issues: list[ValidationIssue] = []
    for node, owner in _walk(root):
        if node.value is None or is_pointer(node.value):
            continue
        if "@" in _ESCAPED_AT_OR_ESCAPE.sub("", node.value):
            issues.append(
                ValidationIssue(
                    "error",
                    f"{node.tag} value contains a single '@'; "
                    "a literal '@' must be written as '@@'",
                    xref_id=owner.xref_id,
                )
            )
    return issues


def _check_required_children(root: GedcomNode) -> list[ValidationIssue]:
    """Checks every mandatory sub-record from ``schema.REQUIRED_CHILD`` is present."""
    issues: list[ValidationIssue] = []
    for node, owner in _walk(root):
        for parent_tag, child_tag in sorted(schema.REQUIRED_CHILD):
            if node.tag == parent_tag and node.child_by_tag(child_tag) is None:
                issues.append(
                    ValidationIssue(
                        "error",
                        f"{parent_tag} requires a {child_tag} sub-record",
                        xref_id=owner.xref_id,
                    )
                )
    return issues


def _check_header(root: GedcomNode) -> list[ValidationIssue]:
    """Checks the Basic GEDCOM header: presence, position, and mandatory fields."""
    issues: list[ValidationIssue] = []
    head_nodes = root.children_by_tag("HEAD")

    if not head_nodes:
        issues.append(ValidationIssue("error", "missing required HEAD record"))
        return issues
    if len(head_nodes) > 1:
        issues.append(
            ValidationIssue("error", f"{len(head_nodes)} HEAD records found; exactly 1 required")
        )
    if root.children[0].tag != "HEAD":
        issues.append(ValidationIssue("error", "HEAD must be the first record in the file"))

    head = head_nodes[0]
    gedc = head.child_by_tag("GEDC")
    if gedc is None:
        issues.append(ValidationIssue("error", "HEAD.GEDC is required"))
    else:
        if gedc.child_by_tag("VERS") is None:
            issues.append(ValidationIssue("error", "HEAD.GEDC.VERS is required"))
        form = gedc.child_by_tag("FORM")
        if form is None:
            issues.append(ValidationIssue("error", "HEAD.GEDC.FORM is required"))
        elif form.child_by_tag("VERS") is None:
            issues.append(
                ValidationIssue(
                    "error", "HEAD.GEDC.FORM.VERS is required (GEDCOM 5.5.5-specific)"
                )
            )

    char_node = head.child_by_tag("CHAR")
    if char_node is None:
        issues.append(ValidationIssue("error", "HEAD.CHAR is required"))
    elif char_node.value not in schema.VALID_CHAR_VALUES:
        issues.append(
            ValidationIssue(
                "error",
                f"HEAD.CHAR must be one of {sorted(schema.VALID_CHAR_VALUES)}, "
                f"got {char_node.value!r}",
            )
        )
    return issues


def _check_trailer(root: GedcomNode) -> list[ValidationIssue]:
    """Checks that exactly one TRLR record exists and closes the file."""
    issues: list[ValidationIssue] = []
    trlr_nodes = root.children_by_tag("TRLR")

    if not trlr_nodes:
        issues.append(ValidationIssue("error", "missing required TRLR record"))
        return issues
    if len(trlr_nodes) > 1:
        issues.append(
            ValidationIssue("error", f"{len(trlr_nodes)} TRLR records found; exactly 1 required")
        )
    if root.children[-1].tag != "TRLR":
        issues.append(ValidationIssue("error", "TRLR must be the last record in the file"))
    return issues


def _build_xref_registry(
    root: GedcomNode, issues: list[ValidationIssue]
) -> dict[str, str]:
    """Maps each top-level xref_id to its record's tag, flagging duplicates.

    The first record to claim an xref wins the mapping used by later
    pointer-resolution checks; every later record reusing that xref is
    still flagged here as an error, regardless.
    """
    registry: dict[str, str] = {}
    for node in root.children:
        if node.xref_id is None:
            continue
        if node.xref_id in registry:
            issues.append(
                ValidationIssue(
                    "error",
                    f"duplicate xref_id {node.xref_id} (already used by a "
                    f"{registry[node.xref_id]} record)",
                    xref_id=node.xref_id,
                )
            )
            continue
        registry[node.xref_id] = node.tag
    return registry


def _check_pointers(
    root: GedcomNode, registry: dict[str, str]
) -> list[ValidationIssue]:
    """Checks every pointer resolves to a record of the right type.

    Two flavours (see ``schema``): the always-a-pointer tags, where any
    value is checked, and the pointer-or-text tags (``NOTE``, ``SOUR``),
    where only a value shaped like an xref is checked — an inline note or
    a ``HEAD.SOUR`` system id is text, not a broken pointer.
    """
    issues: list[ValidationIssue] = []
    for node, owner in _walk(root):
        if not node.value:
            continue
        expected_tag = schema.POINTER_TARGET_TAG.get(node.tag)
        if expected_tag is None:
            optional_tag = schema.OPTIONAL_POINTER_TARGET_TAG.get(node.tag)
            if optional_tag is None or not is_pointer(node.value):
                continue
            expected_tag = optional_tag
        actual_tag = registry.get(node.value)
        if actual_tag is None:
            issues.append(
                ValidationIssue(
                    "error",
                    f"{node.tag} points at {node.value}, which does not exist",
                    xref_id=owner.xref_id,
                )
            )
        elif actual_tag != expected_tag:
            issues.append(
                ValidationIssue(
                    "error",
                    f"{node.tag} points at {node.value}, which is a {actual_tag} "
                    f"record, not {expected_tag}",
                    xref_id=owner.xref_id,
                )
            )
    return issues


def _check_cardinality_and_values(root: GedcomNode) -> list[ValidationIssue]:
    """Checks AT_MOST_ONE cardinality plus the closed SEX/PEDI value sets."""
    issues: list[ValidationIssue] = []
    for node, owner in _walk(root):
        counts = Counter(child.tag for child in node.children)
        for child_tag, count in counts.items():
            max_allowed = schema.AT_MOST_ONE.get((node.tag, child_tag))
            if max_allowed is not None and count > max_allowed:
                issues.append(
                    ValidationIssue(
                        "error",
                        f"{node.tag} has {count} {child_tag} sub-records; "
                        f"at most {max_allowed} allowed",
                        xref_id=owner.xref_id,
                    )
                )

        if (
            node.tag == "SEX"
            and node.value is not None
            and node.value not in schema.VALID_SEX_VALUES
        ):
            issues.append(
                ValidationIssue(
                    "error",
                    f"SEX value must be one of {sorted(schema.VALID_SEX_VALUES)}, "
                    f"got {node.value!r}",
                    xref_id=owner.xref_id,
                )
            )
        if (
            node.tag == "PEDI"
            and node.value is not None
            and node.value not in schema.VALID_PEDI_VALUES
        ):
            issues.append(
                ValidationIssue(
                    "error",
                    f"PEDI value must be one of {sorted(schema.VALID_PEDI_VALUES)}, "
                    f"got {node.value!r}",
                    xref_id=owner.xref_id,
                )
            )
    return issues


def _walk(root: GedcomNode) -> Iterator[tuple[GedcomNode, GedcomNode]]:
    """Yields every ``(node, owning top-level record)`` pair under ``root``.

    The owning record is the top-level (``root``'s direct child) record a
    node belongs to — attaches a validation issue found deep in the tree
    to the record a caller can actually look up via ``xref_id``.
    """
    for record in root.children:
        yield record, record
        yield from _walk_subtree(record, record)


def _walk_subtree(
    node: GedcomNode, owner: GedcomNode
) -> Iterator[tuple[GedcomNode, GedcomNode]]:
    for child in node.children:
        yield child, owner
        yield from _walk_subtree(child, owner)
