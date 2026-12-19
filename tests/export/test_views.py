"""The three drawings this export exists for, end to end.

``to_dot`` draws a document, and ``piast.analysis`` decides which one, so
the useful behaviour lives in the composition rather than in either half.
These tests pin the three pipelines a caller actually writes: a pedigree,
an hourglass, and the path between two people.
"""

from __future__ import annotations

from piast.analysis.extract import extract
from piast.analysis.graph import FamilyGraph
from piast.analysis.subset import direct_ancestors, hourglass
from piast.export.dot import to_dot
from piast.model.document import GedcomDocument
from piast.model.individual import Individual
from tests.export.test_dot import edges, node_statement, statements


def person(document: GedcomDocument, xref: str) -> Individual:
    found = document.get_typed(xref, Individual)
    assert found is not None
    return found


def drawn(source: str) -> set[str]:
    """Every record that got a node, by xref."""
    return {
        line.split('"')[1]
        for line in statements(source)
        if line.startswith('"') and "->" not in line
    }


class TestPedigree:
    """Ancestors only — the classic chart."""

    def test_ancestors_are_drawn_and_collaterals_are_not(
        self, sample_tree: GedcomDocument
    ) -> None:
        proband = person(sample_tree, "@I1@")
        source = to_dot(extract(sample_tree, direct_ancestors(proband)))
        people = drawn(source)
        assert {"@I1@", "@I2@", "@I3@", "@I4@", "@I5@"} <= people
        assert "@I6@" not in people, "sister is not an ancestor"
        assert "@I8@" not in people, "son is not an ancestor"

    def test_generation_limit_reaches_the_drawing(
        self, sample_tree: GedcomDocument
    ) -> None:
        proband = person(sample_tree, "@I1@")
        source = to_dot(extract(sample_tree, direct_ancestors(proband, 1)))
        assert "@I4@" not in drawn(source), "grandparent is two steps up"

    def test_blood_only_pedigree_drops_the_adoptive_line(
        self, sample_tree: GedcomDocument
    ) -> None:
        """``@I11@`` is Jan's adoptive father, through ``PEDI adopted``."""
        proband = person(sample_tree, "@I1@")
        source = to_dot(
            extract(sample_tree, direct_ancestors(proband, pedigree={"birth"}))
        )
        assert "@I11@" not in drawn(source)

    def test_a_parent_still_connects_through_a_family_node(
        self, sample_tree: GedcomDocument
    ) -> None:
        """The chart is only a chart if the boxes are joined up."""
        proband = person(sample_tree, "@I1@")
        source = to_dot(extract(sample_tree, direct_ancestors(proband, 1)))
        assert ("@F1@", "@I1@") in edges(source)
        assert ("@I2@", "@F1@") in edges(source)


class TestHourglass:
    """Ancestors above, descendants below, one person in the middle."""

    def test_both_directions_are_drawn(self, sample_tree: GedcomDocument) -> None:
        proband = person(sample_tree, "@I1@")
        source = to_dot(extract(sample_tree, hourglass(proband)))
        people = drawn(source)
        assert "@I2@" in people, "father, upward"
        assert "@I8@" in people, "son, downward"
        assert "@I10@" in people, "grandson, further down"

    def test_spouse_is_absent_and_says_so_in_the_drawing(
        self, sample_tree: GedcomDocument
    ) -> None:
        """A documented property of ``hourglass``, visible here.

        The proband's wife is neither an ancestor nor a descendant, so
        the son hangs off a family node with one parent — which is what
        the file's shape implies once she is left out.
        """
        proband = person(sample_tree, "@I1@")
        source = to_dot(extract(sample_tree, hourglass(proband)))
        assert "@I7@" not in drawn(source)
        assert ("@I1@", "@F3@") in edges(source)
        assert ("@F3@", "@I8@") in edges(source)

    def test_separate_limits_each_direction(
        self, sample_tree: GedcomDocument
    ) -> None:
        proband = person(sample_tree, "@I1@")
        source = to_dot(
            extract(
                sample_tree,
                hourglass(proband, ancestor_generations=1, descendant_generations=1),
            )
        )
        people = drawn(source)
        assert "@I2@" in people
        assert "@I4@" not in people, "grandparent, two up"
        assert "@I10@" not in people, "grandchild, two down"


class TestRelationshipPath:
    """How two people connect, with the connection picked out."""

    def _path_records(
        self, document: GedcomDocument, left: Individual, right: Individual
    ) -> tuple[list[Individual], list[object]]:
        steps = FamilyGraph(document).shortest_path(left, right)
        assert steps is not None
        return [left, *(step.person for step in steps)], [
            step.family for step in steps
        ]

    def test_everyone_on_the_path_is_drawn_and_highlighted(
        self, sample_tree: GedcomDocument
    ) -> None:
        left, right = person(sample_tree, "@I6@"), person(sample_tree, "@I10@")
        people, families = self._path_records(sample_tree, left, right)
        source = to_dot(extract(sample_tree, people), highlight=[*people, *families])
        for member in people:
            assert "penwidth" in node_statement(source, member.xref_id)

    def test_highlight_survives_extract_making_copies(
        self, sample_tree: GedcomDocument
    ) -> None:
        """The pipeline's one sharp edge, and why highlight matches on xref.

        The path is found in the original document; the drawing is made
        from the extract, whose ``Individual`` objects are different
        Python objects wrapping copied nodes. Matching on identity would
        leave every path unmarked while looking like it worked.
        """
        left, right = person(sample_tree, "@I6@"), person(sample_tree, "@I10@")
        people, _ = self._path_records(sample_tree, left, right)
        subset = extract(sample_tree, people)

        assert all(
            person(subset, member.xref_id) is not member for member in people
        ), "extract is expected to copy; this test is pointless if it stops"
        source = to_dot(subset, highlight=people)
        assert "penwidth" in node_statement(source, "@I6@")

    def test_people_off_the_path_stay_plain(
        self, sample_tree: GedcomDocument
    ) -> None:
        left, right = person(sample_tree, "@I6@"), person(sample_tree, "@I10@")
        people, families = self._path_records(sample_tree, left, right)
        source = to_dot(sample_tree, highlight=[*people, *families])
        assert "penwidth" not in node_statement(source, "@I12@"), "other island"

    def test_the_highlighted_edges_form_one_unbroken_chain(
        self, sample_tree: GedcomDocument
    ) -> None:
        """Two people, n steps apart, joined by 2n highlighted edges.

        Every step crosses one family node, so it contributes an edge in
        and an edge out. Checking the count rather than a list of pairs
        keeps the test honest about *which* shortest path came back —
        BFS does not promise a particular one.
        """
        left, right = person(sample_tree, "@I6@"), person(sample_tree, "@I10@")
        steps = FamilyGraph(sample_tree).shortest_path(left, right)
        assert steps is not None
        people = [left, *(step.person for step in steps)]
        families = [step.family for step in steps]
        source = to_dot(
            extract(sample_tree, people), highlight=[*people, *families]
        )
        marked = [
            line for line in statements(source) if "->" in line and "penwidth" in line
        ]
        assert len(marked) == 2 * len(steps)

    def test_unrelated_people_have_no_path_to_draw(
        self, sample_tree: GedcomDocument
    ) -> None:
        """``@I12@`` sits on the file's other island."""
        graph = FamilyGraph(sample_tree)
        left, right = person(sample_tree, "@I1@"), person(sample_tree, "@I12@")
        assert graph.shortest_path(left, right) is None
