"""Turning a record into the short text a drawing puts next to it.

Shared by every renderer in this package rather than copied into each:
a chart, a map and a table disagreeing about how to write one person's
name would look like three different people.

Deliberately thin. Anything richer than a name and a lifespan is a
presentation decision that belongs to the caller — the same line
``Individual.summary`` draws.
"""

from __future__ import annotations

from piast.model.individual import Individual
from piast.util.dates import format_date_value

YEAR = "{year}"
"""Date template for a label — a lifespan wants years, not full dates."""

EN_DASH = "–"
"""Separates the two ends of a lifespan, as typography expects."""


def display_name(person: Individual) -> str:
    """``"Jan /Mieszkowic/"`` as ``"Jan Mieszkowic"``, falling back to the xref.

    The surname slashes are GEDCOM's way of marking which word is the
    surname; they are markup, not part of anybody's name. A record with
    nothing usable on its ``NAME`` line is labelled with its xref rather
    than left blank — an unlabelled mark in a drawing is
    indistinguishable from a rendering bug.

    Args:
        person: The individual to name.

    Returns:
        The display name, never empty.
    """
    raw = person.name.value if person.name is not None else None
    cleaned = " ".join(raw.replace("/", " ").split()) if raw else ""
    return cleaned or person.xref_id


def lifespan(person: Individual) -> str:
    """``"1901–1975"``, with either side left open, or empty for neither.

    Years only, and only the ones the file states. An approximate or
    unparseable date is kept exactly as written (``"ABT 1943"`` stays
    ``"ABT 1943"``) rather than flattened to a firm year — the same
    refusal to guess that ``format_date_value`` is built on.

    Args:
        person: The individual whose dates to render.

    Returns:
        The lifespan, or ``""`` when the file gives neither date.
    """
    birth = person.birth.date if person.birth is not None else None
    death = person.death.date if person.death is not None else None
    born = format_date_value(birth, YEAR)
    died = format_date_value(death, YEAR)
    return f"{born}{EN_DASH}{died}" if born or died else ""
