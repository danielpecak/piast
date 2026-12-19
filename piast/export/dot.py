"""Drawing a document as a Graphviz DOT graph.

Produces text, not pictures — ``piast.export.render`` turns the text into
SVG or PNG by handing it to Graphviz. Splitting the two keeps this half
pure: it needs nothing installed, always answers the same string for the
same document, and can be tested without a rendering engine anywhere in
sight.

**Marriages are drawn as nodes of their own**, the way ``FamilyGraph``
models them, rather than as edges from parent straight to child. The
extra dot costs some clarity in a plain ancestor chart and buys back the
three cases that a person-to-person drawing cannot state at all: which
of two marriages a child belongs to, that two people are half-siblings
rather than full ones, and that a ``FAM`` holding nothing but ``CHIL``
lines — the normal shape of a parish record whose parents are unknown —
still ties those children together.

Which people appear is not this module's decision. ``piast.analysis``
selects them (``direct_ancestors``, ``hourglass``, a path from
``FamilyGraph.shortest_path``) and ``extract`` turns a selection into a
document; this draws whatever document it is handed::

    from piast.analysis.extract import extract
    from piast.analysis.subset import hourglass
    from piast.export.dot import to_dot
    from piast.export.render import render

    subset = hourglass(proband, ancestors=3, descendants=3)
    render(to_dot(extract(document, subset)), "hourglass.svg")
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from piast.export.labels import display_name, lifespan
from piast.model.document import GedcomDocument
from piast.model.family import Family
from piast.model.individual import Individual

_SHAPE_BY_SEX = {"M": "box", "F": "ellipse"}
"""Shape carries sex, colour does not.

A shape survives greyscale printing and colour-blind readers, which the
conventional blue/pink pair does not, and it leaves fill and pen free to
mean one single other thing — see ``_HIGHLIGHT``.
"""

_SHAPE_UNKNOWN = "octagon"
"""For ``SEX U``, an unrecognised value, and no ``SEX`` line at all.

The three are drawn alike on purpose: the file is equally silent about
which of them applies.
"""

_HIGHLIGHT = 'penwidth=2.0, color="#b8860b"'
"""How a highlighted node or edge differs from a plain one."""


def to_dot(
    document: GedcomDocument,
    *,
    highlight: Iterable[Individual | Family] = (),
    label: Callable[[Individual], str] | None = None,
    rankdir: str = "TB",
    name: str = "family",
) -> str:
    """Renders ``document`` as Graphviz DOT source.

    Every individual becomes a node, every family a small unlabelled
    joint; spouses are joined to their family by an undirected edge and
    children by an arrow leading away from it, so generations read down
    the page.

    A pointer that does not resolve draws nothing at all. This matters
    more than it sounds: Graphviz declares a node the first time it is
    named, so an edge to a missing xref would silently draw an empty box
    that a reader takes for a person somebody forgot to name.

    Args:
        document: The records to draw — typically the result of
            ``piast.analysis.extract.extract``, since a whole file of any
            size draws as an unreadable mat.
        highlight: Records to pick out, and the way a relationship path
            is shown; an edge is picked out only when *both* its ends
            are. Matched **by xref id**, not by object identity, because
            ``extract`` returns copies: the people naming a path are
            found in the original document, while the drawing is made
            from the extract. Records not present in ``document`` are
            ignored rather than drawn.
        label: Text for a person's box, replacing the default of name
            plus lifespan. Return value is escaped like any other data,
            and ``\\n`` in it becomes a line break. Families are never
            passed to it — they are joints, not records.
        rankdir: Graphviz layout direction: ``"TB"`` (the default, oldest
            generation at the top), ``"LR"``, ``"BT"`` or ``"RL"``.
        name: The graph's name in the DOT source.

    Returns:
        DOT source, ending in a newline. Identical for identical input —
        nothing here iterates a set — so two renderings can be diffed.
    """
    marked = {record.xref_id for record in highlight}
    label_of = label if label is not None else _default_label

    out = [
        f"digraph {_quoted(name)} {{",
        f"  rankdir={_quoted(rankdir)};",
        '  node [fontname="Helvetica", fontsize=10];',
        "  edge [arrowsize=0.7];",
    ]

    for person in document.individuals:
        attributes = [
            f"label={_quoted(label_of(person))}",
            f"shape={_shape_for(person)}",
        ]
        if person.xref_id in marked:
            attributes.append(_HIGHLIGHT)
        out.append(f"  {_quoted(person.xref_id)} [{', '.join(attributes)}];")

    for family in document.families:
        attributes = ['label=""', "shape=point", "width=0.12"]
        if family.xref_id in marked:
            attributes.append(_HIGHLIGHT)
        out.append(f"  {_quoted(family.xref_id)} [{', '.join(attributes)}];")

    out.extend(_edges(document, marked))
    out.append("}")
    return "\n".join(out) + "\n"


def _edges(document: GedcomDocument, marked: set[str]) -> list[str]:
    """Every membership edge, spouses first within each family.

    Deduplicated per *direction*, not per membership: a record naming the
    same child twice describes one tie and gets one arrow, but somebody
    listed as both spouse and child of one family gets both edges. The
    two point opposite ways and say different things, so collapsing them
    would mean choosing which half of a contradiction to show — and a
    drawing's job is to show the file, including where the file is wrong.

    ``FamilyGraph`` deduplicates the same pair down to a single tie
    instead, because there "cutting this tie" has to have one meaning.
    Different question, different rule.

    No edge can name a record that has no node, because ``husband``,
    ``wife`` and ``children`` resolve through the document's xref map and
    drop what they cannot find — the same map ``individuals`` is built
    from. That is worth stating rather than re-checking here: an edge to
    an unknown xref would make Graphviz declare the node on the spot and
    draw an empty box that reads as a person nobody got round to naming.
    """
    out: list[str] = []
    for family in document.families:
        drawn: set[tuple[str, bool]] = set()
        spouses = (spouse for spouse in (family.husband, family.wife) if spouse)
        members = [(spouse, True) for spouse in spouses]
        members += [(child, False) for child in family.children]
        for member, is_spouse in members:
            if (member.xref_id, is_spouse) in drawn:
                continue
            drawn.add((member.xref_id, is_spouse))
            out.append(_edge(family, member, is_spouse, marked))
    return out


def _edge(
    family: Family, member: Individual, is_spouse: bool, marked: set[str]
) -> str:
    """One membership edge, pointing into the family or out of it."""
    attributes = ["dir=none"] if is_spouse else []
    if family.xref_id in marked and member.xref_id in marked:
        attributes.append(_HIGHLIGHT)
    ends = (
        (member.xref_id, family.xref_id) if is_spouse else (family.xref_id, member.xref_id)
    )
    statement = f"  {_quoted(ends[0])} -> {_quoted(ends[1])}"
    return f"{statement} [{', '.join(attributes)}];" if attributes else f"{statement};"


def _shape_for(person: Individual) -> str:
    """The node shape standing for ``person``'s ``SEX``."""
    sex = (person.sex or "").strip().upper()
    return _SHAPE_BY_SEX.get(sex, _SHAPE_UNKNOWN)


def _default_label(person: Individual) -> str:
    """Name on the first line, lifespan on the second when there is one."""
    span = lifespan(person)
    name = display_name(person)
    return f"{name}\n{span}" if span else name


def _escaped(text: str) -> str:
    """Makes ``text`` safe to sit inside a double-quoted DOT string.

    Backslash first, or the escapes introduced below would themselves be
    escaped. Newlines become DOT's ``\\n`` line break rather than a raw
    newline, so a multi-line value cannot break out of the statement it
    belongs to.
    """
    return (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\n", "\\n")
    )


def _quoted(text: str) -> str:
    """``text`` as a quoted, escaped DOT string."""
    return f'"{_escaped(text)}"'
