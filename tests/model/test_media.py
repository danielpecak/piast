"""Tests for piast.model.media.Media."""

from __future__ import annotations

from piast.model.media import Media
from piast.parser.node import GedcomNode


def _media_node(
    file: str | None = None, form: str | None = None, titl: str | None = None
) -> GedcomNode:
    node = GedcomNode(level=0, tag="OBJE", xref_id="@O1@")
    if file is not None:
        file_node = GedcomNode(level=1, tag="FILE", value=file)
        node.add_child(file_node)
        if form is not None:
            file_node.add_child(GedcomNode(level=2, tag="FORM", value=form))
        if titl is not None:
            file_node.add_child(GedcomNode(level=2, tag="TITL", value=titl))
    return node


class TestXrefId:
    def test_returns_the_records_xref(self) -> None:
        assert Media(_media_node()).xref_id == "@O1@"


class TestFile:
    def test_returns_file_value(self) -> None:
        assert Media(_media_node(file="photos/john.jpg")).file == "photos/john.jpg"

    def test_none_when_absent(self) -> None:
        assert Media(_media_node()).file is None


class TestFormat:
    def test_returns_form_value_nested_under_file(self) -> None:
        media = Media(_media_node(file="photos/john.jpg", form="jpeg"))
        assert media.format == "jpeg"

    def test_none_when_file_present_but_form_absent(self) -> None:
        assert Media(_media_node(file="photos/john.jpg")).format is None

    def test_none_when_file_itself_absent(self) -> None:
        assert Media(_media_node()).format is None


class TestTitle:
    def test_returns_titl_value_nested_under_file(self) -> None:
        media = Media(_media_node(file="x.jpg", titl="Wedding photo"))
        assert media.title == "Wedding photo"

    def test_none_when_absent(self) -> None:
        assert Media(_media_node(file="x.jpg")).title is None

    def test_none_when_file_itself_absent(self) -> None:
        assert Media(_media_node()).title is None


class TestRepeatedFile:
    """GEDCOM 5.5.5 pins ``OBJE.FILE`` at ``{1:1}`` — one file per record.

    (Multiple files per multimedia record was a 5.5.1 feature, dropped in
    5.5.5.) A file with two ``FILE`` sub-records is therefore malformed,
    and — as everywhere else in this library — is tolerated by taking the
    first rather than raising. What matters is that the three accessors
    stay *consistent*: ``format`` and ``title`` must describe the same
    file that ``file`` returns, never be spliced from a different one.
    """

    def _two_file_node(self) -> GedcomNode:
        node = GedcomNode(level=0, tag="OBJE", xref_id="@O1@")
        for path, form, titl in (
            ("first.jpg", "jpeg", "First photo"),
            ("second.png", "png", "Second photo"),
        ):
            file_node = GedcomNode(level=1, tag="FILE", value=path)
            file_node.add_child(GedcomNode(level=2, tag="FORM", value=form))
            file_node.add_child(GedcomNode(level=2, tag="TITL", value=titl))
            node.add_child(file_node)
        return node

    def test_first_file_wins(self) -> None:
        assert Media(self._two_file_node()).file == "first.jpg"

    def test_format_and_title_come_from_the_same_file_as_file(self) -> None:
        media = Media(self._two_file_node())
        assert (media.file, media.format, media.title) == ("first.jpg", "jpeg", "First photo")

    def test_second_files_metadata_is_not_used_as_a_fallback(self) -> None:
        # The first FILE carries no FORM/TITL; those must read as absent
        # rather than silently borrowing the second file's metadata.
        node = GedcomNode(level=0, tag="OBJE", xref_id="@O1@")
        node.add_child(GedcomNode(level=1, tag="FILE", value="bare.jpg"))
        second = GedcomNode(level=1, tag="FILE", value="other.png")
        second.add_child(GedcomNode(level=2, tag="FORM", value="png"))
        second.add_child(GedcomNode(level=2, tag="TITL", value="Other"))
        node.add_child(second)

        media = Media(node)
        assert media.file == "bare.jpg"
        assert media.format is None
        assert media.title is None
