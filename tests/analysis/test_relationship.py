"""Tests for piast.analysis.relationship: naming how two people are related."""

from __future__ import annotations

import pytest

from piast.analysis.relationship import Relationship, relationship
from piast.model.document import GedcomDocument
from piast.model.individual import Individual
from tests.conftest import BuildDocument

# A four-generation family, wide enough for cousins and removals:
#
#   IGF + IGM ---- IGU (great-uncle line)
#      |
#   IDAD + IMUM        IUNCLE + IAUNT
#      |                    |
#   ISELF + ISPOUSE     ICOUSIN
#      |
#   ICHILD
#      |
#   IGRANDCHILD
FAMILY = [
    "0 @IGF@ INDI",
    "1 SEX M",
    "1 FAMS @FG@",
    "1 FAMC @FGG@",
    "0 @IGM@ INDI",
    "1 SEX F",
    "1 FAMS @FG@",
    "0 @IGU@ INDI",
    "1 SEX M",
    "1 FAMC @FGG@",
    "0 @IGGF@ INDI",
    "1 SEX M",
    "1 FAMS @FGG@",
    "0 @IDAD@ INDI",
    "1 SEX M",
    "1 FAMC @FG@",
    "1 FAMS @F1@",
    "0 @IMUM@ INDI",
    "1 SEX F",
    "1 FAMS @F1@",
    "0 @IUNCLE@ INDI",
    "1 SEX M",
    "1 FAMC @FG@",
    "1 FAMS @F2@",
    "0 @IAUNT@ INDI",
    "1 SEX F",
    "1 FAMS @F2@",
    "0 @ISELF@ INDI",
    "1 SEX M",
    "1 FAMC @F1@",
    "1 FAMS @F3@",
    "0 @ISIS@ INDI",
    "1 SEX F",
    "1 FAMC @F1@",
    "0 @ISPOUSE@ INDI",
    "1 SEX F",
    "1 FAMS @F3@",
    "0 @ICOUSIN@ INDI",
    "1 SEX M",
    "1 FAMC @F2@",
    "0 @ICHILD@ INDI",
    "1 SEX F",
    "1 FAMC @F3@",
    "1 FAMS @F4@",
    "0 @IGRANDCHILD@ INDI",
    "1 SEX M",
    "1 FAMC @F4@",
    "0 @ISTRANGER@ INDI",
    "1 SEX M",
    "0 @FGG@ FAM",
    "1 HUSB @IGGF@",
    "1 CHIL @IGF@",
    "1 CHIL @IGU@",
    "0 @FG@ FAM",
    "1 HUSB @IGF@",
    "1 WIFE @IGM@",
    "1 CHIL @IDAD@",
    "1 CHIL @IUNCLE@",
    "0 @F1@ FAM",
    "1 HUSB @IDAD@",
    "1 WIFE @IMUM@",
    "1 CHIL @ISELF@",
    "1 CHIL @ISIS@",
    "0 @F2@ FAM",
    "1 HUSB @IUNCLE@",
    "1 WIFE @IAUNT@",
    "1 CHIL @ICOUSIN@",
    "0 @F3@ FAM",
    "1 HUSB @ISELF@",
    "1 WIFE @ISPOUSE@",
    "1 CHIL @ICHILD@",
    "0 @F4@ FAM",
    "1 WIFE @ICHILD@",
    "1 CHIL @IGRANDCHILD@",
]


@pytest.fixture
def family(build_document: BuildDocument) -> GedcomDocument:
    return build_document(FAMILY)


def person(document: GedcomDocument, xref_id: str) -> Individual:
    resolved = document.get_typed(xref_id, Individual)
    assert resolved is not None, f"fixture has no {xref_id}"
    return resolved


def rel(document: GedcomDocument, left: str, right: str) -> Relationship:
    found = relationship(person(document, left), person(document, right))
    assert found is not None, f"{left} and {right} came out unrelated"
    return found


class TestDirectLine:
    def test_a_person_with_themselves(self, family: GedcomDocument) -> None:
        assert rel(family, "@ISELF@", "@ISELF@") == Relationship("self", 0, 0)

    def test_parent(self, family: GedcomDocument) -> None:
        # up=1 from self, down=0 to them: they are one generation above.
        assert rel(family, "@ISELF@", "@IDAD@") == Relationship("ancestor", 1, 0)

    def test_child_is_the_mirror(self, family: GedcomDocument) -> None:
        assert rel(family, "@ISELF@", "@ICHILD@") == Relationship("descendant", 0, 1)

    def test_grandparent(self, family: GedcomDocument) -> None:
        assert rel(family, "@ISELF@", "@IGF@") == Relationship("ancestor", 2, 0)

    def test_great_grandparent(self, family: GedcomDocument) -> None:
        assert rel(family, "@ISELF@", "@IGGF@") == Relationship("ancestor", 3, 0)

    def test_grandchild(self, family: GedcomDocument) -> None:
        assert rel(family, "@ISELF@", "@IGRANDCHILD@") == Relationship("descendant", 0, 2)


class TestCollateralLine:
    def test_sibling(self, family: GedcomDocument) -> None:
        assert rel(family, "@ISELF@", "@ISIS@") == Relationship("sibling", 1, 1)

    def test_uncle(self, family: GedcomDocument) -> None:
        # Their parent's sibling: up two to the shared couple, down one.
        assert rel(family, "@ISELF@", "@IUNCLE@") == Relationship("avuncular", 2, 1)

    def test_nephew_is_the_mirror(self, family: GedcomDocument) -> None:
        assert rel(family, "@IUNCLE@", "@ISELF@") == Relationship("nibling", 1, 2)

    def test_first_cousin(self, family: GedcomDocument) -> None:
        assert rel(family, "@ISELF@", "@ICOUSIN@") == Relationship("cousin", 2, 2)

    def test_first_cousin_once_removed(self, family: GedcomDocument) -> None:
        assert rel(family, "@ICHILD@", "@ICOUSIN@") == Relationship("cousin", 3, 2)

    def test_great_uncle(self, family: GedcomDocument) -> None:
        assert rel(family, "@ISELF@", "@IGU@") == Relationship("avuncular", 3, 1)


class TestDerivedProperties:
    def test_cousin_degree_and_removal(self, family: GedcomDocument) -> None:
        first_cousins = rel(family, "@ISELF@", "@ICOUSIN@")
        assert (first_cousins.cousin_degree, first_cousins.removed) == (1, 0)

    def test_once_removed(self, family: GedcomDocument) -> None:
        removed = rel(family, "@ICHILD@", "@ICOUSIN@")
        assert (removed.cousin_degree, removed.removed) == (1, 1)

    def test_siblings_are_not_cousins(self, family: GedcomDocument) -> None:
        assert rel(family, "@ISELF@", "@ISIS@").cousin_degree == 0

    def test_generation_gap(self, family: GedcomDocument) -> None:
        assert rel(family, "@ISELF@", "@IGF@").generation_gap == 2
        assert rel(family, "@ISELF@", "@IGRANDCHILD@").generation_gap == -2
        assert rel(family, "@ISELF@", "@ICOUSIN@").generation_gap == 0


class TestNoBloodRelation:
    def test_spouses_are_not_blood_relatives(self, family: GedcomDocument) -> None:
        assert relationship(person(family, "@ISELF@"), person(family, "@ISPOUSE@")) is None

    def test_an_in_law_is_not_a_blood_relative(self, family: GedcomDocument) -> None:
        assert relationship(person(family, "@ISELF@"), person(family, "@IAUNT@")) is None

    def test_strangers(self, family: GedcomDocument) -> None:
        assert relationship(person(family, "@ISELF@"), person(family, "@ISTRANGER@")) is None


class TestHalfBloodAndCollapse:
    def test_half_siblings_are_reported_as_siblings(
        self, build_document: BuildDocument
    ) -> None:
        # The structure is the same; whether the shared couple is one
        # person or two is a separate question from the relationship's
        # name, and one this type deliberately leaves out.
        doc = build_document(
            [
                "0 @IDAD@ INDI",
                "1 FAMS @F1@",
                "1 FAMS @F2@",
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @I2@ INDI",
                "1 FAMC @F2@",
                "0 @F1@ FAM",
                "1 HUSB @IDAD@",
                "1 CHIL @I1@",
                "0 @F2@ FAM",
                "1 HUSB @IDAD@",
                "1 CHIL @I2@",
            ]
        )
        assert rel(doc, "@I1@", "@I2@") == Relationship("sibling", 1, 1)

    def test_the_closest_relationship_wins_under_pedigree_collapse(
        self, build_document: BuildDocument
    ) -> None:
        # @I1@ and @I2@ are siblings and, through a cousin marriage
        # upstream, also cousins. Sibling is the nearer truth.
        doc = build_document(
            [
                "0 @IGF@ INDI",
                "1 FAMS @FG@",
                "0 @IDAD@ INDI",
                "1 FAMC @FG@",
                "1 FAMS @F1@",
                "0 @IMUM@ INDI",
                "1 FAMC @FG@",
                "1 FAMS @F1@",
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "0 @I2@ INDI",
                "1 FAMC @F1@",
                "0 @FG@ FAM",
                "1 HUSB @IGF@",
                "1 CHIL @IDAD@",
                "1 CHIL @IMUM@",
                "0 @F1@ FAM",
                "1 HUSB @IDAD@",
                "1 WIFE @IMUM@",
                "1 CHIL @I1@",
                "1 CHIL @I2@",
            ]
        )
        assert rel(doc, "@I1@", "@I2@") == Relationship("sibling", 1, 1)

    def test_an_equally_distant_pair_of_ancestors_prefers_the_even_route(
        self, build_document: BuildDocument
    ) -> None:
        # @IA@ reaches @IB@ two ways of the same total length: through
        # @IP@ as a first cousin (2 up, 2 down), and through @IG@ as
        # (3 up, 1 down), which reads as a grand-uncle. Four steps
        # either way, but the even split is the closer relationship and
        # the one a person means.
        #
        #   IP ---- IM ---- (with IG) ---- IB          IG ---- IX ---- IY
        #      \--- IZ ------------------- IA <--------------------------/
        doc = build_document(
            [
                "0 @IG@ INDI",
                "1 FAMS @FG1@",
                "1 FAMS @FG2@",
                "0 @IP@ INDI",
                "1 FAMS @FP@",
                "0 @IM@ INDI",
                "1 FAMC @FP@",
                "1 FAMS @FG1@",
                "0 @IZ@ INDI",
                "1 FAMC @FP@",
                "1 FAMS @FA@",
                "0 @IB@ INDI",
                "1 FAMC @FG1@",
                "0 @IX@ INDI",
                "1 FAMC @FG2@",
                "1 FAMS @FX@",
                "0 @IY@ INDI",
                "1 FAMC @FX@",
                "1 FAMS @FA@",
                "0 @IA@ INDI",
                "1 FAMC @FA@",
                "0 @FP@ FAM",
                "1 HUSB @IP@",
                "1 CHIL @IM@",
                "1 CHIL @IZ@",
                "0 @FG1@ FAM",
                "1 HUSB @IG@",
                "1 WIFE @IM@",
                "1 CHIL @IB@",
                "0 @FG2@ FAM",
                "1 HUSB @IG@",
                "1 CHIL @IX@",
                "0 @FX@ FAM",
                "1 HUSB @IX@",
                "1 CHIL @IY@",
                "0 @FA@ FAM",
                "1 HUSB @IY@",
                "1 WIFE @IZ@",
                "1 CHIL @IA@",
            ]
        )
        assert rel(doc, "@IA@", "@IB@") == Relationship("cousin", 2, 2)

    def test_the_even_route_wins_even_when_the_lopsided_one_is_found_first(
        self, build_document: BuildDocument
    ) -> None:
        # Here the lopsided shared ancestor (@IP@, 1 up) sits *nearer*
        # than the even one (@IG@, 2 up), so the ancestor walk reaches it
        # first. Four steps either way — (1, 3) would read as a
        # great-nephew, (2, 2) as a first cousin — and the tie-break has
        # to override discovery order to pick the latter.
        doc = build_document(
            [
                "0 @IP@ INDI",
                "1 FAMS @FP@",
                "1 FAMS @FP2@",
                "0 @IG@ INDI",
                "1 FAMS @FG@",
                "0 @IM@ INDI",
                "1 FAMC @FG@",
                "1 FAMS @FP@",
                "0 @IN@ INDI",
                "1 FAMC @FG@",
                "1 FAMS @FB@",
                "0 @IA@ INDI",
                "1 FAMC @FP@",
                "0 @IC@ INDI",
                "1 FAMC @FP2@",
                "1 FAMS @FC@",
                "0 @ID@ INDI",
                "1 FAMC @FC@",
                "1 FAMS @FB@",
                "0 @IB@ INDI",
                "1 FAMC @FB@",
                "0 @FG@ FAM",
                "1 HUSB @IG@",
                "1 CHIL @IM@",
                "1 CHIL @IN@",
                "0 @FP@ FAM",
                "1 HUSB @IP@",
                "1 WIFE @IM@",
                "1 CHIL @IA@",
                "0 @FP2@ FAM",
                "1 HUSB @IP@",
                "1 CHIL @IC@",
                "0 @FC@ FAM",
                "1 HUSB @IC@",
                "1 CHIL @ID@",
                "0 @FB@ FAM",
                "1 HUSB @ID@",
                "1 WIFE @IN@",
                "1 CHIL @IB@",
            ]
        )
        assert rel(doc, "@IA@", "@IB@") == Relationship("cousin", 2, 2)

    def test_adoptive_links_are_followed_when_asked(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                "0 @IDAD@ INDI",
                "1 FAMS @F1@",
                "0 @IKID@ INDI",
                "1 FAMC @F1@",
                "2 PEDI adopted",
                "0 @F1@ FAM",
                "1 HUSB @IDAD@",
                "1 CHIL @IKID@",
            ]
        )
        blood = relationship(
            person(doc, "@IKID@"), person(doc, "@IDAD@"), pedigree={"birth"}
        )
        assert blood is None
        legal = relationship(person(doc, "@IKID@"), person(doc, "@IDAD@"))
        assert legal == Relationship("ancestor", 1, 0)
