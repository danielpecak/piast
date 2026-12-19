"""Tests for piast.naming.describe: two people in, one relationship name out."""

from __future__ import annotations

import pytest

from piast.model.document import GedcomDocument
from piast.model.individual import Individual
from piast.naming import describe
from tests.analysis.test_relationship import FAMILY
from tests.conftest import BuildDocument


@pytest.fixture
def family(build_document: BuildDocument) -> GedcomDocument:
    return build_document(FAMILY)


def person(document: GedcomDocument, xref_id: str) -> Individual:
    resolved = document.get_typed(xref_id, Individual)
    assert resolved is not None, f"fixture has no {xref_id}"
    return resolved


def name(document: GedcomDocument, left: str, right: str, language: str = "en") -> str | None:
    return describe(person(document, left), person(document, right), language=language)


class TestEnglish:
    def test_father(self, family: GedcomDocument) -> None:
        assert name(family, "@ISELF@", "@IDAD@") == "father"

    def test_grandfather(self, family: GedcomDocument) -> None:
        assert name(family, "@ISELF@", "@IGF@") == "grandfather"

    def test_daughter(self, family: GedcomDocument) -> None:
        assert name(family, "@ISELF@", "@ICHILD@") == "daughter"

    def test_sister(self, family: GedcomDocument) -> None:
        assert name(family, "@ISELF@", "@ISIS@") == "sister"

    def test_uncle(self, family: GedcomDocument) -> None:
        assert name(family, "@ISELF@", "@IUNCLE@") == "uncle"

    def test_first_cousin(self, family: GedcomDocument) -> None:
        assert name(family, "@ISELF@", "@ICOUSIN@") == "first cousin"

    def test_first_cousin_once_removed(self, family: GedcomDocument) -> None:
        assert name(family, "@ICHILD@", "@ICOUSIN@") == "first cousin once removed"


class TestPolishUsesTheExtraFactsItNeeds:
    def test_fathers_brother_comes_out_as_stryj(self, family: GedcomDocument) -> None:
        # @IUNCLE@ is @IDAD@'s brother, so the route runs through the
        # father — the fact English has no use for.
        assert name(family, "@ISELF@", "@IUNCLE@", "pl") == "stryj"

    def test_mothers_brother_comes_out_as_wuj(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                "0 @IGF@ INDI",
                "1 SEX M",
                "1 FAMS @FG@",
                "0 @IMUM@ INDI",
                "1 SEX F",
                "1 FAMC @FG@",
                "1 FAMS @F1@",
                "0 @IWUJ@ INDI",
                "1 SEX M",
                "1 FAMC @FG@",
                "0 @IDAD@ INDI",
                "1 SEX M",
                "1 FAMS @F1@",
                "0 @ISELF@ INDI",
                "1 SEX M",
                "1 FAMC @F1@",
                "0 @FG@ FAM",
                "1 HUSB @IGF@",
                "1 CHIL @IMUM@",
                "1 CHIL @IWUJ@",
                "0 @F1@ FAM",
                "1 HUSB @IDAD@",
                "1 WIFE @IMUM@",
                "1 CHIL @ISELF@",
            ]
        )
        assert name(doc, "@ISELF@", "@IWUJ@", "pl") == "wuj"
        assert name(doc, "@ISELF@", "@IWUJ@") == "uncle"

    def test_great_uncle_on_the_fathers_side(self, family: GedcomDocument) -> None:
        assert name(family, "@ISELF@", "@IGU@", "pl") == "stryjeczny dziadek"

    def test_brothers_son_is_bratanek(self, family: GedcomDocument) -> None:
        # From the uncle's side, @ISELF@'s father is his brother.
        assert name(family, "@IUNCLE@", "@ISELF@", "pl") == "bratanek"

    def test_sisters_son_is_siostrzeniec(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                "0 @ISIS@ INDI",
                "1 SEX F",
                "1 FAMC @FG@",
                "1 FAMS @F1@",
                "0 @IBRO@ INDI",
                "1 SEX M",
                "1 FAMC @FG@",
                "0 @IDAD@ INDI",
                "1 SEX M",
                "1 FAMS @F1@",
                "0 @ISON@ INDI",
                "1 SEX M",
                "1 FAMC @F1@",
                "0 @IGF@ INDI",
                "1 SEX M",
                "1 FAMS @FG@",
                "0 @FG@ FAM",
                "1 HUSB @IGF@",
                "1 CHIL @ISIS@",
                "1 CHIL @IBRO@",
                "0 @F1@ FAM",
                "1 HUSB @IDAD@",
                "1 WIFE @ISIS@",
                "1 CHIL @ISON@",
            ]
        )
        assert name(doc, "@IBRO@", "@ISON@", "pl") == "siostrzeniec"
        assert name(doc, "@IBRO@", "@ISON@") == "nephew"

    def test_cousin_takes_the_side_adjective(self, family: GedcomDocument) -> None:
        assert name(family, "@ISELF@", "@ICOUSIN@", "pl") == "brat stryjeczny"

    def test_polish_ancestors_and_descendants(self, family: GedcomDocument) -> None:
        assert name(family, "@ISELF@", "@IGF@", "pl") == "dziadek"
        assert name(family, "@ISELF@", "@IGGF@", "pl") == "pradziadek"
        assert name(family, "@ISELF@", "@ICHILD@", "pl") == "córka"
        assert name(family, "@ISELF@", "@IGRANDCHILD@", "pl") == "wnuk"


class TestNotBloodRelatives:
    def test_a_spouse_has_no_name_in_this_scheme(self, family: GedcomDocument) -> None:
        assert name(family, "@ISELF@", "@ISPOUSE@") is None

    def test_an_aunt_by_marriage_has_no_name(self, family: GedcomDocument) -> None:
        assert name(family, "@ISELF@", "@IAUNT@", "pl") is None

    def test_a_stranger_has_no_name(self, family: GedcomDocument) -> None:
        assert name(family, "@ISELF@", "@ISTRANGER@") is None


class TestLanguageSelection:
    def test_unknown_language_is_rejected(self, family: GedcomDocument) -> None:
        with pytest.raises(KeyError):
            name(family, "@ISELF@", "@IDAD@", "de")

    def test_english_is_the_default(self, family: GedcomDocument) -> None:
        assert describe(person(family, "@ISELF@"), person(family, "@IDAD@")) == "father"
