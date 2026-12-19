"""Line wrapping (CONC/CONT) per GEDCOM 5.5.5 length limits."""

from __future__ import annotations

MAX_LINE_VALUE_LENGTH = 248
"""GEDCOM 5.5.5's guideline length for a physical line's value payload.

Beyond this many code units, a writer should split via subordinate CONC
(same logical line, no line break) / CONT (same logical line, plus a line
break) records — see the spec's "New CONC Guideline" and "Logical versus
Physical Line Value" sections.
"""

MAX_PHYSICAL_LINE_LENGTH = 255
"""GEDCOM 5.5.5's hard limit on a whole physical line's length.

Distinct from ``MAX_LINE_VALUE_LENGTH``: that bounds only the value payload,
while this bounds the entire ``level [xref] tag value`` line. A writer must
respect both, so the value budget for a line has to leave room for its
prefix (see ``serializer``).
"""


def split_value(
    value: str, max_length: int = MAX_LINE_VALUE_LENGTH
) -> tuple[str, list[tuple[str, str]]]:
    """Splits a logical line value into an owning-line value plus CONC/CONT continuations.

    The inverse of the CONC/CONT reassembly ``tokenizer.tokenize`` performs
    on read: each newline in ``value`` starts a new ``CONT`` continuation,
    and any segment longer than ``max_length`` is further broken into
    ``CONC`` continuations. Splitting counts Python characters (Unicode
    code points) rather than bytes, so a chunk boundary can never fall
    inside a multi-byte UTF-8 sequence. Nor does one fall between the two
    halves of an escaped ``@@``: the line grammar treats that pair as one
    character, and each half alone would be a lone ``@``, which a strict
    reader rejects. A cut that would land there moves back by one.

    Args:
        value: The full logical value to write, in wire form (``@@`` for a
            literal ``@``, as ``GedcomNode.value`` holds it); may contain
            newlines.
        max_length: Maximum length of each physical line's value payload.
            Defaults to the spec's 248-code-unit guideline. A budget of 1
            cannot keep a pair whole and splits it rather than stall.

    Returns:
        A tuple ``(first_line_value, continuations)``: the value to place
        on the record's own line, and the ordered ``(tag, chunk)`` pairs —
        ``"CONT"`` for a newline break, ``"CONC"`` for a length-driven
        split — to emit as subordinate lines.
    """
    continuations: list[tuple[str, str]] = []
    first_line_value = ""
    for segment_index, segment in enumerate(value.split("\n")):
        for chunk_index, chunk in enumerate(_chunks(segment, max_length)):
            if segment_index == 0 and chunk_index == 0:
                first_line_value = chunk
            elif chunk_index == 0:
                continuations.append(("CONT", chunk))
            else:
                continuations.append(("CONC", chunk))
    return first_line_value, continuations


def _chunks(segment: str, max_length: int) -> list[str]:
    """Cuts one newline-free segment into pieces of at most ``max_length``.

    Always at least one piece, so an empty segment still yields its
    ``CONT`` line.
    """
    chunks: list[str] = []
    start = 0
    while start < len(segment):
        end = min(start + max_length, len(segment))
        if end - 1 > start and _cuts_an_escaped_at_sign(segment, start, end):
            end -= 1
        chunks.append(segment[start:end])
        start = end
    return chunks or [""]


def _cuts_an_escaped_at_sign(segment: str, start: int, cut: int) -> bool:
    """Whether cutting before ``segment[cut]`` separates the halves of ``@@``.

    Pairs are counted left to right, exactly as a reader decodes them: the
    cut splits a pair when an odd number of ``@`` precede it in the run
    and another follows. Counting only back to ``start`` (the previous
    cut) gives the same parity, because every earlier cut already fell
    between pairs — and keeps a value made of one enormous run of ``@``
    linear instead of quadratic.
    """
    if cut >= len(segment) or segment[cut] != "@":
        return False
    run = 0
    while cut - run - 1 >= start and segment[cut - run - 1] == "@":
        run += 1
    return run % 2 == 1


def format_line(level: int, xref_id: str | None, tag: str, value: str | None) -> str:
    """Formats a single physical GEDCOM line, without a trailing terminator.

    Never emits a value token for a ``None`` or empty-string value —
    GEDCOM 5.5.5 forbids superfluous white space, so an absent/empty value
    must not leave a trailing space after the tag.

    Args:
        level: The line's nesting depth.
        xref_id: The line's cross-reference id (e.g. ``"@I1@"``), if any.
        tag: The GEDCOM tag.
        value: The line's value, if any.

    Returns:
        The formatted line, e.g. ``"1 NAME John /Doe/"`` or ``"0 TRLR"``.
    """
    parts = [str(level)]
    if xref_id is not None:
        parts.append(xref_id)
    parts.append(tag)
    if value:
        parts.append(value)
    return " ".join(parts)
