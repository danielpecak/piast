"""Tests for piast.model.individual.Name."""

from __future__ import annotations

from piast.model.individual import Name
from piast.parser.node import GedcomNode


def _name(
    value: str | None = None, prefix: str | None = None, suffix: str | None = None
) -> Name:
    node = GedcomNode(level=1, tag="NAME", value=value)
    if prefix is not None:
        node.add_child(GedcomNode(level=2, tag="NPFX", value=prefix))
    if suffix is not None:
        node.add_child(GedcomNode(level=2, tag="NSFX", value=suffix))
    return Name(node)


class TestValue:
    def test_returns_the_name_line_value(self) -> None:
        assert _name(value="John /Doe/").value == "John /Doe/"

    def test_none_when_name_line_has_no_value(self) -> None:
        # Malformed per spec (NAME_PERSONAL is mandatory on the NAME line),
        # but a bare "1 NAME" with pieces attached must not crash.
        assert _name(value=None, prefix="Dr.").value is None


class TestPrefix:
    def test_returns_npfx_value(self) -> None:
        assert _name(value="Joseph /Allen/", prefix="Lt. Cmndr.").prefix == "Lt. Cmndr."

    def test_none_when_npfx_absent(self) -> None:
        assert _name(value="Joseph /Allen/").prefix is None


class TestSuffix:
    def test_returns_nsfx_value(self) -> None:
        assert _name(value="Joseph /Allen/", suffix="Jr.").suffix == "Jr."

    def test_none_when_nsfx_absent(self) -> None:
        assert _name(value="Joseph /Allen/").suffix is None


class TestBareName:
    def test_bare_name_with_no_pieces(self) -> None:
        name = _name(value="Jan /Krzywousty/")
        assert name.value == "Jan /Krzywousty/"
        assert name.prefix is None
        assert name.suffix is None
