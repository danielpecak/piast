"""Tests for the package's top-level public API.

``parse_file`` is the library's entry point, so it must be reachable as
``from piast import parse_file`` rather than only from the module it
happens to be defined in. These also guard ``__all__`` against drifting
away from what is actually importable.
"""

from __future__ import annotations

from pathlib import Path

import piast


class TestEntryPointIsImportableFromTheTopLevel:
    def test_parse_file_is_exported(self) -> None:
        assert callable(piast.parse_file)

    def test_parse_file_is_the_one_from_model_document(self) -> None:
        from piast.model.document import parse_file

        assert piast.parse_file is parse_file

    def test_parse_file_works_through_the_top_level_name(self, tmp_path: Path) -> None:
        path = tmp_path / "minimal.ged"
        path.write_text(
            "\n".join(
                [
                    "0 HEAD",
                    "1 GEDC",
                    "2 VERS 5.5.5",
                    "2 FORM LINEAGE-LINKED",
                    "3 VERS 5.5.5",
                    "1 CHAR UTF-8",
                    "0 @I1@ INDI",
                    "1 NAME Jan /Odonic/",
                    "0 TRLR",
                ]
            ),
            encoding="utf-8-sig",
        )

        doc = piast.parse_file(path)

        assert [i.name.value for i in doc.individuals] == ["Jan /Odonic/"]


class TestCoreTypesAreExported:
    def test_every_documented_name_is_present(self) -> None:
        expected = {
            "parse_file",
            "GedcomDocument",
            "GedcomNode",
            "Individual",
            "Name",
            "Family",
            "Event",
            "Note",
            "Source",
            "Repository",
            "Media",
        }
        assert expected <= set(piast.__all__)

    def test_exported_types_are_the_canonical_classes(self) -> None:
        from piast.model.individual import Individual
        from piast.model.source import Repository

        assert piast.Individual is Individual
        assert piast.Repository is Repository


class TestAllStaysConsistent:
    def test_every_name_in_all_is_actually_importable(self) -> None:
        missing = [name for name in piast.__all__ if not hasattr(piast, name)]
        assert missing == []

    def test_all_has_no_duplicates(self) -> None:
        assert len(piast.__all__) == len(set(piast.__all__))
