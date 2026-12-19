"""Generic tree node representing a single GEDCOM record line and its children."""

from __future__ import annotations

from piast.parser.line_value import decode_text


class GedcomNode:
    """A single node of the generic GEDCOM tree.

    Mirrors one GEDCOM line (``level xref_id tag value``) after CONC/CONT
    reassembly. This is the 100%-coverage engine layer: every line of a
    GEDCOM file, including non-standard ``_TAG`` extensions, becomes exactly
    one ``GedcomNode``. Typed model classes (``Individual``, ``Family``, ...)
    are built on top of this tree and each keep a reference back to their
    source node via ``raw_node``.

    Uses ``__slots__`` deliberately: at the target scale (~20k people, up to
    ~1M lines) a plain ``__dict__`` per node roughly doubles memory use, and
    fixing the attribute set now keeps the door open for that saving without
    a later breaking change.

    Attributes:
        level: Nesting depth as given in the GEDCOM line (0 for top-level
            records such as ``INDI``/``FAM``).
        xref_id: Cross-reference id (e.g. ``"@I1@"``), or ``None`` if the
            line has none.
        tag: The GEDCOM tag (e.g. ``"INDI"``, ``"NAME"``, ``"_CUSTOM"``).
        value: The line's value payload after CONC/CONT reassembly, as
            the file wrote it — a literal ``@`` in text is still the
            escape ``@@`` here (see ``text``) — or ``None`` if the line
            has no value.
        children: Direct child nodes, in document order.
        parent: The parent node, or ``None`` for a synthetic root node.
    """

    __slots__ = ("level", "xref_id", "tag", "value", "children", "parent")

    def __init__(
        self,
        level: int,
        tag: str,
        value: str | None = None,
        xref_id: str | None = None,
        parent: GedcomNode | None = None,
    ) -> None:
        """Initializes a node.

        Args:
            level: Nesting depth of the node.
            tag: The GEDCOM tag.
            value: The line's value, if any.
            xref_id: The line's cross-reference id, if any.
            parent: The parent node, if any. Not attached automatically to
                ``parent.children`` — use ``add_child`` for that.
        """
        self.level = level
        self.tag = tag
        self.value = value
        self.xref_id = xref_id
        self.parent = parent
        self.children: list[GedcomNode] = []

    @property
    def text(self) -> str | None:
        """The value as the text it says, with ``@@`` read as a literal ``@``.

        ``value`` is what the file wrote; this is what a reader of the
        file means. ``jan@@example.com`` on the wire is
        ``jan@example.com`` here. A pointer comes back unchanged, and so
        does a calendar escape such as ``@#DJULIAN@`` — neither is text.
        See ``piast.parser.line_value`` for why the tree keeps the wire
        form rather than storing this.
        """
        return decode_text(self.value)

    def add_child(self, child: GedcomNode) -> None:
        """Appends ``child`` to this node's children and sets its parent.

        Args:
            child: The node to attach. Its ``parent`` attribute is set to
                ``self``.
        """
        child.parent = self
        self.children.append(child)

    def copy(self) -> GedcomNode:
        """Returns a deep copy of this node and everything below it.

        The clone is *detached*: its ``parent`` is ``None`` even when
        this node has one, so a record can be lifted out of one document
        and grafted into another (see
        ``piast.analysis.extract.extract``) without the two trees ending
        up sharing nodes. Values are strings, so no deeper copying is
        needed for the payload itself.

        Returns:
            A new node with the same ``level``/``tag``/``value``/
            ``xref_id`` and a fresh copy of every descendant, in the same
            order.
        """
        clone = GedcomNode(self.level, self.tag, self.value, self.xref_id)
        for child in self.children:
            clone.add_child(child.copy())
        return clone

    def children_by_tag(self, tag: str) -> list[GedcomNode]:
        """Returns all direct children matching ``tag``, in document order.

        This is the primary navigation primitive: the spec allows several
        tags to repeat (e.g. multiple ``NAME`` or ``SOUR`` under an
        ``INDI``), so callers must not assume at most one match.

        Args:
            tag: The GEDCOM tag to filter direct children by.

        Returns:
            A list of matching child nodes; empty if none match.
        """
        return [child for child in self.children if child.tag == tag]

    def child_by_tag(self, tag: str) -> GedcomNode | None:
        """Returns the first direct child matching ``tag``, if any.

        Convenience wrapper around ``children_by_tag`` for tags the caller
        expects to be single-valued in practice (e.g. ``SEX``). Does not
        enforce cardinality — if the spec or the input data allows/contains
        more than one, callers that care must use ``children_by_tag``.

        Args:
            tag: The GEDCOM tag to look for among direct children.

        Returns:
            The first matching child node, or ``None`` if there is none.
        """
        for child in self.children:
            if child.tag == tag:
                return child
        return None

    def __repr__(self) -> str:
        parts = [f"level={self.level}", f"tag={self.tag!r}"]
        if self.xref_id is not None:
            parts.append(f"xref_id={self.xref_id!r}")
        if self.value is not None:
            parts.append(f"value={self.value!r}")
        return f"GedcomNode({', '.join(parts)})"
