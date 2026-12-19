"""Finding the people who may still be alive, and hiding who they are.

Handing a family file to a cousin, a forum, or a hosting site means
handing over the personal data of everyone in it who is still alive.
This module implements the usual rule for spotting them — no recorded
death, and born recently enough — and the export-time scrub that follows
from it.

The intended sequence keeps the working document intact, because
``extract`` copies and ``anonymize_living`` does not::

    public = extract(document, hourglass(me))
    anonymize_living(public, born_after=1930)
    public.save("public.ged")
"""

from __future__ import annotations

from piast.analysis.sets import IndividualSet
from piast.model.document import GedcomDocument
from piast.model.individual import Individual
from piast.util.dates import APPROXIMATE_YEARS, parse_date_value


def is_living(
    person: Individual, *, born_after: int, unknown_birth_is_living: bool = True
) -> bool:
    """Whether ``person`` must be treated as possibly still alive.

    Two signals, in order: a ``DEAT`` event settles the question — the
    tag alone counts, even without a date, since requiring one would
    resurrect everyone whose death year was never recorded. Otherwise the
    birth year decides, and where the date allows several, the latest of
    them: 1960 for "BET 1900 AND 1960", ten years on for "ABT 1900".
    Hiding somebody dead can be undone, showing somebody alive cannot.

    The cutoff is an explicit year rather than "less than N years ago" on
    purpose: an export that depends on today's date produces a different
    file every year and cannot be tested.

    Args:
        person: The individual to judge.
        born_after: Birth years strictly greater than this count as
            possibly living. The year itself does not.
        unknown_birth_is_living: What to do when nothing says how late the
            birth may have been: no ``BIRT``, no ``DATE``, a date phrase
            nothing can be read out of, or an open "AFT 1900". ``True`` by
            default — without evidence, the privacy-safe answer is to
            assume the person may be alive.

    Returns:
        ``True`` if the person should be treated as living.
    """
    if person.death is not None:
        return False
    latest, may_be_later = _latest_birth_year(person)
    if latest is not None and latest > born_after:
        return True
    return may_be_later and unknown_birth_is_living


def living_individuals(
    document: GedcomDocument, *, born_after: int, unknown_birth_is_living: bool = True
) -> IndividualSet:
    """Selects everyone in ``document`` that ``is_living`` considers alive.

    Args:
        document: The document to scan.
        born_after: Birth-year cutoff, as in ``is_living``.
        unknown_birth_is_living: How to treat an unknown birth year, as
            in ``is_living``.

    Returns:
        The matching individuals in document order. Being an
        ``IndividualSet``, it composes: ``IndividualSet(doc.individuals)
        - living_individuals(doc, born_after=1930)`` is everyone safe to
        publish in full.
    """
    return IndividualSet(
        person
        for person in document.individuals
        if is_living(
            person, born_after=born_after, unknown_birth_is_living=unknown_birth_is_living
        )
    )


def anonymize_living(
    document: GedcomDocument,
    *,
    born_after: int,
    placeholder: str = "Living",
    unknown_birth_is_living: bool = True,
) -> IndividualSet:
    """Strips identifying data from everyone who may still be alive.

    Calls ``Individual.anonymize`` on each person ``living_individuals``
    finds, **modifying ``document`` in place** — run it on a copy made by
    ``piast.analysis.extract.extract`` if the original is still needed.

    Only ``INDI`` records are touched. A ``FAM`` record's own contents —
    most notably a ``MARR`` date — are left as they are, even when both
    spouses are living: scrubbing shared events is a separate decision
    (whose event is it?) and is deliberately not made here.

    Args:
        document: The document to scrub, in place.
        born_after: Birth-year cutoff, as in ``is_living``.
        placeholder: The text every ``NAME`` line of an anonymized person
            is replaced with.
        unknown_birth_is_living: How to treat an unknown birth year, as
            in ``is_living``.

    Returns:
        The individuals that were anonymized, so a caller can report or
        double-check them.
    """
    anonymized = living_individuals(
        document, born_after=born_after, unknown_birth_is_living=unknown_birth_is_living
    )
    for person in anonymized:
        person.anonymize(placeholder=placeholder)
    return anonymized


def _latest_birth_year(person: Individual) -> tuple[int | None, bool]:
    """The latest year ``person``'s ``BIRT`` allows, as far as it can be read.

    Args:
        person: The individual whose birth year is wanted.

    Returns:
        The latest year the date names, or ``None`` when there is no date
        or no year in it, and whether the birth may have been later still:
        ``True`` for "AFT 1900", for a range without a readable end, and
        when there is no year at all.
    """
    birth = person.birth
    if birth is None or birth.date is None:
        return None, True
    value = parse_date_value(birth.date)
    years = [
        year
        for date in (value.date, value.date2)
        if date is not None
        for year in (date.year, date.dual_style_year)
        if year is not None
    ]
    if not years:
        return None, True
    if value.kind == "approximated":
        return max(years) + APPROXIMATE_YEARS, False
    return max(years), value.modifier in ("AFT", "BET", "FROM") and value.date2 is None
