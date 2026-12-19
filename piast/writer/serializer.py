"""GedcomNode tree -> GEDCOM 5.5.5 text."""

from __future__ import annotations

from piast.parser.node import GedcomNode
from piast.writer.formatter import (
    MAX_LINE_VALUE_LENGTH,
    MAX_PHYSICAL_LINE_LENGTH,
    format_line,
    split_value,
)


def serialize(root: GedcomNode) -> str:
    """Serializes a parsed tree back into GEDCOM 5.5.5 text.

    The inverse of ``tokenize`` + ``build_tree``: every record and
    sub-structure under ``root`` is written back out, in the same order,
    with long or multi-line values re-split into fresh CONC/CONT lines.
    The original split points are not preserved (they were discarded on
    read, since ``GedcomNode`` only ever stores the fully reassembled
    value), but the reassembled value itself round-trips exactly.

    Args:
        root: The synthetic root node (level ``-1``, tag ``"ROOT"``) as
            produced by ``build_tree``; its children are the level-0
            records that actually get written. The synthetic root itself
            is never emitted.

    Returns:
        The full GEDCOM text, one physical line per element, each
        terminated with ``"\\n"`` (a valid GEDCOM 5.5.5 line terminator).
    """
    lines: list[str] = []
    for child in root.children:
        _write_node(child, lines)
    return "".join(line + "\n" for line in lines)


def _write_node(node: GedcomNode, lines: list[str]) -> None:
    """Appends ``node``'s own line(s) and its subtree to ``lines``, in order."""
    if node.value is None:
        lines.append(format_line(node.level, node.xref_id, node.tag, None))
    else:
        first_line_value, continuations = split_value(node.value, _value_budget(node))
        lines.append(format_line(node.level, node.xref_id, node.tag, first_line_value))
        for cont_tag, chunk in continuations:
            lines.append(format_line(node.level + 1, None, cont_tag, chunk))
    for child in node.children:
        _write_node(child, lines)


def _value_budget(node: GedcomNode) -> int:
    """Largest value-chunk length keeping every physical line within spec.

    Honours both GEDCOM 5.5.5 limits at once: the 248-code-unit value
    guideline (``MAX_LINE_VALUE_LENGTH``) and the 255-code-unit hard limit
    on the whole physical line (``MAX_PHYSICAL_LINE_LENGTH``). The line
    prefix (``level [xref] tag `` plus its trailing space) is charged
    against the 255 budget, so an xref-bearing record line such as
    ``0 @N1@ NOTE ...`` or a deep nesting level can never push the emitted
    line past 255. The tighter of the record's own line and its CONC/CONT
    continuation lines wins, since one chunk size feeds both. Floored at 1
    so a pathologically long prefix degrades to many tiny lines rather than
    a zero-step split.
    """
    own_prefix = len(format_line(node.level, node.xref_id, node.tag, "")) + 1
    cont_prefix = len(format_line(node.level + 1, None, "CONC", "")) + 1
    line_budget = MAX_PHYSICAL_LINE_LENGTH - max(own_prefix, cont_prefix)
    return max(1, min(MAX_LINE_VALUE_LENGTH, line_budget))
