"""Making a damaged GEDCOM export parseable, and saying what was changed.

Real exports contain defects the strict reader in ``tokenizer.py`` refuses
outright, and refusing is the right default: silently guessing at broken
input is how data gets quietly lost. This module is the opt-in other half
of that policy (``parse_file(..., lenient=True)``) — it repairs the two
defects seen in the wild, and returns a ``Repair`` for every single change
so the caller can check each one against the original file.

Both defects come from an exporter writing its own line breaks without
converting them to GEDCOM's continuation lines:

- a multi-byte character cut in half because the value was split at a byte
  count rather than a character boundary (``repair_split_characters``);
- an internal newline inside a value written literally instead of as a
  ``CONT`` line (``repair_lines``).

Anything else is left alone and still raises, loudly, from the strict
parser.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from piast.parser.tokenizer import tokenize_line

_SPLIT_CHARACTER = re.compile(
    rb"([\xc2-\xf4][\x80-\xbf]{0,2})"  # an opening UTF-8 sequence...
    rb"(\r\n|\r|\n)"  # ...cut short by a line break...
    rb"(\d+ CONC )"  # ...and continued on a CONC line...
    rb"([\x80-\xbf]+)"  # ...that starts with the missing bytes.
)
"""A character split across a ``CONC`` boundary.

The last group is what makes this unambiguous rather than a guess: a
continuation byte (``0x80``-``0xBF``) can never start a valid UTF-8
character, so a ``CONC`` value beginning with one is always the tail of a
character whose head is at the end of the previous line.
"""

_LINE_TERMINATOR = re.compile(rb"\r\n|\r|\n")


@dataclass(frozen=True, slots=True)
class Repair:
    """One change made to the input to get it through the parser.

    Attributes:
        kind: What was done — ``"split_character"`` (two halves of a
            character rejoined across a ``CONC`` break),
            ``"folded_line"`` (a line that is really the continuation of
            the previous value, turned into a ``CONT`` line), or
            ``"dropped_line"`` (such a fragment with nothing to attach
            to, discarded — the only kind that loses data).
        line_number: Where it happened, counting from 1 in the file as it
            was read.
        detail: The text involved, so the repair can be checked against
            the original: the rejoined character, or the fragment.
    """

    kind: Literal["split_character", "folded_line", "dropped_line"]
    line_number: int
    detail: str


def repair_split_characters(data: bytes) -> tuple[bytes, list[Repair]]:
    """Rejoins UTF-8 characters split across a ``CONC`` line break.

    Operates on raw bytes because the damage makes the file undecodable:
    ``bytes.decode`` fails on the orphaned lead byte long before any
    ``CONC`` handling could reassemble the value. The fix moves the
    orphaned bytes forward onto the ``CONC`` line, which is exactly
    where the exporter should have put them — ``CONC`` joins with nothing
    in between, so the reassembled value is byte-for-byte the original.

    Only ``CONC`` is repaired. A character split across ``CONT`` would
    have a newline between its halves after reassembly, so no move of
    bytes can restore it; such a file is left broken for the strict
    decoder to report.

    Args:
        data: The raw file bytes, UTF-8 (with or without a BOM). Passing
            UTF-16 would be meaningless: its code units routinely contain
            bytes this pattern matches, so the caller must not.

    Returns:
        The repaired bytes and one ``Repair`` per rejoined character. A
        file with no such damage comes back unchanged, with no repairs.
    """
    repairs: list[Repair] = []
    pieces: list[bytes] = []
    end_of_last_match = 0
    line_number = 1

    for match in _SPLIT_CHARACTER.finditer(data):
        head, terminator, conc_prefix, tail = match.groups()
        line_number += len(_LINE_TERMINATOR.findall(data[end_of_last_match : match.start()]))
        pieces.append(data[end_of_last_match : match.start()])
        pieces.append(terminator + conc_prefix + head + tail)
        end_of_last_match = match.end()
        repairs.append(
            Repair(
                kind="split_character",
                line_number=line_number,
                detail=(head + tail).decode("utf-8", errors="replace"),
            )
        )
        # The match consumed this line's terminator; the next line is the
        # CONC one the bytes were moved onto.
        line_number += 1

    if not repairs:
        return data, []
    pieces.append(data[end_of_last_match:])
    return b"".join(pieces), repairs


def repair_lines(lines: list[str]) -> tuple[list[str], list[Repair]]:
    """Turns stray text lines into the ``CONT`` continuations they mean.

    A value containing a newline must be written as a further ``CONT``
    line; an exporter that writes the newline literally leaves a line
    with no level and no tag, which the tokenizer rejects. Each such
    fragment is re-emitted as ``CONT`` under the line it continues, which
    restores the original value exactly, newline included.

    A fragment is a line that either does not parse as a GEDCOM line at
    all, or parses as one that could not legally attach where it sits —
    a level more than one deeper than its host. That second test is what
    catches note text beginning with a number ("1900 was a hard year"),
    which the line grammar alone happily reads as level 1900.

    A blank or whitespace-only line is treated two different ways, and
    the difference matters: ``tokenize`` skips such lines, which is right
    for a stray blank in an otherwise fine file but wrong once a value is
    known to contain literal newlines — there, the blank *is* one of
    those newlines, and dropping it fuses two logical lines into one
    ("...Salicka)" + "Dzieci: ..." with nothing in between). So a
    blank inside a damaged value is kept as an empty ``CONT``, and one
    anywhere else is passed through as before. A value stays "damaged"
    until the next host line: its own ``CONC``/``CONT`` continuations
    belong to it, so a blank after them is still inside it.

    Args:
        lines: The file's physical lines, in order, without terminators.

    Returns:
        The repaired lines and one ``Repair`` per change. Fragments
        appearing before any valid line have nothing to continue and are
        dropped — reported as ``"dropped_line"``, the one case here that
        loses data.
    """
    repaired: list[str] = []
    repairs: list[Repair] = []
    host_level: int | None = None
    inside_damaged_value = False

    for line_number, line in enumerate(lines, start=1):
        if not line or line.isspace():
            if not inside_damaged_value or host_level is None:
                repaired.append(line)
                continue
            repaired.append(f"{host_level + 1} CONT {line}")
            repairs.append(Repair(kind="folded_line", line_number=line_number, detail=line))
            continue

        try:
            token = tokenize_line(line)
        except ValueError:
            token = None

        if token is not None and (host_level is None or token.level <= host_level + 1):
            if token.tag not in ("CONC", "CONT"):
                host_level = token.level
                inside_damaged_value = False
            repaired.append(line)
            continue

        if host_level is None:
            repairs.append(Repair(kind="dropped_line", line_number=line_number, detail=line))
            continue
        repaired.append(f"{host_level + 1} CONT {line}")
        repairs.append(Repair(kind="folded_line", line_number=line_number, detail=line))
        inside_damaged_value = True

    return repaired, repairs
