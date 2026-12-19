"""Tests for piast.model.source.Source and Repository."""

from __future__ import annotations

from piast.model.source import Repository, Source
from piast.parser.node import GedcomNode
from tests.conftest import BuildDocument


def _source_node(**fields: str) -> GedcomNode:
    node = GedcomNode(level=0, tag="SOUR", xref_id="@S1@")
    for tag, value in fields.items():
        node.add_child(GedcomNode(level=1, tag=tag.upper(), value=value))
    return node


class TestSourceXrefId:
    def test_returns_the_records_xref(self) -> None:
        assert Source(_source_node()).xref_id == "@S1@"


class TestSourceAuthor:
    def test_returns_auth_value(self) -> None:
        assert Source(_source_node(auth="Gall Anonim")).author == "Gall Anonim"

    def test_none_when_absent(self) -> None:
        assert Source(_source_node()).author is None


class TestSourceTitle:
    def test_returns_titl_value(self) -> None:
        assert Source(_source_node(titl="Parish Register 1850")).title == "Parish Register 1850"

    def test_none_when_absent(self) -> None:
        assert Source(_source_node()).title is None


class TestSourcePublicationFacts:
    def test_returns_publ_value(self) -> None:
        source = Source(_source_node(publ="Warsaw Archive, 1900"))
        assert source.publication_facts == "Warsaw Archive, 1900"

    def test_none_when_absent(self) -> None:
        assert Source(_source_node()).publication_facts is None


class TestSourceText:
    def test_returns_text_value(self) -> None:
        source = Source(_source_node(text="Transcribed excerpt..."))
        assert source.text == "Transcribed excerpt..."

    def test_none_when_absent(self) -> None:
        assert Source(_source_node()).text is None


class TestSourceMultiLineText:
    """``SOUR.TEXT`` is the field most likely to be a long CONT/CONC block.

    A transcribed record excerpt runs to paragraphs, so the model layer
    must surface the reassembled value, not the first physical line.
    """

    def test_text_reassembles_cont_and_conc(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                "0 @S1@ SOUR",
                "1 TEXT Anno Domini 1850, die 3 Januarii, baptizatus est ",
                "2 CONC infans nomine Joannes,",
                "2 CONT filius Andreae et Mariannae.",
            ]
        )
        assert doc.sources[0].text == (
            "Anno Domini 1850, die 3 Januarii, baptizatus est infans nomine Joannes,\n"
            "filius Andreae et Mariannae."
        )

    def test_title_reassembles_continuations(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @S1@ SOUR", "1 TITL Parish register of ", "2 CONC St. Mary, Krakow"]
        )
        assert doc.sources[0].title == "Parish register of St. Mary, Krakow"


class TestSourceRepeatedTags:
    """Spec allows one TITL/AUTH/TEXT per SOUR; real exports still repeat them.

    Consistent with ``Individual.name``/``.birth``, the first occurrence
    wins rather than the last or an error — pinned here because nothing
    else in the suite states which one these accessors pick.
    """

    def test_first_titl_wins(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @S1@ SOUR", "1 TITL First title", "1 TITL Second title"])
        assert doc.sources[0].title == "First title"

    def test_first_auth_wins(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @S1@ SOUR", "1 AUTH First author", "1 AUTH Second author"])
        assert doc.sources[0].author == "First author"

    def test_first_text_wins(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @S1@ SOUR", "1 TEXT First text", "1 TEXT Second text"])
        assert doc.sources[0].text == "First text"


def _repo_node(name: str | None = None) -> GedcomNode:
    node = GedcomNode(level=0, tag="REPO", xref_id="@R1@")
    if name is not None:
        node.add_child(GedcomNode(level=1, tag="NAME", value=name))
    return node


class TestRepositoryXrefId:
    def test_returns_the_records_xref(self) -> None:
        assert Repository(_repo_node()).xref_id == "@R1@"


class TestRepositoryName:
    def test_returns_name_value(self) -> None:
        assert Repository(_repo_node(name="State Archive")).name == "State Archive"

    def test_none_when_missing_despite_being_mandatory_per_spec(self) -> None:
        # REPO.NAME is {1:1} (mandatory) per spec, but malformed data is
        # tolerated rather than raised, consistent with every other field
        # accessor in this library.
        assert Repository(_repo_node()).name is None
