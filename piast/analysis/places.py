"""Where a document says things happened.

The layer that knows both halves: the model, which holds records, and
``piast.geo``, which holds coordinates and deliberately knows nothing
about GEDCOM. So the one piece of GEDCOM-specific geography — that a
file writes a latitude as ``N52.4064`` under ``PLAC.MAP`` — lives here
rather than in ``piast.geo``, and the gazetteer stays a plain name-to-
coordinate table usable for anything.

``group_by_place`` is the choke point between the two: it is the only
function that turns written place names into points, and both renderers
in ``piast.export`` go through it. It drops what it cannot locate, in
silence and on purpose — ``Gazetteer.missing`` is the function that
reports those, and inventing a coordinate is the one thing this package
must never do.

Typical use::

    from piast.analysis.places import event_places, group_by_place
    from piast.geo.gazetteer import Gazetteer

    occurrences = event_places(document)
    gazetteer = Gazetteer.load("gazetteer.csv")
    print(gazetteer.missing(o.place for o in occurrences))   # what to add
    groups = group_by_place(occurrences, gazetteer)          # what to draw
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass

from piast.geo.gazetteer import Gazetteer, locality_key
from piast.model.document import GedcomDocument
from piast.model.family import Family
from piast.model.individual import Individual
from piast.parser.node import GedcomNode
from piast.util.dates import parse_date_value

DEFAULT_EVENT_TAGS = ("BIRT", "MARR", "DEAT")
"""The three events a genealogical map is normally about.

Pass ``tags=None`` to sweep up every event that carries a place instead —
``RESI`` and the tags exporters invent included.
"""

_COORDINATE_SIGNS = {"N": 1.0, "S": -1.0, "E": 1.0, "W": -1.0}
"""GEDCOM writes a hemisphere as a letter rather than as a sign."""


def parse_coordinate(raw: str) -> float | None:
    """Reads one ``LATI``/``LONG`` value as a signed number of degrees.

    Accepts GEDCOM's hemisphere-letter form (``N52.4064``, ``W73.9352``)
    and the plain signed form that some writers produce anyway
    (``-33.8688``).

    Never raises: an unreadable value yields ``None``, the same stance
    ``piast.util.dates`` takes, because a file being wrong about a
    coordinate is not a reason to refuse to draw the rest of the map.

    Args:
        raw: The value of a ``LATI`` or ``LONG`` line.

    Returns:
        Degrees north (for a latitude) or east (for a longitude), or
        ``None`` if the value cannot be read.
    """
    text = raw.strip()
    if not text:
        return None
    sign = _COORDINATE_SIGNS.get(text[:1].upper())
    if sign is not None:
        text = text[1:]
    try:
        degrees = float(text)
    except ValueError:
        return None
    if not math.isfinite(degrees):
        return None
    return degrees * (sign if sign is not None else 1.0)


def _map_coordinates(place_node: GedcomNode) -> tuple[float, float] | None:
    """Reads ``PLAC.MAP.LATI``/``LONG``, if both are present and readable.

    Args:
        place_node: A ``PLAC`` node.

    Returns:
        ``(latitude, longitude)``, or ``None`` when the map is absent,
        half-written, unreadable or outside the possible range. Half a
        coordinate is no coordinate.
    """
    map_node = place_node.child_by_tag("MAP")
    if map_node is None:
        return None
    latitude_node = map_node.child_by_tag("LATI")
    longitude_node = map_node.child_by_tag("LONG")
    if latitude_node is None or longitude_node is None:
        return None
    latitude = parse_coordinate(latitude_node.text or "")
    longitude = parse_coordinate(longitude_node.text or "")
    if latitude is None or longitude is None:
        return None
    if not -90.0 <= latitude <= 90.0 or not -180.0 <= longitude <= 180.0:
        return None
    return latitude, longitude


def _year(event_node: GedcomNode) -> int | None:
    """The first year an event's ``DATE`` offers, or ``None``.

    "First" rather than "the" because a ``DATE`` may name two: for
    ``BET 1900 AND 1905`` this is 1900. Good enough to colour or filter a
    map by period, and honest about being an endpoint rather than a fact.
    """
    date_node = event_node.child_by_tag("DATE")
    if date_node is None or not date_node.text:
        return None
    value = parse_date_value(date_node.text)
    for date in (value.date, value.date2):
        if date is not None and date.year is not None:
            return date.year
    return None


@dataclass(frozen=True, slots=True)
class PlaceEvent:
    """One event, at one place, as a record states it.

    Attributes:
        place: The ``PLAC`` value exactly as written, hierarchy and all.
            Kept verbatim so that the report of what still needs
            geocoding names the string a person would search the file for.
        tag: The event's tag (``"BIRT"``, ``"MARR"``, ``"RESI"``, ...).
        year: The first year the event's ``DATE`` offers, or ``None``.
        coordinates: ``(latitude, longitude)`` from the file's own
            ``PLAC.MAP``, or ``None``, which is the usual case.
        person: The individual whose event this is, or ``None`` for a
            family event.
        family: The family whose event this is, or ``None`` for an
            individual event.
    """

    place: str
    tag: str
    year: int | None
    coordinates: tuple[float, float] | None
    person: Individual | None
    family: Family | None


@dataclass(frozen=True, slots=True)
class Migration:
    """One person's birthplace against their place of death.

    A crude measure of a life's movement, and the only one a GEDCOM
    normally supports: it says nothing about the route, and a person who
    moved away and came home to die does not appear here at all.

    Attributes:
        person: Whose life this is.
        origin: The birthplace, as written.
        destination: The place of death, as written.
        birth_year: Year of birth, or ``None``.
        death_year: Year of death, or ``None``.
    """

    person: Individual
    origin: str
    destination: str
    birth_year: int | None
    death_year: int | None


@dataclass(frozen=True, slots=True)
class PlaceGroup:
    """Every event of one kind at one point — that is, one circle.

    Attributes:
        place: The name to label the point with.
        tag: The event tag shared by everything in the group.
        latitude: Degrees north.
        longitude: Degrees east.
        count: How many events. The number a circle's **area** encodes.
        events: The events themselves, in the order they were found, for
            a caller that wants names in a tooltip or a legend.
    """

    place: str
    tag: str
    latitude: float
    longitude: float
    count: int
    events: tuple[PlaceEvent, ...]


@dataclass(frozen=True, slots=True)
class MigrationRoute:
    """Everyone who went from one point to another — that is, one arrow.

    Attributes:
        origin: Name of the point departed from.
        destination: Name of the point arrived at.
        origin_latitude: Degrees north of the origin.
        origin_longitude: Degrees east of the origin.
        destination_latitude: Degrees north of the destination.
        destination_longitude: Degrees east of the destination.
        count: How many people. The number an arrow's width encodes.
        migrations: The individual moves behind the arrow.
    """

    origin: str
    destination: str
    origin_latitude: float
    origin_longitude: float
    destination_latitude: float
    destination_longitude: float
    count: int
    migrations: tuple[Migration, ...]


def _selected_events(record: GedcomNode, tags: Collection[str] | None) -> list[GedcomNode]:
    """The record's sub-nodes to treat as place-bearing events.

    With ``tags=None`` an event is recognized by shape — any sub-node
    carrying a ``PLAC`` — which is how vendor tags like ``_MILT`` get
    mapped. That is the same trick ``source_coverage`` uses, and for the
    same reason: the list of event tags in the wild is open-ended.
    """
    if tags is None:
        return [child for child in record.children if child.child_by_tag("PLAC") is not None]
    return [child for child in record.children if child.tag in tags]


def event_places(
    document: GedcomDocument,
    *,
    tags: Collection[str] | None = DEFAULT_EVENT_TAGS,
    people: Iterable[Individual] | None = None,
) -> list[PlaceEvent]:
    """Collects every place a document names, event by event.

    One entry per event, not per place: two people born in one village
    give two entries, and so do two conflicting ``BIRT`` records for one
    person — a map that quietly kept one of those would hide the
    disagreement it exists to show. Grouping into circles is
    ``group_by_place``'s job.

    Args:
        document: The document to read.
        tags: Which event tags to collect. Defaults to birth, marriage and
            death; pass ``None`` to take every event carrying a place, or
            any collection of tags to choose.
        people: Restrict to these individuals. A family event is kept when
            **either spouse** is among them — a marriage belongs to the
            couple, and being their child does not make it yours. Defaults
            to everybody.

    Returns:
        The occurrences, individuals' events first in document order, then
        families'. Events whose ``PLAC`` is missing or blank are absent.
    """
    chosen = None if people is None else {person.xref_id for person in people}
    found: list[PlaceEvent] = []

    for individual in document.individuals:
        if chosen is not None and individual.xref_id not in chosen:
            continue
        found.extend(_places_of(individual.raw_node, tags, person=individual, family=None))

    for family in document.families:
        if chosen is not None and not _has_chosen_spouse(family, chosen):
            continue
        found.extend(_places_of(family.raw_node, tags, person=None, family=family))

    return found


def _has_chosen_spouse(family: Family, chosen: set[str]) -> bool:
    """Whether either spouse of ``family`` is in the selection."""
    return any(
        spouse is not None and spouse.xref_id in chosen for spouse in (family.husband, family.wife)
    )


def _places_of(
    record: GedcomNode,
    tags: Collection[str] | None,
    *,
    person: Individual | None,
    family: Family | None,
) -> list[PlaceEvent]:
    """Builds the occurrences for one record's events."""
    found: list[PlaceEvent] = []
    for event in _selected_events(record, tags):
        place_node = event.child_by_tag("PLAC")
        if place_node is None or not (place_node.text or "").strip():
            continue
        found.append(
            PlaceEvent(
                place=(place_node.text or "").strip(),
                tag=event.tag,
                year=_year(event),
                coordinates=_map_coordinates(place_node),
                person=person,
                family=family,
            )
        )
    return found


def migrations(
    document: GedcomDocument, *, people: Iterable[Individual] | None = None
) -> list[Migration]:
    """Finds everyone whose place of death differs from their birthplace.

    Places are compared by locality, so a village written bare in one
    event and with its full hierarchy in the other is one place and not a
    move. The cost is the same one the gazetteer's locality fallback
    carries: two same-named places in different countries look alike here.

    Args:
        document: The document to read.
        people: Restrict to these individuals. Defaults to everybody.

    Returns:
        One entry per person who has both places recorded and whose two
        places differ, in document order.
    """
    chosen = None if people is None else {person.xref_id for person in people}
    moves: list[Migration] = []
    for individual in document.individuals:
        if chosen is not None and individual.xref_id not in chosen:
            continue
        birth, death = individual.birth, individual.death
        if birth is None or death is None:
            continue
        origin = (birth.place or "").strip()
        destination = (death.place or "").strip()
        if not origin or not destination:
            continue
        if locality_key(origin) == locality_key(destination):
            continue
        moves.append(
            Migration(
                person=individual,
                origin=origin,
                destination=destination,
                birth_year=_year(birth.raw_node),
                death_year=_year(death.raw_node),
            )
        )
    return moves


_COORDINATE_PRECISION = 6
"""Decimal places that decide whether two points are the same point.

Six is about 0.1 m — far below the precision of any place name, so this
merges duplicates without ever merging neighbours.
"""


def locate(
    occurrence: PlaceEvent, gazetteer: Gazetteer, *, fallback_to_locality: bool = True
) -> tuple[str, float, float] | None:
    """Resolves one occurrence to a labelled point.

    The file's own ``PLAC.MAP`` wins over the gazetteer: it describes
    *this* record's place, while the gazetteer answers by name, which is
    the weaker claim of the two.

    Args:
        occurrence: The occurrence to place.
        gazetteer: Coordinates by place name.
        fallback_to_locality: Passed through to ``Gazetteer.lookup``.

    Returns:
        ``(label, latitude, longitude)``, or ``None`` if the place cannot
        be located.
    """
    if occurrence.coordinates is not None:
        return occurrence.place, *occurrence.coordinates
    found = gazetteer.lookup(occurrence.place, fallback_to_locality=fallback_to_locality)
    if found is None:
        return None
    return found.name, found.latitude, found.longitude


def group_by_place(
    occurrences: Sequence[PlaceEvent],
    gazetteer: Gazetteer,
    *,
    fallback_to_locality: bool = True,
) -> list[PlaceGroup]:
    """Gathers occurrences into one circle per point per event kind.

    Two groupings happen at once, and both are deliberate:

    - **By point, not by spelling.** Every way one village is written
      collapses into one circle, which is the reason the gazetteer
      normalizes names at all — two half-sized circles would understate
      the place.
    - **Separately per event tag.** A village where ten people were born
      and two died is two circles, because that difference is what the
      colours are for.

    Args:
        occurrences: What to group, normally from ``event_places``.
        gazetteer: Coordinates by place name.
        fallback_to_locality: Passed through to ``Gazetteer.lookup``.

    Returns:
        The groups, largest first, so a renderer drawing in order leaves
        small circles on top of big ones rather than beneath them.
        Occurrences whose place cannot be located are **absent** — ask
        ``Gazetteer.missing`` which those were.
    """
    members: dict[tuple[float, float, str], list[PlaceEvent]] = {}
    labels: dict[tuple[float, float, str], Counter[str]] = {}

    for occurrence in occurrences:
        located = locate(occurrence, gazetteer, fallback_to_locality=fallback_to_locality)
        if located is None:
            continue
        label, latitude, longitude = located
        key = (
            round(latitude, _COORDINATE_PRECISION),
            round(longitude, _COORDINATE_PRECISION),
            occurrence.tag,
        )
        members.setdefault(key, []).append(occurrence)
        labels.setdefault(key, Counter())[label] += 1

    groups = [
        PlaceGroup(
            place=min(sorted(labels[key]), key=lambda name: -labels[key][name]),
            tag=key[2],
            latitude=key[0],
            longitude=key[1],
            count=len(events),
            events=tuple(events),
        )
        for key, events in members.items()
    ]
    return sorted(groups, key=lambda group: (-group.count, group.place, group.tag))


def _point(
    place: str, gazetteer: Gazetteer, *, fallback_to_locality: bool
) -> tuple[str, float, float] | None:
    """Resolves a bare place name — no ``PLAC.MAP`` to prefer, so name only."""
    found = gazetteer.lookup(place, fallback_to_locality=fallback_to_locality)
    return None if found is None else (found.name, found.latitude, found.longitude)


def group_migrations(
    moves: Sequence[Migration],
    gazetteer: Gazetteer,
    *,
    fallback_to_locality: bool = True,
) -> list[MigrationRoute]:
    """Gathers individual moves into one arrow per route.

    Direction is part of a route: people who left a village and people who
    came to it are two arrows, and merging them would turn a story of
    departure into a story of exchange.

    A move whose two ends resolve to the *same* point is dropped even
    though ``migrations`` reported it — there the gazetteer is saying the
    two names mean one spot, and an arrow from a point to itself draws
    nothing but its own rounding.

    Args:
        moves: The moves to gather, normally from ``migrations``.
        gazetteer: Coordinates by place name.
        fallback_to_locality: Passed through to ``Gazetteer.lookup``.

    Returns:
        The routes, heaviest first. A move with an end that cannot be
        located is absent.
    """
    members: dict[tuple[float, float, float, float], list[Migration]] = {}
    labels: dict[tuple[float, float, float, float], tuple[str, str]] = {}

    for move in moves:
        origin = _point(move.origin, gazetteer, fallback_to_locality=fallback_to_locality)
        destination = _point(
            move.destination, gazetteer, fallback_to_locality=fallback_to_locality
        )
        if origin is None or destination is None:
            continue
        key = (
            round(origin[1], _COORDINATE_PRECISION),
            round(origin[2], _COORDINATE_PRECISION),
            round(destination[1], _COORDINATE_PRECISION),
            round(destination[2], _COORDINATE_PRECISION),
        )
        if key[:2] == key[2:]:
            continue
        members.setdefault(key, []).append(move)
        labels.setdefault(key, (origin[0], destination[0]))

    routes = [
        MigrationRoute(
            origin=labels[key][0],
            destination=labels[key][1],
            origin_latitude=key[0],
            origin_longitude=key[1],
            destination_latitude=key[2],
            destination_longitude=key[3],
            count=len(grouped),
            migrations=tuple(grouped),
        )
        for key, grouped in members.items()
    ]
    return sorted(routes, key=lambda route: (-route.count, route.origin, route.destination))
