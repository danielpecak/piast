"""Tests for ``piast.export.dot``.

The output is text meant for another program to read, so most tests here
assert on the *statements* of the DOT source rather than on a whole-string
match: a test pinned to the exact byte layout would break on every
cosmetic change and pin nothing worth pinning. The one exception is
``test_output_is_deterministic``, where byte equality is the property
under test.
"""

from __future__ import annotations

import shutil
import subprocess

import pytest

from piast.export.dot import to_dot
from piast.model.document import GedcomDocument
from piast.model.family import Family
from piast.model.individual import Individual
from tests.conftest import BuildDocument

HEADER = [
    "0 HEAD",
    "1 GEDC",
    "2 VERS 5.5.5",
    "2 FORM LINEAGE-LINKED",
    "3 VERS 5.5.5",
    "1 CHAR UTF-8",
]


def statements(source: str) -> list[str]:
    """The DOT body, one stripped statement per entry, braces dropped."""
    return [
        line.strip()
        for line in source.splitlines()
        if line.strip() and line.strip() not in {"}", "{"}
    ]


def mentioning(source: str, needle: str) -> list[str]:
    """Every DOT statement containing ``needle``."""
    return [line for line in statements(source) if needle in line]


def node_statement(source: str, xref: str) -> str:
    """The single node statement declaring ``xref``."""
    found = [line for line in statements(source) if line.startswith(f'"{xref}" [')]
    assert len(found) == 1, f"expected one node for {xref}, got {found}"
    return found[0]


def label_of(source: str, xref: str) -> str:
    """The ``label="..."`` value of ``xref``'s node, still DOT-escaped."""
    return node_statement(source, xref).split("label=", 1)[1].split('", ', 1)[0]


def edge_list(source: str) -> list[tuple[str, str]]:
    """Every ``a -> b`` edge as a pair of unquoted node ids, in order.

    Duplicates are kept, which is the point for the deduplication tests.
    """
    found: list[tuple[str, str]] = []
    for line in statements(source):
        if "->" not in line:
            continue
        head, _, tail = line.partition("->")
        target = tail.split("[")[0].strip().rstrip(";").strip()
        found.append((head.strip().strip('"'), target.strip('"')))
    return found


def edges(source: str) -> set[tuple[str, str]]:
    """Every edge, as a set."""
    return set(edge_list(source))


def person(document: GedcomDocument, xref: str) -> Individual:
    found = document.get_typed(xref, Individual)
    assert found is not None
    return found


def family(document: GedcomDocument, xref: str) -> Family:
    found = document.get_typed(xref, Family)
    assert found is not None
    return found


class TestSkeleton:
    """The graph wrapper itself, independent of any record."""

    def test_empty_document_is_still_valid_dot(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(build_document([*HEADER, "0 TRLR"]))
        assert source.startswith("digraph")
        assert source.rstrip().endswith("}")
        assert "->" not in source

    def test_rankdir_is_passed_through(self, build_document: BuildDocument) -> None:
        source = to_dot(build_document([*HEADER, "0 TRLR"]), rankdir="LR")
        assert 'rankdir="LR"' in source

    def test_graph_name_is_escaped(self, build_document: BuildDocument) -> None:
        source = to_dot(build_document([*HEADER, "0 TRLR"]), name='ro"d')
        assert source.startswith('digraph "ro\\"d"')

    def test_output_is_deterministic(self, sample_tree: GedcomDocument) -> None:
        """Same document, same bytes — twice.

        Worth pinning because the obvious way to deduplicate edges is to
        iterate a ``set`` of xrefs, which is not deterministic across
        runs, and a drawing that reshuffles itself cannot be diffed or
        regression-tested by anyone downstream.
        """
        assert to_dot(sample_tree) == to_dot(sample_tree)

    def test_records_appear_in_document_order(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(
            build_document(
                [*HEADER, "0 @I2@ INDI", "0 @I1@ INDI", "0 @I3@ INDI", "0 TRLR"]
            )
        )
        order = [line.split('"')[1] for line in statements(source) if line.startswith('"')]
        assert order == ["@I2@", "@I1@", "@I3@"]


class TestIndividualNodes:
    """One box per person: identity, label, and the sex distinction."""

    def test_person_becomes_a_node_keyed_by_xref(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(
            build_document([*HEADER, "0 @I1@ INDI", "1 NAME Jan /Odonic/", "0 TRLR"])
        )
        assert node_statement(source, "@I1@")

    def test_surname_slashes_are_dropped_from_the_label(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(
            build_document([*HEADER, "0 @I1@ INDI", "1 NAME Jan /Odonic/", "0 TRLR"])
        )
        assert "Jan Odonic" in label_of(source, "@I1@")
        assert "/Odonic/" not in source

    def test_inner_whitespace_is_collapsed(
        self, build_document: BuildDocument
    ) -> None:
        """Stripping slashes must not leave a double space behind."""
        source = to_dot(
            build_document([*HEADER, "0 @I1@ INDI", "1 NAME Jan / Odonic /", "0 TRLR"])
        )
        assert "Jan Odonic" in label_of(source, "@I1@")

    def test_name_without_surname_slashes_survives(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(build_document([*HEADER, "0 @I1@ INDI", "1 NAME Jan", "0 TRLR"]))
        assert "Jan" in label_of(source, "@I1@")

    def test_missing_name_falls_back_to_the_xref(
        self, build_document: BuildDocument
    ) -> None:
        """A nameless record must still be identifiable in the picture."""
        source = to_dot(build_document([*HEADER, "0 @I1@ INDI", "0 TRLR"]))
        assert "@I1@" in label_of(source, "@I1@")

    def test_empty_name_value_falls_back_to_the_xref(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(build_document([*HEADER, "0 @I1@ INDI", "1 NAME", "0 TRLR"]))
        assert "@I1@" in label_of(source, "@I1@")

    def test_name_of_only_slashes_falls_back_to_the_xref(
        self, build_document: BuildDocument
    ) -> None:
        """"//" is an empty name written the long way, not a name."""
        source = to_dot(build_document([*HEADER, "0 @I1@ INDI", "1 NAME //", "0 TRLR"]))
        assert "@I1@" in label_of(source, "@I1@")

    def test_only_the_first_name_is_drawn(self, build_document: BuildDocument) -> None:
        """The spec allows several NAME lines; a box has room for one.

        Consistent with ``Individual.name``, which also takes the first.
        """
        source = to_dot(
            build_document(
                [
                    *HEADER,
                    "0 @I1@ INDI",
                    "1 NAME Jan /Odonic/",
                    "1 NAME Ioannes /Odonic/",
                    "0 TRLR",
                ]
            )
        )
        assert "Jan Odonic" in source
        assert "Ioannes" not in source

    @pytest.mark.parametrize(
        ("sex_lines", "expected"),
        [
            (["1 SEX M"], "box"),
            (["1 SEX F"], "ellipse"),
            (["1 SEX U"], "octagon"),
            (["1 SEX X"], "octagon"),
            ([], "octagon"),
        ],
    )
    def test_shape_encodes_sex(
        self, build_document: BuildDocument, sex_lines: list[str], expected: str
    ) -> None:
        """Shape, not colour, carries sex — it survives greyscale printing.

        Unknown and absent SEX deliberately look the same: the file is
        equally silent in both cases.
        """
        source = to_dot(build_document([*HEADER, "0 @I1@ INDI", *sex_lines, "0 TRLR"]))
        assert f"shape={expected}" in node_statement(source, "@I1@")

    def test_lowercase_sex_is_understood(self, build_document: BuildDocument) -> None:
        source = to_dot(build_document([*HEADER, "0 @I1@ INDI", "1 SEX f", "0 TRLR"]))
        assert "shape=ellipse" in node_statement(source, "@I1@")


class TestLifespan:
    """The second label line, and the ways a date can be incomplete."""

    def test_full_dates_become_a_year_range(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(
            build_document(
                [
                    *HEADER,
                    "0 @I1@ INDI",
                    "1 BIRT",
                    "2 DATE 1 JAN 1901",
                    "1 DEAT",
                    "2 DATE 3 MAR 1975",
                    "0 TRLR",
                ]
            )
        )
        assert "1901–1975" in label_of(source, "@I1@")

    def test_birth_only_leaves_the_death_side_open(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(
            build_document([*HEADER, "0 @I1@ INDI", "1 BIRT", "2 DATE 1901", "0 TRLR"])
        )
        assert "1901–" in label_of(source, "@I1@")

    def test_death_only_leaves_the_birth_side_open(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(
            build_document([*HEADER, "0 @I1@ INDI", "1 DEAT", "2 DATE 1975", "0 TRLR"])
        )
        assert "–1975" in label_of(source, "@I1@")

    def test_no_dates_means_no_second_line(self, build_document: BuildDocument) -> None:
        """No dates must give a one-line label, not a dangling dash."""
        source = to_dot(
            build_document([*HEADER, "0 @I1@ INDI", "1 NAME Jan /Odonic/", "0 TRLR"])
        )
        assert "\\n" not in label_of(source, "@I1@")
        assert "–" not in label_of(source, "@I1@")

    def test_approximate_date_keeps_its_qualifier(
        self, build_document: BuildDocument
    ) -> None:
        """ABT 1943 must not be silently redrawn as a firm 1943.

        Same rule as ``format_date_value``: degrade to what the file
        actually says rather than guess a precision it does not have.
        """
        source = to_dot(
            build_document(
                [*HEADER, "0 @I1@ INDI", "1 BIRT", "2 DATE ABT 1943", "0 TRLR"]
            )
        )
        assert "ABT 1943" in label_of(source, "@I1@")

    def test_unparseable_date_is_shown_as_written(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(
            build_document(
                [
                    *HEADER,
                    "0 @I1@ INDI",
                    "1 BIRT",
                    "2 DATE sometime after the war",
                    "0 TRLR",
                ]
            )
        )
        assert "sometime after the war" in label_of(source, "@I1@")

    def test_birth_event_without_a_date_adds_nothing(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(
            build_document(
                [
                    *HEADER,
                    "0 @I1@ INDI",
                    "1 NAME Jan /Odonic/",
                    "1 BIRT",
                    "2 PLAC Krakow",
                    "0 TRLR",
                ]
            )
        )
        assert "\\n" not in label_of(source, "@I1@")


class TestEscaping:
    """Data must never be able to alter the structure of the output."""

    def test_quotes_in_a_name_are_escaped(self, build_document: BuildDocument) -> None:
        source = to_dot(
            build_document(
                [*HEADER, "0 @I1@ INDI", '1 NAME Jan "Janek" /Odonic/', "0 TRLR"]
            )
        )
        assert '\\"Janek\\"' in label_of(source, "@I1@")

    def test_backslash_in_a_name_is_escaped(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(
            build_document(
                [*HEADER, "0 @I1@ INDI", "1 NAME Jan /Odonic\\Chrobry/", "0 TRLR"]
            )
        )
        assert "Odonic\\\\Chrobry" in label_of(source, "@I1@")

    def test_injected_dot_syntax_stays_inside_the_label(
        self, build_document: BuildDocument
    ) -> None:
        """A name crafted to close the label and declare its own nodes."""
        source = to_dot(
            build_document(
                [*HEADER, "0 @I1@ INDI", '1 NAME x"]; "evil" [label="pwned', "0 TRLR"]
            )
        )
        assert len(mentioning(source, "evil")) == 1
        assert "->" not in source


class TestFamilyNodes:
    """Marriage as a node of its own — the shape decision for this export."""

    def test_family_gets_its_own_node(self, sample_tree: GedcomDocument) -> None:
        assert node_statement(to_dot(sample_tree), "@F1@")

    def test_family_node_carries_no_label(
        self, build_document: BuildDocument
    ) -> None:
        """It is a joint, not a record — a labelled dot would read as a person."""
        source = to_dot(build_document([*HEADER, "0 @F1@ FAM", "0 TRLR"]))
        assert 'label=""' in node_statement(source, "@F1@")

    def test_spouse_edges_are_undirected_and_child_edges_are_not(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(
            build_document(
                [
                    *HEADER,
                    "0 @I1@ INDI",
                    "0 @I2@ INDI",
                    "0 @I3@ INDI",
                    "0 @F1@ FAM",
                    "1 HUSB @I1@",
                    "1 WIFE @I2@",
                    "1 CHIL @I3@",
                    "0 TRLR",
                ]
            )
        )
        assert "dir=none" in mentioning(source, '"@I1@" -> "@F1@"')[0]
        assert "dir=none" not in mentioning(source, '"@F1@" -> "@I3@"')[0]

    def test_spouses_point_at_the_family_and_children_away_from_it(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(
            build_document(
                [
                    *HEADER,
                    "0 @I1@ INDI",
                    "0 @I2@ INDI",
                    "0 @I3@ INDI",
                    "0 @F1@ FAM",
                    "1 HUSB @I1@",
                    "1 WIFE @I2@",
                    "1 CHIL @I3@",
                    "0 TRLR",
                ]
            )
        )
        assert edges(source) == {("@I1@", "@F1@"), ("@I2@", "@F1@"), ("@F1@", "@I3@")}

    def test_siblings_are_joined_even_with_no_parents_recorded(
        self, build_document: BuildDocument
    ) -> None:
        """A FAM holding only CHIL lines is the norm in parish records.

        Without a family node the two children would be drawn as
        unrelated — exactly the case the shape decision exists for.
        """
        source = to_dot(
            build_document(
                [
                    *HEADER,
                    "0 @I1@ INDI",
                    "0 @I2@ INDI",
                    "0 @F1@ FAM",
                    "1 CHIL @I1@",
                    "1 CHIL @I2@",
                    "0 TRLR",
                ]
            )
        )
        assert edges(source) == {("@F1@", "@I1@"), ("@F1@", "@I2@")}

    def test_two_marriages_keep_their_children_apart(
        self, build_document: BuildDocument
    ) -> None:
        """The reason family nodes were chosen over person-to-person edges."""
        source = to_dot(
            build_document(
                [
                    *HEADER,
                    "0 @I1@ INDI",
                    "0 @I2@ INDI",
                    "0 @I3@ INDI",
                    "0 @I4@ INDI",
                    "0 @I5@ INDI",
                    "0 @F1@ FAM",
                    "1 HUSB @I1@",
                    "1 WIFE @I2@",
                    "1 CHIL @I4@",
                    "0 @F2@ FAM",
                    "1 HUSB @I1@",
                    "1 WIFE @I3@",
                    "1 CHIL @I5@",
                    "0 TRLR",
                ]
            )
        )
        found = edges(source)
        assert {("@F1@", "@I4@"), ("@F2@", "@I5@")} <= found
        assert ("@F1@", "@I5@") not in found
        assert ("@F2@", "@I4@") not in found

    def test_a_person_listed_twice_gets_one_edge(
        self, build_document: BuildDocument
    ) -> None:
        """Corrupt data must not thicken the picture.

        A record naming the same child twice describes one tie, and
        ``FamilyGraph`` reads it the same way — so the drawing and a
        graph query agree about what is connected to what.
        """
        source = to_dot(
            build_document(
                [
                    *HEADER,
                    "0 @I1@ INDI",
                    "0 @F1@ FAM",
                    "1 CHIL @I1@",
                    "1 CHIL @I1@",
                    "0 TRLR",
                ]
            )
        )
        assert edge_list(source) == [("@F1@", "@I1@")]

    def test_spouse_who_is_also_listed_as_child_keeps_both_edges(
        self, build_document: BuildDocument
    ) -> None:
        """Deduplication is per direction, not per pair of records.

        Nonsense data — but the two edges point opposite ways and say
        different things, so collapsing them would mean picking which
        half of the contradiction to show. ``FamilyGraph`` does collapse
        this pair, because there a tie has to be one cuttable thing; the
        divergence is deliberate and documented on ``_edges``.
        """
        source = to_dot(
            build_document(
                [
                    *HEADER,
                    "0 @I1@ INDI",
                    "0 @F1@ FAM",
                    "1 HUSB @I1@",
                    "1 CHIL @I1@",
                    "0 TRLR",
                ]
            )
        )
        assert edges(source) == {("@I1@", "@F1@"), ("@F1@", "@I1@")}


class TestDanglingPointers:
    """A pointer with no record must not conjure a person into the picture.

    Graphviz declares an unknown node on first mention, so an edge to a
    missing xref would silently draw an empty box that looks like a
    person nobody entered — the graphical form of the silent-data-loss
    bug class this project has hit before.

    The guarantee is the model layer's: ``husband``/``wife``/``children``
    resolve through the xref map and drop what they cannot find, so
    ``to_dot`` has no guard of its own to test (one was written, and
    mutation testing showed it could never fire). These tests stay
    because the property is worth pinning end to end wherever it is
    enforced — if the model ever starts handing back unresolved
    pointers, they are what says so.
    """

    def test_missing_child_record_draws_no_edge(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(build_document([*HEADER, "0 @F1@ FAM", "1 CHIL @I99@", "0 TRLR"]))
        assert "@I99@" not in source
        assert "->" not in source

    def test_missing_spouse_record_draws_no_edge(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(build_document([*HEADER, "0 @F1@ FAM", "1 HUSB @I99@", "0 TRLR"]))
        assert "@I99@" not in source

    def test_person_pointing_at_a_missing_family_draws_no_edge(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(build_document([*HEADER, "0 @I1@ INDI", "1 FAMS @F99@", "0 TRLR"]))
        assert "@F99@" not in source
        assert "->" not in source

    def test_pointer_to_the_wrong_record_type_draws_no_edge(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(
            build_document(
                [
                    *HEADER,
                    "0 @N1@ NOTE just a note",
                    "0 @F1@ FAM",
                    "1 CHIL @N1@",
                    "0 TRLR",
                ]
            )
        )
        assert "->" not in source


class TestHighlight:
    """Marking a subset — how a relationship path is shown."""

    def test_highlighted_person_differs_from_the_rest(
        self, sample_tree: GedcomDocument
    ) -> None:
        source = to_dot(sample_tree, highlight=[person(sample_tree, "@I1@")])
        assert "penwidth" in node_statement(source, "@I1@")
        assert "penwidth" not in node_statement(source, "@I6@")

    def test_highlighting_accepts_a_family(self, sample_tree: GedcomDocument) -> None:
        source = to_dot(sample_tree, highlight=[family(sample_tree, "@F1@")])
        assert "penwidth" in node_statement(source, "@F1@")

    def test_edges_between_highlighted_nodes_are_marked_too(
        self, sample_tree: GedcomDocument
    ) -> None:
        """A path is only readable if its edges are drawn as one chain."""
        source = to_dot(
            sample_tree,
            highlight=[person(sample_tree, "@I1@"), family(sample_tree, "@F1@")],
        )
        assert "penwidth" in mentioning(source, '"@F1@" -> "@I1@"')[0]
        assert "penwidth" not in mentioning(source, '"@F1@" -> "@I6@"')[0]

    def test_edge_with_only_one_end_highlighted_stays_plain(
        self, sample_tree: GedcomDocument
    ) -> None:
        """Otherwise every edge leaving the path would look like the path."""
        source = to_dot(sample_tree, highlight=[person(sample_tree, "@I1@")])
        assert "penwidth" not in mentioning(source, '"@F1@" -> "@I1@"')[0]

    def test_highlighting_nothing_leaves_every_node_plain(
        self, sample_tree: GedcomDocument
    ) -> None:
        assert "penwidth" not in to_dot(sample_tree)

    def test_highlighting_a_record_outside_the_document_is_ignored(
        self, sample_tree: GedcomDocument, build_document: BuildDocument
    ) -> None:
        """Drawing an extract while highlighting a path found in the full
        file must not fail, and must not draw the absent people."""
        other = build_document([*HEADER, "0 @I99@ INDI", "1 NAME Nikt /Obcy/", "0 TRLR"])
        source = to_dot(sample_tree, highlight=[person(other, "@I99@")])
        assert "@I99@" not in source
        assert "penwidth" not in source


class TestCustomLabel:
    """The escape hatch for callers who want their own text in the box."""

    def test_label_callable_replaces_the_default(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(
            build_document([*HEADER, "0 @I1@ INDI", "1 NAME Jan /Odonic/", "0 TRLR"]),
            label=lambda p: f"id {p.xref_id}",
        )
        assert "id @I1@" in label_of(source, "@I1@")
        assert "Jan Odonic" not in source

    def test_label_callable_output_is_escaped(
        self, build_document: BuildDocument
    ) -> None:
        """A caller's string is data too, and gets the same treatment."""
        source = to_dot(
            build_document([*HEADER, "0 @I1@ INDI", "0 TRLR"]),
            label=lambda p: 'a"]; "evil" [x="',
        )
        assert len(mentioning(source, "evil")) == 1

    def test_label_callable_may_return_empty(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(
            build_document([*HEADER, "0 @I1@ INDI", "0 TRLR"]), label=lambda p: ""
        )
        assert 'label=""' in node_statement(source, "@I1@")

    def test_label_callable_newline_becomes_a_line_break(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(
            build_document([*HEADER, "0 @I1@ INDI", "0 TRLR"]),
            label=lambda p: "top\nbottom",
        )
        assert "top\\nbottom" in label_of(source, "@I1@")

    def test_label_callable_is_not_applied_to_families(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(
            build_document([*HEADER, "0 @F1@ FAM", "0 TRLR"]), label=lambda p: "PERSON"
        )
        assert "PERSON" not in source


@pytest.mark.skipif(shutil.which("dot") is None, reason="needs the graphviz binary")
class TestGraphvizAccepts:
    """The only tests that prove the output is valid DOT, not merely plausible."""

    def _run(self, source: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["dot", "-Tsvg"], input=source, capture_output=True, text=True, check=False
        )

    def test_real_graphviz_parses_the_sample_tree(
        self, sample_tree: GedcomDocument
    ) -> None:
        result = self._run(to_dot(sample_tree))
        assert result.returncode == 0, result.stderr
        assert "<svg" in result.stdout

    def test_real_graphviz_parses_hostile_names(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(
            build_document(
                [
                    *HEADER,
                    "0 @I1@ INDI",
                    '1 NAME q"]; digraph { a -> b } //',
                    "0 @I2@ INDI",
                    '1 NAME back\\slash and "quotes" /Chrobry/',
                    "0 TRLR",
                ]
            )
        )
        result = self._run(source)
        assert result.returncode == 0, result.stderr

    def test_polish_characters_survive_the_round_trip(
        self, build_document: BuildDocument
    ) -> None:
        source = to_dot(
            build_document(
                [*HEADER, "0 @I1@ INDI", "1 NAME Kunegunda /Łokietkówna/", "0 TRLR"]
            )
        )
        result = self._run(source)
        assert result.returncode == 0, result.stderr
        assert "Kunegunda" in result.stdout
