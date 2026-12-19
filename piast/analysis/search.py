"""Finding people in a document by the names they were recorded under.

Sits where it does because it joins two layers that stay apart on
purpose: ``piast.matching`` knows how to compare names and nothing about
documents, while the model knows records and nothing about fuzzy
matching. This module is the one place that knows both.

The wrinkle it exists to handle is that a person carries more names than
their ``NAME`` line shows. A woman in a Polish parish file is recorded
under her maiden name, and the surname everybody knew her by lives in
``_MARNM`` — not in GEDCOM 5.5.5 at all, but written by MyHeritage,
Family Tree Builder and others, and the difference between finding her
and not.
"""

from __future__ import annotations

from piast.analysis.sets import IndividualSet
from piast.matching.tokens import is_name_subset
from piast.model.document import GedcomDocument
from piast.model.individual import Individual

_MARRIED_SURNAME_TAG = "_MARNM"
"""A married surname, as written by MyHeritage and others.

Not part of GEDCOM 5.5.5 — hence read through ``raw_node``, which is
what read access to it is for, rather than promoted to a property on
``Name``. A vendor tag in a search helper is a reasonable place for this
knowledge; a vendor tag in the typed model would not be.
"""


def searchable_names(person: Individual) -> list[str]:
    """Every name ``person`` might reasonably be looked up by.

    Args:
        person: The individual whose names are wanted.

    Returns:
        The value of each ``NAME`` record, plus one variant per
        ``_MARNM`` married surname — that person's given names with the
        married surname substituted, in GEDCOM's ``Given /Surname/``
        shape so it compares like any other name. Empty for a record
        with no usable ``NAME`` line.
    """
    found: list[str] = []
    for node in person.raw_node.children_by_tag("NAME"):
        name = node.text
        if name:
            found.append(name)
        for married in node.children_by_tag(_MARRIED_SURNAME_TAG):
            if not married.text:
                continue
            given = name.split("/")[0].strip() if name else ""
            found.append(f"{given} /{married.text}/".lstrip())
    return found


def find_by_name(
    document: GedcomDocument, query: str, *, fold_diacritics: bool = True
) -> IndividualSet:
    """Finds everyone in ``document`` whose recorded names match ``query``.

    Matching is by name *tokens* in order, so the query needs neither
    the ``/surname/`` slashes nor the middle names: "Judyta Salicka"
    finds "Judyta Maria /Salicka/". See
    ``piast.matching.tokens.is_name_subset`` for exactly what that admits,
    and what it does not — "Salicka Judyta" is not a match, since the
    order carries meaning.

    A set comes back rather than one person because a name identifies
    nobody: the Piast dynasty alone counts thirteen men called Bolesław, and
    quietly returning the first would be a bug in every caller that
    assumed otherwise.

    Args:
        document: The document to search.
        query: The name to look for, in any of the forms above.
        fold_diacritics: Whether to ignore Polish diacritics on both
            sides, so "Wladyslaw Lokietek" finds "Władysław Łokietek" (``True`` by
            default — records transcribed without them are common).

    Returns:
        The matching individuals, in document order.
    """
    return IndividualSet(
        person
        for person in document.individuals
        if any(
            is_name_subset(query, name, fold_diacritics=fold_diacritics)
            for name in searchable_names(person)
        )
    )
