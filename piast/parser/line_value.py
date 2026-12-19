"""What a GEDCOM line value is: a pointer, or text with ``@`` escaped.

GEDCOM 5.5.5 gives a line value one of two shapes (``line_value:=
[ pointer | line_item ]``). A *pointer* is a bare cross-reference,
``@I1@``. Anything else is text, optionally led by an escape sequence
such as the calendar escape ``@#DJULIAN@``. Inside text the ``@`` sign is
reserved for those two jobs, so a literal one is written doubled:
``jan@@example.com`` says ``jan@example.com``.

Two consequences shape this module:

- **The tree keeps the wire form.** ``GedcomNode.value`` is the value as
  the file wrote it, ``@@`` included, and ``GedcomNode.text`` is what it
  says. Decoding into ``value`` instead would lose the one fact the
  writer needs: ``@@N1@@`` is text, but decoded to ``@N1@`` it is
  indistinguishable from a pointer, and would be written back as one.
- **Pointer vs text is a syntactic call made here, once.** ``NOTE`` is
  the structure where it matters most — the same tag carries either a
  pointer to a note record or the note itself — and getting it wrong
  loses data: a note misread as a pointer fails to resolve and
  disappears.
"""

from __future__ import annotations

import re

_XREF_PATTERN = re.compile(r"^@[A-Za-z0-9_]+@$")
"""A GEDCOM 5.5.5 ``<XREF:...>``: ``@``, at least one alphanumeric/underscore
character, ``@``. Deliberately strict — anything containing whitespace or
punctuation between the delimiters is text that merely looks pointer-ish
(``"@unclear date@"``), not a pointer, and must not be treated as one.
"""


def is_pointer(value: str | None) -> bool:
    """Whether ``value`` is a cross-reference pointer rather than text.

    Args:
        value: A line's value as the file wrote it (``GedcomNode.value``),
            or ``None`` for a line carrying none.

    Returns:
        ``True`` only if ``value`` matches the GEDCOM xref grammar
        exactly. Text wrapped in ``@`` that isn't a valid xref — anything
        with spaces or punctuation inside, a lone ``"@"``, an empty
        ``"@@"``, or ``@@``-escaped text — is text, not a pointer.
    """
    return value is not None and _XREF_PATTERN.match(value) is not None


def decode_text(value: str | None) -> str | None:
    """A line value as the text it says: every ``@@`` read as one ``@``.

    Pairs are read left to right, as GEDCOM 5.5.5 writes them. What is
    *not* an escaped ``@`` passes through untouched, with no special
    case needed for any of it:

    - a pointer (``@I1@``) cannot contain ``@@`` — the xref grammar puts
      at least one alphanumeric between its delimiters — so it stays;
    - an escape sequence (``@#DJULIAN@``) never contains or abuts ``@@``
      (the grammar forbids both), so it survives without special-casing,
      wherever in a date it appears;
    - a lone ``@`` — forbidden in text, but common in real exports — is
      kept as the literal character, the only reading it has.
      ``piast.validation.validator.validate`` reports it.

    Args:
        value: A line's value as the file wrote it, or ``None``.

    Returns:
        The decoded text, or ``None`` when ``value`` is ``None``.
    """
    if value is None:
        return None
    return value.replace("@@", "@")


ESCAPE_SEQUENCE = r"@#[A-Za-z0-9][A-Za-z0-9 ]*@"
"""GEDCOM 5.5.5 ``escape``: ``@#``, an alphanumeric, then alphanumerics or
spaces (the space only so that ``@#DFRENCH R@`` stays legal), ``@``."""

_ESCAPE_OR_AT = re.compile(rf"({ESCAPE_SEQUENCE})|@")
"""An escape sequence (kept, group 1) or any other ``@`` (to be doubled)."""


def encode_text(text: str | None, *, keep_escapes: bool = False) -> str | None:
    """Text as GEDCOM writes it: every ``@`` doubled.

    The inverse of ``decode_text`` for text, and only for text: a value
    meant to *be* a pointer must not pass through here, or its ``@``
    delimiters are escaped into literal characters. That is the point —
    ``encode_text("@N1@")`` is the text "@N1@", not a pointer to ``@N1@``.

    Args:
        text: The text to store, or ``None``.
        keep_escapes: Leave escape sequences such as ``@#DJULIAN@`` single,
            doubling only the other ``@`` signs. For ``DATE`` values,
            where the calendar escape is part of the date grammar ("the at
            signs within such dates should not be doubled") and a date
            phrase is text. The price: a phrase that literally contains
            something shaped like an escape is taken to be one.

    Returns:
        The wire form, or ``None`` when ``text`` is ``None``.
    """
    if text is None:
        return None
    if keep_escapes:
        return _ESCAPE_OR_AT.sub(lambda match: match.group(1) or "@@", text)
    return text.replace("@", "@@")
