"""Tests for the relatedness coefficients in piast.analysis.kinship.

Every expected value here is a textbook one — parent/child 1/2, first
cousins 1/8, the child of full siblings inbred at 1/4 — which is the
point: these are the numbers a geneticist can check without reading the
implementation.
"""

from __future__ import annotations

import pytest

from piast.analysis.kinship import (
    inbreeding_coefficient,
    kinship_coefficient,
    relationship_coefficient,
)
from piast.model.document import GedcomDocument
from piast.model.individual import Individual
from tests.conftest import BuildDocument


def person(document: GedcomDocument, xref_id: str) -> Individual:
    resolved = document.get_typed(xref_id, Individual)
    assert resolved is not None, f"fixture has no {xref_id}"
    return resolved


def couple(family: str, husband: str, wife: str, *children: str) -> list[str]:
    """GEDCOM lines for a family, with the pointers on both sides."""
    lines = [f"0 @{family}@ FAM", f"1 HUSB @{husband}@", f"1 WIFE @{wife}@"]
    lines += [f"1 CHIL @{child}@" for child in children]
    return lines


def individual(
    xref: str, *, spouse_in: tuple[str, ...] = (), child_in: str | None = None
) -> list[str]:
    lines = [f"0 @{xref}@ INDI", f"1 NAME {xref} /Test/"]
    lines += [f"1 FAMS @{family}@" for family in spouse_in]
    if child_in is not None:
        lines.append(f"1 FAMC @{child_in}@")
    return lines


@pytest.fixture
def nuclear_family(build_document: BuildDocument) -> GedcomDocument:
    """Two parents, two full siblings, plus an unrelated bystander."""
    return build_document(
        [
            *individual("IDAD", spouse_in=("F1",)),
            *individual("IMUM", spouse_in=("F1",)),
            *individual("IA", child_in="F1"),
            *individual("IB", child_in="F1"),
            *individual("ISTRANGER"),
            *couple("F1", "IDAD", "IMUM", "IA", "IB"),
        ]
    )


class TestKinshipCoefficient:
    def test_a_person_with_themselves(self, nuclear_family: GedcomDocument) -> None:
        # 1/2 for anyone not inbred: two alleles, one drawn twice.
        subject = person(nuclear_family, "@IA@")
        assert kinship_coefficient(subject, subject) == 0.5

    def test_parent_and_child(self, nuclear_family: GedcomDocument) -> None:
        value = kinship_coefficient(
            person(nuclear_family, "@IDAD@"), person(nuclear_family, "@IA@")
        )
        assert value == pytest.approx(0.25)

    def test_full_siblings(self, nuclear_family: GedcomDocument) -> None:
        value = kinship_coefficient(person(nuclear_family, "@IA@"), person(nuclear_family, "@IB@"))
        assert value == pytest.approx(0.25)

    def test_unrelated_people(self, nuclear_family: GedcomDocument) -> None:
        value = kinship_coefficient(
            person(nuclear_family, "@IA@"), person(nuclear_family, "@ISTRANGER@")
        )
        assert value == 0.0

    def test_spouses_are_not_related(self, nuclear_family: GedcomDocument) -> None:
        # Marriage transfers no alleles; only shared ancestry counts.
        value = kinship_coefficient(
            person(nuclear_family, "@IDAD@"), person(nuclear_family, "@IMUM@")
        )
        assert value == 0.0

    def test_is_symmetric(self, nuclear_family: GedcomDocument) -> None:
        first, second = person(nuclear_family, "@IDAD@"), person(nuclear_family, "@IA@")
        assert kinship_coefficient(first, second) == kinship_coefficient(second, first)


class TestRelationshipCoefficient:
    """``r = 2 phi`` for the uninbred — the familiar "50% of your genes"."""

    def test_parent_and_child_share_half(self, nuclear_family: GedcomDocument) -> None:
        value = relationship_coefficient(
            person(nuclear_family, "@IDAD@"), person(nuclear_family, "@IA@")
        )
        assert value == pytest.approx(0.5)

    def test_full_siblings_share_half(self, nuclear_family: GedcomDocument) -> None:
        value = relationship_coefficient(
            person(nuclear_family, "@IA@"), person(nuclear_family, "@IB@")
        )
        assert value == pytest.approx(0.5)

    def test_a_person_with_themselves_is_one(self, nuclear_family: GedcomDocument) -> None:
        value = relationship_coefficient(
            person(nuclear_family, "@IA@"), person(nuclear_family, "@IA@")
        )
        assert value == pytest.approx(1.0)

    def test_half_siblings_share_a_quarter(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                *individual("IDAD", spouse_in=("F1", "F2")),
                *individual("IMUM1", spouse_in=("F1",)),
                *individual("IMUM2", spouse_in=("F2",)),
                *individual("IA", child_in="F1"),
                *individual("IB", child_in="F2"),
                *couple("F1", "IDAD", "IMUM1", "IA"),
                *couple("F2", "IDAD", "IMUM2", "IB"),
            ]
        )
        value = relationship_coefficient(person(doc, "@IA@"), person(doc, "@IB@"))
        assert value == pytest.approx(0.25)

    def test_grandparent_and_grandchild_share_a_quarter(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                *individual("IGF", spouse_in=("F1",)),
                *individual("IGM", spouse_in=("F1",)),
                *individual("IDAD", spouse_in=("F2",), child_in="F1"),
                *individual("IMUM", spouse_in=("F2",)),
                *individual("IKID", child_in="F2"),
                *couple("F1", "IGF", "IGM", "IDAD"),
                *couple("F2", "IDAD", "IMUM", "IKID"),
            ]
        )
        value = relationship_coefficient(person(doc, "@IGF@"), person(doc, "@IKID@"))
        assert value == pytest.approx(0.25)

    def test_first_cousins_share_an_eighth(self, build_document: BuildDocument) -> None:
        doc = build_document(COUSIN_LINES)
        value = relationship_coefficient(person(doc, "@IC1@"), person(doc, "@IC2@"))
        assert value == pytest.approx(0.125)

    def test_uncle_and_nephew_share_a_quarter(self, build_document: BuildDocument) -> None:
        doc = build_document(COUSIN_LINES)
        value = relationship_coefficient(person(doc, "@IA@"), person(doc, "@IC2@"))
        assert value == pytest.approx(0.25)

    def test_double_first_cousins_share_a_quarter(self, build_document: BuildDocument) -> None:
        # Two brothers marrying two sisters: both grandparent couples are
        # shared, so the value doubles. Exactly the case a shortest-path
        # answer gets wrong — it has to sum over every path.
        doc = build_document(
            [
                *individual("IGF1", spouse_in=("FG1",)),
                *individual("IGM1", spouse_in=("FG1",)),
                *individual("IGF2", spouse_in=("FG2",)),
                *individual("IGM2", spouse_in=("FG2",)),
                *individual("IBRO1", spouse_in=("F1",), child_in="FG1"),
                *individual("IBRO2", spouse_in=("F2",), child_in="FG1"),
                *individual("ISIS1", spouse_in=("F1",), child_in="FG2"),
                *individual("ISIS2", spouse_in=("F2",), child_in="FG2"),
                *individual("IC1", child_in="F1"),
                *individual("IC2", child_in="F2"),
                *couple("FG1", "IGF1", "IGM1", "IBRO1", "IBRO2"),
                *couple("FG2", "IGF2", "IGM2", "ISIS1", "ISIS2"),
                *couple("F1", "IBRO1", "ISIS1", "IC1"),
                *couple("F2", "IBRO2", "ISIS2", "IC2"),
            ]
        )
        value = relationship_coefficient(person(doc, "@IC1@"), person(doc, "@IC2@"))
        assert value == pytest.approx(0.25)


COUSIN_LINES = [
    *individual("IGF", spouse_in=("FG",)),
    *individual("IGM", spouse_in=("FG",)),
    *individual("IA", spouse_in=("F1",), child_in="FG"),
    *individual("IB", spouse_in=("F2",), child_in="FG"),
    *individual("ISPOUSE1", spouse_in=("F1",)),
    *individual("ISPOUSE2", spouse_in=("F2",)),
    *individual("IC1", child_in="F1"),
    *individual("IC2", child_in="F2"),
    *couple("FG", "IGF", "IGM", "IA", "IB"),
    *couple("F1", "IA", "ISPOUSE1", "IC1"),
    *couple("F2", "IB", "ISPOUSE2", "IC2"),
]


class TestInbreedingCoefficient:
    def test_unrelated_parents_give_zero(self, nuclear_family: GedcomDocument) -> None:
        assert inbreeding_coefficient(person(nuclear_family, "@IA@")) == 0.0

    def test_unknown_parents_give_zero(self, nuclear_family: GedcomDocument) -> None:
        # Not a claim of outbreeding — simply nothing to compute from.
        assert inbreeding_coefficient(person(nuclear_family, "@ISTRANGER@")) == 0.0

    def test_child_of_first_cousins(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                *COUSIN_LINES_MARRIED,
                *individual("ICHILD", child_in="FX"),
                *couple("FX", "IC1", "IC2", "ICHILD"),
            ]
        )
        assert inbreeding_coefficient(person(doc, "@ICHILD@")) == pytest.approx(0.0625)

    def test_child_of_full_siblings(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                *individual("IDAD", spouse_in=("F1",)),
                *individual("IMUM", spouse_in=("F1",)),
                *individual("IA", spouse_in=("FX",), child_in="F1"),
                *individual("IB", spouse_in=("FX",), child_in="F1"),
                *individual("ICHILD", child_in="FX"),
                *couple("F1", "IDAD", "IMUM", "IA", "IB"),
                *couple("FX", "IA", "IB", "ICHILD"),
            ]
        )
        assert inbreeding_coefficient(person(doc, "@ICHILD@")) == pytest.approx(0.25)

    def test_child_of_half_siblings(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                *individual("IDAD", spouse_in=("F1", "F2")),
                *individual("IMUM1", spouse_in=("F1",)),
                *individual("IMUM2", spouse_in=("F2",)),
                *individual("IA", spouse_in=("FX",), child_in="F1"),
                *individual("IB", spouse_in=("FX",), child_in="F2"),
                *individual("ICHILD", child_in="FX"),
                *couple("F1", "IDAD", "IMUM1", "IA"),
                *couple("F2", "IDAD", "IMUM2", "IB"),
                *couple("FX", "IA", "IB", "ICHILD"),
            ]
        )
        assert inbreeding_coefficient(person(doc, "@ICHILD@")) == pytest.approx(0.125)

    def test_an_inbred_ancestor_raises_a_descendants_kinship(
        self, build_document: BuildDocument
    ) -> None:
        # Wright's formula carries (1 + F_A) for the common ancestor, so
        # an ancestor who is themselves inbred counts for more.
        doc = build_document(
            [
                *individual("IDAD", spouse_in=("F1",)),
                *individual("IMUM", spouse_in=("F1",)),
                *individual("IA", spouse_in=("FX",), child_in="F1"),
                *individual("IB", spouse_in=("FX",), child_in="F1"),
                *individual("IINBRED", spouse_in=("FY",), child_in="FX"),
                *individual("IOUT", spouse_in=("FY",)),
                *individual("IKID", child_in="FY"),
                *couple("F1", "IDAD", "IMUM", "IA", "IB"),
                *couple("FX", "IA", "IB", "IINBRED"),
                *couple("FY", "IINBRED", "IOUT", "IKID"),
            ]
        )
        inbred = person(doc, "@IINBRED@")
        assert inbreeding_coefficient(inbred) == pytest.approx(0.25)
        # phi(x, x) = (1 + F_x) / 2 = 0.625, not the usual 0.5.
        assert kinship_coefficient(inbred, inbred) == pytest.approx(0.625)

    def test_r_is_scaled_down_by_the_parents_own_inbreeding(
        self, build_document: BuildDocument
    ) -> None:
        # An inbred parent carries less variety to pass on, so r between
        # them and their child is below the usual 1/2 — this is what the
        # sqrt((1+F)(1+F)) denominator is for, and dropping it would
        # report 0.625 here.
        doc = build_document(
            [
                *individual("IDAD", spouse_in=("F1",)),
                *individual("IMUM", spouse_in=("F1",)),
                *individual("IA", spouse_in=("FX",), child_in="F1"),
                *individual("IB", spouse_in=("FX",), child_in="F1"),
                *individual("IINBRED", spouse_in=("FY",), child_in="FX"),
                *individual("IOUT", spouse_in=("FY",)),
                *individual("IKID", child_in="FY"),
                *couple("F1", "IDAD", "IMUM", "IA", "IB"),
                *couple("FX", "IA", "IB", "IINBRED"),
                *couple("FY", "IINBRED", "IOUT", "IKID"),
            ]
        )
        inbred, kid = person(doc, "@IINBRED@"), person(doc, "@IKID@")
        assert kinship_coefficient(inbred, kid) == pytest.approx(0.3125)
        # 2 * 0.3125 / sqrt(1.25 * 1.0)
        assert relationship_coefficient(inbred, kid) == pytest.approx(0.559016, abs=1e-6)


COUSIN_LINES_MARRIED = [
    *individual("IGF", spouse_in=("FG",)),
    *individual("IGM", spouse_in=("FG",)),
    *individual("IA", spouse_in=("F1",), child_in="FG"),
    *individual("IB", spouse_in=("F2",), child_in="FG"),
    *individual("ISPOUSE1", spouse_in=("F1",)),
    *individual("ISPOUSE2", spouse_in=("F2",)),
    *individual("IC1", spouse_in=("FX",), child_in="F1"),
    *individual("IC2", spouse_in=("FX",), child_in="F2"),
    *couple("FG", "IGF", "IGM", "IA", "IB"),
    *couple("F1", "IA", "ISPOUSE1", "IC1"),
    *couple("F2", "IB", "ISPOUSE2", "IC2"),
]


class TestAdoptionAndCorruptData:
    def test_an_adoptive_link_carries_no_genes(self, build_document: BuildDocument) -> None:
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
        assert kinship_coefficient(person(doc, "@IDAD@"), person(doc, "@IKID@")) == 0.0

    def test_following_every_link_can_be_asked_for(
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
        value = kinship_coefficient(person(doc, "@IDAD@"), person(doc, "@IKID@"), pedigree=None)
        assert value == pytest.approx(0.25)

    def test_a_cycle_in_corrupt_data_terminates(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "1 FAMS @F1@",
                "0 @F1@ FAM",
                "1 HUSB @I1@",
                "1 CHIL @I1@",
            ]
        )
        assert kinship_coefficient(person(doc, "@I1@"), person(doc, "@I1@")) >= 0.5

    def test_a_long_lineage_computes_correctly(self, build_document: BuildDocument) -> None:
        # 400 generations is five times the deepest pedigree anyone has
        # documented, and well inside the recursion depth the kinship
        # identity needs (one frame per generation, see its docstring).
        depth = 400
        lines: list[str] = []
        for i in range(depth):
            entry = [f"0 @I{i}@ INDI", f"1 FAMS @F{i}@"]
            if i:
                entry.append(f"1 FAMC @F{i - 1}@")
            lines += entry
        for i in range(depth):
            lines += [f"0 @F{i}@ FAM", f"1 HUSB @I{i}@"]
            if i + 1 < depth:
                lines.append(f"1 CHIL @I{i + 1}@")
        doc = build_document(lines)
        value = kinship_coefficient(person(doc, "@I0@"), person(doc, f"@I{depth - 1}@"))
        assert value == pytest.approx(0.5 ** depth)
