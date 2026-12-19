"""Tests for piast.naming.english: relationship structures to English words."""

from __future__ import annotations

import pytest

from piast.analysis.relationship import Relationship
from piast.naming.english import name_of


class TestDirectLine:
    @pytest.mark.parametrize(
        ("up", "sex", "expected"),
        [
            (1, "M", "father"),
            (1, "F", "mother"),
            (1, None, "parent"),
            (2, "M", "grandfather"),
            (2, "F", "grandmother"),
            (3, "M", "great-grandfather"),
            (4, "F", "great-great-grandmother"),
            (6, "M", "great-great-great-great-grandfather"),
        ],
    )
    def test_ancestors(self, up: int, sex: str | None, expected: str) -> None:
        assert name_of(Relationship("ancestor", up, 0), sex=sex) == expected

    @pytest.mark.parametrize(
        ("down", "sex", "expected"),
        [
            (1, "M", "son"),
            (1, "F", "daughter"),
            (1, None, "child"),
            (2, "M", "grandson"),
            (3, "F", "great-granddaughter"),
        ],
    )
    def test_descendants(self, down: int, sex: str | None, expected: str) -> None:
        assert name_of(Relationship("descendant", 0, down), sex=sex) == expected


class TestCollateral:
    def test_siblings(self) -> None:
        assert name_of(Relationship("sibling", 1, 1), sex="M") == "brother"
        assert name_of(Relationship("sibling", 1, 1), sex="F") == "sister"
        assert name_of(Relationship("sibling", 1, 1)) == "sibling"

    def test_uncle_and_aunt(self) -> None:
        assert name_of(Relationship("avuncular", 2, 1), sex="M") == "uncle"
        assert name_of(Relationship("avuncular", 2, 1), sex="F") == "aunt"

    def test_great_uncle(self) -> None:
        assert name_of(Relationship("avuncular", 3, 1), sex="M") == "great-uncle"
        assert name_of(Relationship("avuncular", 4, 1), sex="F") == "great-great-aunt"

    def test_nephew_and_niece(self) -> None:
        assert name_of(Relationship("nibling", 1, 2), sex="M") == "nephew"
        assert name_of(Relationship("nibling", 1, 2), sex="F") == "niece"

    def test_great_nephew(self) -> None:
        assert name_of(Relationship("nibling", 1, 3), sex="M") == "great-nephew"


class TestCousins:
    @pytest.mark.parametrize(
        ("up", "down", "expected"),
        [
            (2, 2, "first cousin"),
            (3, 3, "second cousin"),
            (4, 4, "third cousin"),
            (3, 2, "first cousin once removed"),
            (2, 3, "first cousin once removed"),
            (4, 2, "first cousin twice removed"),
            (5, 3, "second cousin twice removed"),
            (6, 2, "first cousin four times removed"),
        ],
    )
    def test_degree_and_removal(self, up: int, down: int, expected: str) -> None:
        assert name_of(Relationship("cousin", up, down)) == expected

    def test_sex_does_not_change_an_english_cousin(self) -> None:
        assert name_of(Relationship("cousin", 2, 2), sex="F") == "first cousin"


class TestSelf:
    def test_the_same_person(self) -> None:
        assert name_of(Relationship("self", 0, 0)) == "self"
