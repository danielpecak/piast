"""The only code that writes to the tree on behalf of the typed layer.

Every setter on ``Individual``/``Family``/``Event`` and every
``GedcomDocument.add_*`` changes the tree through these functions and
nothing else. That is the design decision "mutations only through
methods" made concrete: the day a cache appears (memoized
``ancestors()``, a lazily built typed layer), invalidating it is a change
to this module, not a hunt through every setter. Until then nothing is
cached, so there is nothing to invalidate — and no hook that does
nothing.

These are tree primitives, deliberately ignorant of what a tag means.
Escaping text (``@`` as ``@@``), keeping links two-sided and refusing
bad values are the callers' business; here a value is whatever the line
should hold on the wire.
"""

from __future__ import annotations

from collections.abc import Callable

from piast.parser.node import GedcomNode


def insert_child(
    parent: GedcomNode, tag: str, value: str | None = None, *, xref_id: str | None = None
) -> GedcomNode:
    """Adds a new line under ``parent`` and returns it.

    A new line joins its own kind: it goes right after the last sibling
    with the same tag, so a new ``CHIL`` lands among the other children and
    a new ``INDI`` among the other individuals. A tag the parent has never
    had goes last — but never after a ``TRLR``, which ends the file.

    Args:
        parent: The node to add under.
        tag: The new line's tag.
        value: Its value, already in wire form, or ``None``.
        xref_id: Its cross-reference id, for a new top-level record.

    Returns:
        The new node, attached and with its level set.
    """
    node = GedcomNode(level=parent.level + 1, tag=tag, value=value, xref_id=xref_id)
    node.parent = parent
    siblings = parent.children
    position = len(siblings)
    for index in range(len(siblings) - 1, -1, -1):
        if siblings[index].tag == tag:
            position = index + 1
            break
    else:
        if siblings and siblings[-1].tag == "TRLR":
            position -= 1
    siblings.insert(position, node)
    return node


def set_field(parent: GedcomNode, tag: str, value: str | None) -> GedcomNode | None:
    """Gives ``parent`` exactly the ``tag`` line its getter will read.

    - a value overwrites the **first** ``tag`` line in place, or creates
      one (see ``insert_child``) when there is none; further duplicates
      are left alone;
    - a value that differs from the old one takes the old line's
      subordinates with it, since they described the old value (a ``MAP``
      under a ``PLAC`` locates that place, not whatever replaces it);
      writing the same value back changes nothing at all;
    - ``None`` removes **every** ``tag`` line — removing only the first
      would let a duplicate surface as the getter's answer.

    Args:
        parent: The node owning the line.
        tag: The line's tag.
        value: The new value in wire form, or ``None`` for absent.

    Returns:
        The line now holding ``value``, or ``None`` when it was removed.
    """
    if value is None:
        remove_children(parent, tag)
        return None
    node = parent.child_by_tag(tag)
    if node is None:
        return insert_child(parent, tag, value)
    if node.value != value:
        node.value = value
        retain_children(node, lambda _: False)
    return node


def remove_children(parent: GedcomNode, tag: str, value: str | None = None) -> None:
    """Removes every ``tag`` line under ``parent`` (only those equal to ``value``, if given).

    Args:
        parent: The node to remove from.
        tag: The tag of the lines to remove.
        value: When given, only lines whose wire value equals it go; a
            pointer is removed this way without touching other pointers
            under the same tag.
    """
    retain_children(
        parent,
        lambda child: child.tag != tag or (value is not None and child.value != value),
    )


def retain_children(parent: GedcomNode, keep: Callable[[GedcomNode], bool]) -> None:
    """Keeps the lines under ``parent`` that ``keep`` accepts, in order; detaches the rest.

    Args:
        parent: The node to filter.
        keep: Whether a direct child stays.
    """
    kept: list[GedcomNode] = []
    for child in parent.children:
        if keep(child):
            kept.append(child)
        else:
            child.parent = None
    parent.children = kept


def require_value(value: str | None, field: str) -> None:
    """Refuses an empty string where a setter takes ``str | None``.

    An empty value cannot be written: the line comes out as ``2 DATE``
    with nothing after the tag and reads back as no value at all, so the
    setter's getter would not return what was set. ``None`` is how a
    caller says "absent".

    Args:
        value: The value a setter was given.
        field: What it is, for the error message (``"date"``, ``"place"``).

    Raises:
        ValueError: If ``value`` is ``""``.
    """
    if value == "":
        raise ValueError(f"empty {field}; pass None to remove it")


def set_value(node: GedcomNode, value: str | None) -> None:
    """Replaces ``node``'s value, leaving its subordinates as they are.

    Args:
        node: The line to change.
        value: The new value in wire form, or ``None``.
    """
    node.value = value
