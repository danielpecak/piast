"""Note: the typed wrapper around a NOTE record or inline NOTE_STRUCTURE value."""

from __future__ import annotations

from piast.parser.node import GedcomNode


class Note:
    """A single note (``NOTE_STRUCTURE``).

    GEDCOM 5.5.5's ``NOTE_STRUCTURE`` has two forms: a pointer to a
    top-level ``NOTE`` record (``n NOTE <XREF:NOTE>``), or inline text
    directly on the ``NOTE`` line (``n NOTE <USER_TEXT>``). This class
    wraps whichever ``GedcomNode`` actually carries the text — the
    top-level record's own node when resolved via a pointer, or the
    inline node itself otherwise — so ``text`` reads the same either way.

    Attributes:
        raw_node: The underlying ``NOTE`` ``GedcomNode``. Read-only access
            to rare/non-standard sub-fields; never mutate through it
            directly.
    """

    def __init__(self, raw_node: GedcomNode) -> None:
        """Initializes a note wrapping ``raw_node``.

        Args:
            raw_node: The ``GedcomNode`` for this note (tag ``NOTE``) —
                either a top-level record or an inline sub-structure.
        """
        self.raw_node = raw_node

    @property
    def xref_id(self) -> str | None:
        """This note's cross-reference id (e.g. ``"@N1@"``), or ``None`` for an inline note."""
        return self.raw_node.xref_id

    @property
    def text(self) -> str | None:
        """The note's text, or ``None`` if the ``NOTE`` line carries no value."""
        return self.raw_node.text
