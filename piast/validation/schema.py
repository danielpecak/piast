"""GEDCOM 5.5.5 spec rules used by the validator: cardinality and closed value sets.

Scoped to the tags this library's typed model exposes (``INDI``, ``FAM``,
``NAME``, event details, the Basic GEDCOM header, ``FAMC``'s ``PEDI``) —
not the full GEDCOM 5.5.5 grammar (``SOUR``, ``REPO``, ``OBJE``, ``NOTE``,
``ASSO``, ... are out of scope until the model grows to cover them).
"""

from __future__ import annotations

AT_MOST_ONE: dict[tuple[str, str], int] = {
    ("HEAD", "GEDC"): 1,
    ("HEAD", "CHAR"): 1,
    ("GEDC", "VERS"): 1,
    ("GEDC", "FORM"): 1,
    ("FORM", "VERS"): 1,
    ("INDI", "SEX"): 1,
    ("FAM", "HUSB"): 1,
    ("FAM", "WIFE"): 1,
    ("FAMC", "PEDI"): 1,
    ("NAME", "NPFX"): 1,
    ("NAME", "NSFX"): 1,
    ("BIRT", "DATE"): 1,
    ("BIRT", "PLAC"): 1,
    ("BIRT", "CAUS"): 1,
    ("DEAT", "DATE"): 1,
    ("DEAT", "PLAC"): 1,
    ("DEAT", "CAUS"): 1,
    # MULTIMEDIA_RECORD. GEDCOM 5.5.5 pins OBJE.FILE at {1:1} — one file
    # per multimedia record, a deliberate narrowing of 5.5.1's {1:M}.
    ("OBJE", "FILE"): 1,
    ("FILE", "FORM"): 1,
    ("FILE", "TITL"): 1,
    ("FORM", "TYPE"): 1,
    # ASSOCIATION_STRUCTURE. ASSO itself is {0:M} (a person may have any
    # number of associations), but each one names exactly one relationship.
    ("ASSO", "RELA"): 1,
    # SOURCE_CITATION. These hang off a SOUR *citation*; the SOUR *record*
    # has none of them, so a single table entry serves both readings of the
    # tag. DATA.TEXT stays uncapped ({0:M}) — several excerpts from one
    # source are normal — as do the citation's NOTE and OBJE links.
    ("SOUR", "PAGE"): 1,
    ("SOUR", "EVEN"): 1,
    ("SOUR", "DATA"): 1,
    ("SOUR", "QUAY"): 1,
    ("EVEN", "ROLE"): 1,
    ("DATA", "DATE"): 1,
    # SOURCE_REPOSITORY_CITATION. Narrower in 5.5.5 than in 5.5.1, which
    # allowed a repository citation to repeat its call number.
    ("REPO", "CALN"): 1,
    ("CALN", "MEDI"): 1,
}
"""Maps ``(parent_tag, child_tag)`` -> the max times ``child_tag`` may occur
directly under ``parent_tag`` (every entry here is a GEDCOM 5.5.5 ``{0:1}``
cardinality). A pair absent from this table is unconstrained by it — e.g.
``INDI``/``NAME`` and ``FAM``/``CHIL`` are legitimately ``{0:M}``.

Keyed by tag pair alone, not by full ancestor path: sufficient because the
table is deliberately scoped to a small set of tags whose meaning doesn't
change with context (unlike, say, GEDCOM's multimedia ``FORM``, which this
table does not attempt to cover).
"""

REQUIRED_CHILD: frozenset[tuple[str, str]] = frozenset(
    {
        ("ASSO", "RELA"),
    }
)
"""``(parent_tag, child_tag)`` pairs where the child is *mandatory*.

The other half of a GEDCOM ``{1:1}``: ``AT_MOST_ONE`` says "no more than
one", this says "no fewer". An ``ASSO`` without a ``RELA`` states that two
people are associated without saying how, which the spec does not permit.

Only unambiguous pairs belong here, for the same reason as
``OPTIONAL_POINTER_TARGET_TAG``: the table is keyed by tag alone, so a tag
meaning two different things in two places cannot be expressed. That rules
out several ``{1:1}`` rules that look like candidates —
``MULTIMEDIA_RECORD``'s ``OBJE.FILE`` and ``SOURCE_REPOSITORY_CITATION``'s
``REPO.NAME`` are mandatory in the *record*, but a ``MULTIMEDIA_LINK`` /
repository citation is a bare pointer with the same tag and no such child.
Adding them here would flag every valid link.
"""

VALID_CHAR_VALUES = frozenset({"UTF-8", "UTF-16"})
"""GEDCOM 5.5.5 removed ANSEL; ``HEAD.CHAR`` must be one of these two."""

VALID_SEX_VALUES = frozenset({"M", "F", "X", "U"})
"""``<SEX_VALUE>``: Male, Female, Intersex, Unknown."""

VALID_PEDI_VALUES = frozenset({"birth", "adopted", "foster"})
"""``<PEDIGREE_LINKAGE_TYPE>`` values for ``FAMC.PEDI``."""

POINTER_TARGET_TAG: dict[str, str] = {
    "FAMC": "FAM",
    "FAMS": "FAM",
    "HUSB": "INDI",
    "WIFE": "INDI",
    "CHIL": "INDI",
    "OBJE": "OBJE",
    "REPO": "REPO",
    # "The association pointer only associates INDI records to INDI
    # records" — an ASSO aimed at a FAM is an error, not a variant.
    "ASSO": "INDI",
}
"""Maps a pointer tag to the top-level record tag it must resolve to.

These carry a pointer and nothing else, so a value that isn't a valid
xref is itself an error. (A top-level ``OBJE``/``REPO`` *record* line
carries no value at all, so it is never mistaken for a pointer.)
"""

OPTIONAL_POINTER_TARGET_TAG: dict[str, str] = {
    "NOTE": "NOTE",
    "SOUR": "SOUR",
}
"""Maps a tag whose value is *either* a pointer or literal text.

Kept apart from ``POINTER_TARGET_TAG`` because these two cannot be
validated the same way — treating them as always-pointers reports errors
on entirely valid files:

- ``NOTE`` is a pointer (``1 NOTE @N1@``) or the note text itself
  (``1 NOTE Died of typhus``), and a top-level ``NOTE`` record carries
  its text on the record line;
- ``SOUR`` is a pointer under ``INDI``/``FAM``/an event, but under
  ``HEAD`` it is the ``<APPROVED_SYSTEM_ID>`` of the writing program
  (``1 SOUR Gramps``) — a plain string.

So a value here is checked only when it actually looks like an xref;
otherwise it is text and nothing is claimed about it.
"""
