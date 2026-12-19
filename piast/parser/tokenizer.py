"""Line-level GEDCOM tokenizer: raw text lines -> structured GedcomLine tokens.

Handles the ``level [xref_id] tag [value]`` grammar and CONC/CONT
reassembly (long values split across multiple physical lines are merged
back into a single logical value: CONC without a line break, CONT with
one).
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GedcomLine:
    """A single logical GEDCOM line, after CONC/CONT reassembly.

    Attributes:
        level: Nesting depth (``0`` for top-level records).
        xref_id: Cross-reference id (e.g. ``"@I1@"``), or ``None``.
        tag: The GEDCOM tag.
        value: The value payload, or ``None`` if the line has none.
    """

    level: int
    xref_id: str | None
    tag: str
    value: str | None


def tokenize_line(raw_line: str) -> GedcomLine:
    """Parses a single raw GEDCOM text line into its components.

    Does not perform CONC/CONT reassembly — that happens across multiple
    lines in ``tokenize``. This function only splits one physical line into
    ``level``, optional ``xref_id``, ``tag``, and optional ``value``.

    Args:
        raw_line: One physical, non-blank line of a GEDCOM file, without its
            trailing newline. The single space (0x20) is the only field
            delimiter; per GEDCOM 5.5.5 there is no leading whitespace and
            no tab delimiter, so the line is consumed verbatim. Skipping
            blank lines is the caller's responsibility (see ``tokenize``).

    Returns:
        The parsed line as a ``GedcomLine``.

    Raises:
        ValueError: If the line does not match the GEDCOM line grammar
            (e.g. missing or non-numeric level, missing tag).
    """
    first_space = raw_line.find(" ")
    if first_space == -1:
        raise ValueError(f"malformed GEDCOM line (missing tag): {raw_line!r}")

    level_str, rest = raw_line[:first_space], raw_line[first_space + 1 :]
    # GEDCOM levels are ASCII digits only. ``str.isdigit()`` alone is not
    # enough: it accepts characters ``int()`` then rejects (e.g. "²") and
    # non-ASCII digits ``int()`` would silently parse (e.g. "٣" -> 3).
    if not (level_str.isascii() and level_str.isdigit()):
        raise ValueError(f"malformed GEDCOM line (invalid level {level_str!r}): {raw_line!r}")
    level = int(level_str)

    next_space = rest.find(" ")
    if next_space == -1:
        first_token, remainder = rest, ""
    else:
        first_token, remainder = rest[:next_space], rest[next_space + 1 :]

    xref_id: str | None = None
    if len(first_token) >= 2 and first_token.startswith("@") and first_token.endswith("@"):
        xref_id = first_token
        if remainder == "":
            raise ValueError(f"malformed GEDCOM line (missing tag): {raw_line!r}")
        tag_space = remainder.find(" ")
        if tag_space == -1:
            tag, value = remainder, None
        else:
            tag, value = remainder[:tag_space], remainder[tag_space + 1 :]
    else:
        tag = first_token
        value = remainder if remainder != "" else None

    return GedcomLine(level=level, xref_id=xref_id, tag=tag, value=value)


def _reassemble(pending: GedcomLine, parts: list[str], absorbed: bool) -> GedcomLine:
    """Finalizes a pending line, joining any absorbed CONC/CONT fragments.

    Joining happens once here, so a value split across ``N`` continuation
    lines costs ``O(total length)`` rather than the ``O(N^2)`` of repeatedly
    concatenating onto a growing string as each fragment arrives.

    Args:
        pending: The non-continuation line the fragments belong to.
        parts: Value fragments (each already carrying its ``CONT`` newline),
            in file order; only meaningful when ``absorbed`` is True.
        absorbed: Whether any ``CONC``/``CONT`` line merged into ``pending``.

    Returns:
        ``pending`` unchanged if nothing was absorbed (preserving a ``None``
        value distinctly from an empty one), otherwise a copy whose value is
        the joined fragments.
    """
    if not absorbed:
        return pending
    return GedcomLine(
        level=pending.level,
        xref_id=pending.xref_id,
        tag=pending.tag,
        value="".join(parts),
    )


def tokenize(lines: Iterable[str]) -> Iterator[GedcomLine]:
    """Tokenizes a full GEDCOM file into logical lines with CONC/CONT merged.

    Consumes ``lines`` lazily, one physical line at a time, merging any
    ``CONC``/``CONT`` continuation lines into the value of the preceding
    non-continuation line before yielding it. Blank and whitespace-only
    physical lines are skipped: GEDCOM 5.5.5 forbids them, but real-world
    exports emit them, and a single stray blank line must not abort the
    parse.

    Args:
        lines: An iterable of raw physical lines (without trailing
            newlines), in file order.

    Yields:
        One ``GedcomLine`` per logical (post-reassembly) GEDCOM line.

    Raises:
        ValueError: If a non-blank line does not match the GEDCOM line
            grammar.
    """
    pending: GedcomLine | None = None
    parts: list[str] = []  # value fragments accumulated for the pending line
    absorbed = False  # whether any CONC/CONT merged into pending

    for raw_line in lines:
        if not raw_line or raw_line.isspace():
            continue

        token = tokenize_line(raw_line)

        if (
            pending is not None
            and token.tag in ("CONC", "CONT")
            and token.level == pending.level + 1
        ):
            if not absorbed:
                # First continuation: seed with the host line's own value.
                parts = [] if pending.value is None else [pending.value]
                absorbed = True
            if token.tag == "CONT":
                parts.append("\n")
            parts.append(token.value or "")
            continue

        if pending is not None:
            yield _reassemble(pending, parts, absorbed)
        pending = token
        parts = []
        absorbed = False

    if pending is not None:
        yield _reassemble(pending, parts, absorbed)
