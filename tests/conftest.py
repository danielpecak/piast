"""Shared pytest fixtures and configuration for the piast test suite."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from piast.model.document import GedcomDocument
from piast.parser.tokenizer import tokenize
from piast.parser.tree_builder import build_tree

FIXTURES_DIR = Path(__file__).parent / "fixtures"

BuildDocument = Callable[[list[str]], GedcomDocument]


def pytest_addoption(parser: pytest.Parser) -> None:
    """Registers the ``--run-slow`` opt-in flag.

    Tests marked ``slow`` (the integration suite against the ~30 MB
    real-world Gramps export) are skipped by default so a plain ``pytest``
    run stays fast. Pass ``--run-slow`` to include them.
    """
    parser.addoption(
        "--run-slow",
        action="store_true",
        default=False,
        help="run slow tests that need the large real-world GEDCOM fixture",
    )


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Deselects ``slow``-marked tests unless ``--run-slow`` was given."""
    if config.getoption("--run-slow"):
        return
    skip_slow = pytest.mark.skip(reason="needs --run-slow (large real-world fixture)")
    for item in items:
        if "slow" in item.keywords:
            item.add_marker(skip_slow)


@pytest.fixture
def fixtures_dir() -> Path:
    """Directory containing static .ged test fixture files."""
    return FIXTURES_DIR


@pytest.fixture
def minimal_gedcom_path() -> Path:
    """Path to a small, spec-valid GEDCOM 5.5.5 file.

    Contains one HEAD, one SUBM, three INDI (husband/wife/child) and one
    FAM tying them together, plus BIRT/DEAT/MARR events with DATE/PLAC.
    Intended as a first end-to-end fixture for tokenizer/node/tree_builder/
    document tests — not a substitute for dedicated edge-case fixtures
    (empty fields, CONC/CONT boundaries, malformed data, alternate
    encodings) that individual test modules should add as needed.
    """
    return FIXTURES_DIR / "minimal.ged"


@pytest.fixture
def minimal_gedcom_lines(minimal_gedcom_path: Path) -> list[str]:
    """The minimal fixture file's contents as a list of raw text lines."""
    return minimal_gedcom_path.read_text(encoding="utf-8").splitlines()


@pytest.fixture
def build_document() -> BuildDocument:
    """Factory building a ``GedcomDocument`` straight from raw GEDCOM lines.

    Skips the intermediate ``.ged`` file — model- and analysis-layer tests
    only need to exercise the typed layer (``Individual``/``Family``/
    ``GedcomDocument``), not file I/O or encoding, which are
    ``parse_file``'s concern.
    """

    def _build(lines: list[str]) -> GedcomDocument:
        return GedcomDocument(build_tree(tokenize(lines)))

    return _build


SAMPLE_TREE_LINES = """\
0 HEAD
1 GEDC
2 VERS 5.5.5
2 FORM LINEAGE-LINKED
3 VERS 5.5.5
1 CHAR UTF-8
1 SUBM @U1@
0 @U1@ SUBM
1 NAME Test Submitter
0 @I1@ INDI
1 NAME Jan /Odonic/
1 SEX M
1 BIRT
2 DATE 1 JAN 1950
2 PLAC Krakow, Poland
1 FAMC @F1@
1 FAMC @F9@
2 PEDI adopted
1 FAMS @F3@
1 NOTE @N1@
0 @I2@ INDI
1 NAME Piotr /Odonic/
1 SEX M
1 BIRT
2 DATE 1920
1 DEAT
2 DATE 1990
1 FAMC @F2@
1 FAMS @F1@
1 SOUR @S1@
0 @I3@ INDI
1 NAME Anna /Odonic/
1 SEX F
1 BIRT
2 DATE 1925
1 DEAT
2 DATE 2000
1 FAMS @F1@
0 @I4@ INDI
1 NAME Jozef /Odonic/
1 SEX M
1 BIRT
2 DATE 1890
1 DEAT
2 DATE 1960
1 FAMS @F2@
0 @I5@ INDI
1 NAME Maria /Odonic/
1 SEX F
1 BIRT
2 DATE 1895
1 DEAT
2 DATE 1970
1 FAMS @F2@
0 @I6@ INDI
1 NAME Ewa /Odonic/
1 SEX F
1 BIRT
2 DATE 1955
1 FAMC @F1@
1 OBJE @O1@
0 @I7@ INDI
1 NAME Zofia /Babenberg/
1 SEX F
1 BIRT
2 DATE 1952
1 FAMS @F3@
0 @I8@ INDI
1 NAME Marek /Odonic/
1 SEX M
1 BIRT
2 DATE 1980
1 FAMC @F3@
1 FAMS @F4@
0 @I9@ INDI
1 NAME Ola /Salicka/
1 SEX F
1 BIRT
2 DATE 1982
1 FAMS @F4@
0 @I10@ INDI
1 NAME Kuba /Odonic/
1 SEX M
1 BIRT
2 DATE 2010
1 FAMC @F4@
0 @I11@ INDI
1 NAME Stefan /Adamczyk/
1 SEX M
1 FAMS @F9@
0 @I12@ INDI
1 NAME Karol /Wyspianski/
1 SEX M
1 BIRT
2 DATE 1900
1 DEAT
2 DATE 1975
1 FAMS @F5@
0 @I13@ INDI
1 NAME Helena /Wyspianska/
1 SEX F
1 BIRT
2 DATE 1905
1 DEAT
2 DATE 1980
1 FAMS @F5@
0 @F1@ FAM
1 HUSB @I2@
1 WIFE @I3@
1 CHIL @I1@
1 CHIL @I6@
1 MARR
2 DATE 1948
0 @F2@ FAM
1 HUSB @I4@
1 WIFE @I5@
1 CHIL @I2@
0 @F3@ FAM
1 HUSB @I1@
1 WIFE @I7@
1 CHIL @I8@
0 @F4@ FAM
1 HUSB @I8@
1 WIFE @I9@
1 CHIL @I10@
0 @F5@ FAM
1 HUSB @I12@
1 WIFE @I13@
0 @F9@ FAM
1 HUSB @I11@
1 CHIL @I1@
0 @N1@ NOTE Jan is the proband of this test tree.
0 @S1@ SOUR
1 TITL Parish register of Krakow
1 REPO @R1@
0 @R1@ REPO
1 NAME Archiwum Panstwowe w Krakowie
0 @O1@ OBJE
1 FILE ewa.jpg
2 FORM jpg
0 TRLR
""".splitlines()
"""One small pedigree, described once, so tests share a mental picture:

- ``@I1@`` Jan is the proband. He has a birth family (``@F1@``) *and* an
  adoptive one (``@F9@``, ``PEDI adopted``) — the pair that makes the
  pedigree filter observable.
- Above him: parents ``@I2@``/``@I3@`` (``@F1@``) and paternal
  grandparents ``@I4@``/``@I5@`` (``@F2@``). His sister ``@I6@`` is the
  collateral relative that must never show up in a direct-ancestor
  selection.
- Below him: wife ``@I7@`` and son ``@I8@`` (``@F3@``), then ``@I8@``'s
  wife ``@I9@`` and their son ``@I10@`` (``@F4@``).
- ``@I12@``/``@I13@`` (``@F5@``) are a second, entirely disconnected
  island — every real-world GEDCOM has a few.
- Supporting records: ``@N1@`` (note on Jan), ``@S1@`` (source cited by
  ``@I2@``) pointing at repository ``@R1@``, and ``@O1@``, a photo linked
  only from sister ``@I6@`` — the record that must be dropped when she is.

Death dates are deliberately uneven: ``@I2@``-``@I5@`` and ``@I12@``/
``@I13@`` are dead, everyone else is not, and ``@I11@`` (the adoptive
father) has neither a birth nor a death date, which is the case the
privacy rules have to take a stance on. Every date is consistent with
every other, so the tree doubles as the "nothing to report" case for
``piast.validation.plausibility``.
"""


@pytest.fixture
def sample_tree(build_document: BuildDocument) -> GedcomDocument:
    """The pedigree described at ``SAMPLE_TREE_LINES``, parsed."""
    return build_document(SAMPLE_TREE_LINES)
