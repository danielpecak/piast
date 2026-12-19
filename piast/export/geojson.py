"""Writing a map as GeoJSON.

The text half of the pair, exactly as ``dot.py`` is to ``render.py``:
this module produces a string with the standard library's ``json`` and
nothing else, and ``svgmap.py`` produces a picture. Keeping the two apart
means the data can go somewhere better than any drawing this library
could make — QGIS, geojson.io, GitHub's own renderer, Leaflet — where a
historical boundary layer can be laid under it and distances measured.

Every feature carries the names of the people behind it, which is what
makes a dot worth clicking. That is also the thing to think about before
sharing the file: run ``piast.analysis.privacy.anonymize_living`` on the
document first if the answer should not name anyone living.
"""

from __future__ import annotations

import json
from collections.abc import Sequence

from piast.analysis.places import MigrationRoute, PlaceEvent, PlaceGroup
from piast.export.labels import display_name


def _people(occurrence: PlaceEvent) -> list[str]:
    """Who an occurrence is about — one name, or a couple's two."""
    if occurrence.person is not None:
        return [display_name(occurrence.person)]
    if occurrence.family is None:
        return []
    spouses = (occurrence.family.husband, occurrence.family.wife)
    return [display_name(spouse) for spouse in spouses if spouse is not None]


def _place_feature(group: PlaceGroup) -> dict[str, object]:
    """One circle as a GeoJSON point feature."""
    people: list[str] = []
    for occurrence in group.events:
        people.extend(_people(occurrence))
    return {
        "type": "Feature",
        "geometry": {
            # GeoJSON is longitude-first. Getting this backwards is silent
            # and puts a map of Poland in Somalia.
            "type": "Point",
            "coordinates": [group.longitude, group.latitude],
        },
        "properties": {
            "kind": "place",
            "place": group.place,
            "tag": group.tag,
            "count": group.count,
            "people": people,
            "years": sorted(
                occurrence.year for occurrence in group.events if occurrence.year is not None
            ),
        },
    }


def _route_feature(route: MigrationRoute) -> dict[str, object]:
    """One arrow as a GeoJSON line feature."""
    return {
        "type": "Feature",
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [route.origin_longitude, route.origin_latitude],
                [route.destination_longitude, route.destination_latitude],
            ],
        },
        "properties": {
            "kind": "migration",
            "origin": route.origin,
            "destination": route.destination,
            "count": route.count,
            "people": [display_name(move.person) for move in route.migrations],
        },
    }


def to_geojson(
    groups: Sequence[PlaceGroup],
    *,
    routes: Sequence[MigrationRoute] = (),
    indent: int | None = None,
) -> str:
    """Renders located places, and optionally migrations, as GeoJSON.

    Args:
        groups: The circles to write, from
            ``piast.analysis.places.group_by_place``.
        routes: Migration arrows, from
            ``piast.analysis.places.group_migrations``. Written as
            ``LineString`` features in the same collection, told apart
            from the points by their ``kind`` property so a viewer can
            style them without inspecting geometry.
        indent: Passed to ``json.dumps``. ``None`` gives the compact form;
            pass ``2`` when a person has to read the file.

    Returns:
        A ``FeatureCollection``. Empty input gives an empty collection
        rather than an error — "nothing to show" is an answer a viewer can
        open, and which places went missing is
        ``Gazetteer.missing``'s question.
    """
    features = [_place_feature(group) for group in groups]
    features.extend(_route_feature(route) for route in routes)
    collection = {"type": "FeatureCollection", "features": features}
    separators = (",", ":") if indent is None else None
    return json.dumps(collection, ensure_ascii=False, indent=indent, separators=separators)
