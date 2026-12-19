"""piast — a Python library for reading, analysing, and writing GEDCOM 5.5.5 files.

The entry point is ``parse_file``:

    >>> from piast import parse_file
    >>> doc = parse_file("family.ged")           # doctest: +SKIP
    >>> doc.get("@I1@").name.value               # doctest: +SKIP
    'Judyta Maria /Salicka/'

Re-exported here are the entry point and the record types a caller is
likely to name (in a type hint, an ``isinstance`` check, or when building
a document by hand). The more specialized corners keep their own module
namespaces, since they read better qualified than bare:

- ``piast.validation.validator.validate`` — GEDCOM 5.5.5 conformance
- ``piast.util.dates`` — ``DATE_VALUE`` parsing
- ``piast.matching`` — fuzzy name matching
- ``piast.analysis`` — selecting, cutting and anonymizing subsets of a
  document
"""

from __future__ import annotations

from piast.model.document import GedcomDocument, parse_file
from piast.model.event import Event
from piast.model.family import Family
from piast.model.individual import Individual, Name
from piast.model.media import Media
from piast.model.note import Note
from piast.model.source import Repository, Source
from piast.parser.node import GedcomNode

__all__ = [
    "Event",
    "Family",
    "GedcomDocument",
    "GedcomNode",
    "Individual",
    "Media",
    "Name",
    "Note",
    "Repository",
    "Source",
    "parse_file",
]
