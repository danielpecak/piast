"""Media: the typed wrapper around an OBJE (multimedia) record."""

from __future__ import annotations

from typing import cast

from piast.parser.node import GedcomNode


class Media:
    """A single multimedia file reference (``OBJE`` record).

    GEDCOM 5.5.5 allows exactly one file per ``OBJE`` record (unlike
    5.5.1, which allowed several) — ``FILE``, and its ``FORM``/``TITL``
    sub-fields, sit one level under the record itself.

    Attributes:
        raw_node: The underlying ``OBJE`` ``GedcomNode``. Read-only access
            to rare/non-standard sub-fields; never mutate through it
            directly.
    """

    def __init__(self, raw_node: GedcomNode) -> None:
        """Initializes a media reference wrapping ``raw_node``.

        Args:
            raw_node: The ``GedcomNode`` for this record (tag ``OBJE``).
        """
        self.raw_node = raw_node

    @property
    def xref_id(self) -> str:
        """This record's cross-reference id (e.g. ``"@O1@"``)."""
        # Guaranteed non-None: GedcomDocument only wraps top-level OBJE
        # nodes that have an xref id (see GedcomDocument.__init__).
        return cast(str, self.raw_node.xref_id)

    @property
    def file(self) -> str | None:
        """The referenced file's path/reference (``FILE``), or ``None`` if absent."""
        node = self.raw_node.child_by_tag("FILE")
        return node.text if node is not None else None

    @property
    def format(self) -> str | None:
        """The file's format (``FILE.FORM``, e.g. ``"jpeg"``), or ``None`` if absent."""
        file_node = self.raw_node.child_by_tag("FILE")
        if file_node is None:
            return None
        form_node = file_node.child_by_tag("FORM")
        return form_node.text if form_node is not None else None

    @property
    def title(self) -> str | None:
        """The file's descriptive title (``FILE.TITL``), or ``None`` if absent."""
        file_node = self.raw_node.child_by_tag("FILE")
        if file_node is None:
            return None
        titl_node = file_node.child_by_tag("TITL")
        return titl_node.text if titl_node is not None else None
