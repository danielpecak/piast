"""Tests for piast.naming.polish.

Polish draws distinctions English does not: a father's brother (stryj) is
not a mother's brother (wuj), and a brother's son (bratanek) is not a
sister's son (siostrzeniec). Those are the cases worth testing hardest,
since they are the reason this module exists at all.
"""

from __future__ import annotations

import pytest

from piast.analysis.relationship import Relationship
from piast.naming.polish import name_of


class TestDirectLine:
    @pytest.mark.parametrize(
        ("up", "sex", "expected"),
        [
            (1, "M", "ojciec"),
            (1, "F", "matka"),
            (1, None, "rodzic"),
            (2, "M", "dziadek"),
            (2, "F", "babcia"),
            (3, "M", "pradziadek"),
            (3, "F", "prababcia"),
            (4, "M", "prapradziadek"),
            (5, "F", "praprapraobabcia".replace("obabcia", "babcia")),
        ],
    )
    def test_ancestors(self, up: int, sex: str | None, expected: str) -> None:
        assert name_of(Relationship("ancestor", up, 0), sex=sex) == expected

    @pytest.mark.parametrize(
        ("down", "sex", "expected"),
        [
            (1, "M", "syn"),
            (1, "F", "córka"),
            (1, None, "dziecko"),
            (2, "M", "wnuk"),
            (2, "F", "wnuczka"),
            (3, "M", "prawnuk"),
            (4, "F", "praprawnuczka"),
        ],
    )
    def test_descendants(self, down: int, sex: str | None, expected: str) -> None:
        assert name_of(Relationship("descendant", 0, down), sex=sex) == expected


class TestSiblings:
    def test_brother_and_sister(self) -> None:
        assert name_of(Relationship("sibling", 1, 1), sex="M") == "brat"
        assert name_of(Relationship("sibling", 1, 1), sex="F") == "siostra"
        assert name_of(Relationship("sibling", 1, 1)) == "rodzeństwo"


class TestUncleAndAunt:
    """The distinction English cannot make: stryj vs wuj."""

    def test_fathers_brother_is_stryj(self) -> None:
        assert name_of(Relationship("avuncular", 2, 1), sex="M", side="paternal") == "stryj"

    def test_mothers_brother_is_wuj(self) -> None:
        assert name_of(Relationship("avuncular", 2, 1), sex="M", side="maternal") == "wuj"

    def test_an_aunt_is_ciotka_on_either_side(self) -> None:
        # Polish keeps one word for the sisters of both parents.
        assert name_of(Relationship("avuncular", 2, 1), sex="F", side="paternal") == "ciotka"
        assert name_of(Relationship("avuncular", 2, 1), sex="F", side="maternal") == "ciotka"

    def test_unknown_side_says_so_rather_than_guessing(self) -> None:
        # Picking either word would assert something the file does not
        # say; the descriptive form is the honest answer.
        assert name_of(Relationship("avuncular", 2, 1), sex="M") == "brat rodzica"

    def test_great_uncle_takes_the_adjectival_form(self) -> None:
        assert (
            name_of(Relationship("avuncular", 3, 1), sex="M", side="paternal")
            == "stryjeczny dziadek"
        )
        assert (
            name_of(Relationship("avuncular", 3, 1), sex="M", side="maternal")
            == "wujeczny dziadek"
        )
        assert (
            name_of(Relationship("avuncular", 3, 1), sex="F", side="paternal")
            == "cioteczna babcia"
        )

    def test_great_great_uncle_keeps_the_pra_prefix(self) -> None:
        assert (
            name_of(Relationship("avuncular", 4, 1), sex="M", side="paternal")
            == "stryjeczny pradziadek"
        )


class TestNephewAndNiece:
    """The other distinction: bratanek vs siostrzeniec."""

    def test_brothers_son_is_bratanek(self) -> None:
        assert name_of(Relationship("nibling", 1, 2), sex="M", link_sex="M") == "bratanek"

    def test_brothers_daughter_is_bratanica(self) -> None:
        assert name_of(Relationship("nibling", 1, 2), sex="F", link_sex="M") == "bratanica"

    def test_sisters_son_is_siostrzeniec(self) -> None:
        assert name_of(Relationship("nibling", 1, 2), sex="M", link_sex="F") == "siostrzeniec"

    def test_sisters_daughter_is_siostrzenica(self) -> None:
        assert name_of(Relationship("nibling", 1, 2), sex="F", link_sex="F") == "siostrzenica"

    def test_unknown_sibling_sex_falls_back_to_the_descriptive_form(self) -> None:
        assert name_of(Relationship("nibling", 1, 2), sex="M") == "syn rodzeństwa"
        assert name_of(Relationship("nibling", 1, 2), sex="F") == "córka rodzeństwa"

    def test_great_nephew_is_named_from_the_nephew_down(self) -> None:
        # down=3 puts the person one generation below the bratanek, i.e.
        # his son; down=4 is his grandson.
        assert name_of(Relationship("nibling", 1, 3), sex="M", link_sex="M") == "syn bratanka"
        assert name_of(Relationship("nibling", 1, 4), sex="M", link_sex="M") == "wnuk bratanka"
        assert (
            name_of(Relationship("nibling", 1, 3), sex="F", link_sex="F")
            == "córka siostrzenicy"
        )


class TestCousins:
    def test_first_cousins_are_gendered(self) -> None:
        assert name_of(Relationship("cousin", 2, 2), sex="M") == "kuzyn"
        assert name_of(Relationship("cousin", 2, 2), sex="F") == "kuzynka"

    def test_the_side_gives_the_traditional_adjective(self) -> None:
        assert (
            name_of(Relationship("cousin", 2, 2), sex="M", side="paternal")
            == "brat stryjeczny"
        )
        assert (
            name_of(Relationship("cousin", 2, 2), sex="F", side="maternal")
            == "siostra cioteczna"
        )

    def test_further_degrees_are_counted(self) -> None:
        assert name_of(Relationship("cousin", 3, 3), sex="M") == "kuzyn 2. stopnia"
        assert name_of(Relationship("cousin", 4, 4), sex="F") == "kuzynka 3. stopnia"

    def test_removal_is_spelled_out(self) -> None:
        assert (
            name_of(Relationship("cousin", 3, 2), sex="M")
            == "kuzyn 1. stopnia, o 1 pokolenie dalej"
        )
        assert (
            name_of(Relationship("cousin", 4, 2), sex="F")
            == "kuzynka 1. stopnia, o 2 pokolenia dalej"
        )
        assert (
            name_of(Relationship("cousin", 7, 2), sex="M")
            == "kuzyn 1. stopnia, o 5 pokoleń dalej"
        )


class TestSelf:
    def test_the_same_person(self) -> None:
        assert name_of(Relationship("self", 0, 0)) == "ta sama osoba"
