"""Builds a GedcomNode tree from a stream of tokenized GedcomLine records.

Uses the classic level-stack algorithm: a stack tracks the current open
node at each depth, and each incoming line attaches under the last node
whose level is exactly one less. Single pass, O(n) in the number of lines.
"""

from __future__ import annotations

from collections.abc import Iterable

from piast.parser.node import GedcomNode
from piast.parser.tokenizer import GedcomLine


def build_tree(lines: Iterable[GedcomLine]) -> GedcomNode:
    """Builds a GedcomNode tree from tokenized lines.

    GEDCOM files have no single top-level record — ``HEAD``, one or more
    ``INDI``/``FAM``/... records, and ``TRLR`` all sit at level 0. To give
    callers a single entry point for navigation, all level-0 nodes are
    attached as children of a synthetic root node (level ``-1``, tag
    ``"ROOT"``) that is not itself part of the GEDCOM data.

    Args:
        lines: Tokenized, CONC/CONT-reassembled lines in file order.

    Returns:
        The synthetic root ``GedcomNode`` containing every level-0 record
        as a direct child.

    Raises:
        ValueError: If the level sequence is malformed — e.g. the first
            line is not level 0, or a line's level jumps up by more than
            one relative to the previous line.
    """
    root = GedcomNode(level=-1, tag="ROOT")
    stack: list[GedcomNode] = [root]

    for line in lines:
        if line.level > stack[-1].level + 1:
            if stack[-1] is root:
                raise ValueError(
                    f"malformed GEDCOM: first line must be level 0, got level {line.level}"
                )
            raise ValueError(
                f"malformed GEDCOM: level {line.level} directly follows level "
                f"{stack[-1].level} (jumps by more than one)"
            )
        while line.level <= stack[-1].level:
            stack.pop()

        node = GedcomNode(level=line.level, tag=line.tag, value=line.value, xref_id=line.xref_id)
        stack[-1].add_child(node)
        stack.append(node)

    return root
