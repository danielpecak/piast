"""Source, Repository: typed wrappers around SOUR and REPO records."""

from __future__ import annotations

from typing import cast

from piast.parser.node import GedcomNode


class Source:
    """A single bibliographic source (``SOUR`` record).

    Wraps the record's ``GedcomNode`` and exposes its most common fields
    (``AUTH``, ``TITL``, ``PUBL``, ``TEXT``) as typed properties.

    Attributes:
        raw_node: The underlying ``SOUR`` ``GedcomNode``. Read-only access
            to rare/non-standard sub-fields (``DATA``, source-repository
            citations, ...); never mutate through it directly.
    """

    def __init__(self, raw_node: GedcomNode) -> None:
        """Initializes a source wrapping ``raw_node``.

        Args:
            raw_node: The ``GedcomNode`` for this record (tag ``SOUR``).
        """
        self.raw_node = raw_node

    @property
    def xref_id(self) -> str:
        """This record's cross-reference id (e.g. ``"@S1@"``)."""
        # Guaranteed non-None: GedcomDocument only wraps top-level SOUR
        # nodes that have an xref id (see GedcomDocument.__init__).
        return cast(str, self.raw_node.xref_id)

    @property
    def author(self) -> str | None:
        """The source's ``AUTH`` (originator), or ``None`` if absent."""
        node = self.raw_node.child_by_tag("AUTH")
        return node.text if node is not None else None

    @property
    def title(self) -> str | None:
        """The source's ``TITL`` (descriptive title), or ``None`` if absent."""
        node = self.raw_node.child_by_tag("TITL")
        return node.text if node is not None else None

    @property
    def publication_facts(self) -> str | None:
        """The source's ``PUBL`` (publication facts), or ``None`` if absent."""
        node = self.raw_node.child_by_tag("PUBL")
        return node.text if node is not None else None

    @property
    def text(self) -> str | None:
        """A transcription of text from the source (``TEXT``), or ``None`` if absent."""
        node = self.raw_node.child_by_tag("TEXT")
        return node.text if node is not None else None


class Repository:
    """An archive or organization holding sources (``REPO`` record).

    Attributes:
        raw_node: The underlying ``REPO`` ``GedcomNode``. Read-only access
            to rare/non-standard sub-fields (e.g. the address structure);
            never mutate through it directly.
    """

    def __init__(self, raw_node: GedcomNode) -> None:
        """Initializes a repository wrapping ``raw_node``.

        Args:
            raw_node: The ``GedcomNode`` for this record (tag ``REPO``).
        """
        self.raw_node = raw_node

    @property
    def xref_id(self) -> str:
        """This record's cross-reference id (e.g. ``"@R1@"``)."""
        # Guaranteed non-None: GedcomDocument only wraps top-level REPO
        # nodes that have an xref id (see GedcomDocument.__init__).
        return cast(str, self.raw_node.xref_id)

    @property
    def name(self) -> str | None:
        """The repository's ``NAME``.

        ``None`` if absent — the spec marks ``REPO.NAME`` mandatory
        (``{1:1}``), but a malformed file omitting it is tolerated rather
        than raised, consistent with every other field accessor in this
        library.
        """
        node = self.raw_node.child_by_tag("NAME")
        return node.text if node is not None else None
