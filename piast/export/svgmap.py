"""Drawing located places as a map, in plain SVG.

The picture half of the pair whose text half is ``geojson.py``. Unlike
``dot.py``/``render.py`` there is no external program to call: a Web
Mercator projection is a dozen lines (``piast.geo.projection``), so
writing the picture directly costs less than depending on something to
write it.

Three things anchor the drawing to the earth, in descending order of how
much they cost:

- a **graticule** and a **scale bar**, from arithmetic alone, so even the
  bare call answers "where" and "how far";
- an **outline** the caller passes in ``basemap`` —
  ``piast.geo.basemap.fetch`` gets a public-domain one, and geometry
  outside the frame is skipped, so a file of every country costs nothing;
- nothing else. Every settlement in a country would mean shipping an
  OpenStreetMap extract, gigabytes of it and against the stdlib-only
  rule, while the villages that matter here are in the tree already and
  appear as labelled dots.

Encoding decisions, each doing one job:

- **Area, not radius, carries the count.** A radius proportional to the
  count grows the ink quadratically, and one village with 186 events
  would swallow the map.
- **Hue carries the kind of event**, from a palette validated for
  colour-vision deficiency on the all-pairs test (two circles can end up
  adjacent anywhere on a map, so the adjacent-pairs test would be the
  wrong one). Three hues are what that validation supports, which is
  exactly birth, marriage and death; any further tag shares one neutral
  rather than getting an invented fourth hue.
- **The ring is opaque, the fill is not.** The translucent fill is what
  makes overlapping places readable as density; the solid ring is what
  keeps the hues apart where they overlap.
- **The largest places are labelled directly**, and a legend is always
  present — two of the three hues sit below 3:1 against a light surface,
  so identity is never left to colour alone.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Mapping, Sequence

from piast.analysis.places import MigrationRoute, PlaceGroup
from piast.geo.projection import Viewport

DEFAULT_COLORS = {"BIRT": "#2a78d6", "MARR": "#eb6834", "DEAT": "#1baf7a"}
"""Blue, orange and aqua, slots 1–3 of the reference categorical palette.

Validated as a set against the all-pairs test on both surfaces — worst
colour-vision-deficiency separation ΔE 9.2 light / 9.4 dark against a
target of 8, worst normal-vision separation 24.0 / 20.9 against a floor
of 15. Three is the number that clears those floors, and three is how
many events a genealogical map is about.
"""

DARK_COLORS = {"BIRT": "#3987e5", "MARR": "#d95926", "DEAT": "#199e70"}
"""The same three hues stepped for a dark surface — chosen, not inverted."""

OTHER_COLOR = "#52514e"
"""Every event kind beyond the named three, together.

A fourth hue would have to be invented, and an unvalidated pair is worse
than an honest "other". A caller who genuinely needs to tell ``RESI``
from ``BURI`` should pass ``colors`` with hues they have validated.
"""

OTHER_DARK_COLOR = "#a3a29b"

_SURFACE = "#fcfcfb"
_SURFACE_DARK = "#1a1a19"
_INK = "#0b0b0b"
_INK_DARK = "#ffffff"
_INK_SOFT = "#52514e"
_INK_SOFT_DARK = "#c3c2b7"
# Land against sea, and the graticule against both. Tuned by rendering
# the Piast map with Natural Earth under it and looking: the first
# attempt was a shade lighter across the board and the coastline was
# invisible at a normal viewing size, which is the same as having none.
_BASEMAP_FILL = "#eceae3"
_BASEMAP_FILL_DARK = "#242422"
_BASEMAP_LINE = "#b5b4ab"
_BASEMAP_LINE_DARK = "#4e4d47"
_GRATICULE_LINE = "#d8d7cf"
_GRATICULE_LINE_DARK = "#3a3936"
_GRATICULE_INK = "#84837c"
_GRATICULE_INK_DARK = "#7d7c75"

_FILL_OPACITY = 0.38
"""Low enough that two circles over one town read as a third shade."""

_MIN_RADIUS = 2.5
"""A single event still has to be visible next to a place with hundreds."""

_ROUTE_MIN_WIDTH = 1.0
_ROUTE_MAX_WIDTH = 6.0
_ROUTE_TIP_GAP = 9.0
"""Pixels the arrow stops short of its target, so the head does not cover it."""
_LABEL_GAP = 6.0
_LEGEND_SWATCH = 11.0
_LEGEND_STEP = 20.0

_GRATICULE_STEPS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 15.0, 30.0)
"""Degree spacings a graticule may use, coarsest that still divides well.

Whole and half degrees, because a reader converts those to distance in
their head and 0.37° is not a number anybody thinks in.
"""

_GRATICULE_TARGET_LINES = 6
"""Roughly how many lines across the longer side. Fewer is a grid nobody
can interpolate against; more is a cage the data sits behind."""

_GRATICULE_MAX_LINES = 40
"""Hard cap, so a map zoomed to one village cannot fill with hairlines."""

_SCALE_DISTANCES = (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000)
"""Kilometre lengths a scale bar may claim — the 1/2/5 series, so the bar
is always a distance somebody can multiply by eye."""

_SCALE_TARGET_FRACTION = 0.22
"""How much of the canvas width the bar aims to take up."""


def _escape(text: str) -> str:
    """Makes ``text`` safe inside an XML attribute or element body."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _num(value: float) -> str:
    """Formats a coordinate compactly, without a pointless ``.0``."""
    rounded = round(value, 2)
    return str(int(rounded)) if rounded == int(rounded) else str(rounded)


def _basemap_geometries(basemap: str) -> list[dict[str, object]]:
    """Pulls every geometry out of GeoJSON, whatever it is wrapped in.

    Args:
        basemap: GeoJSON text — a ``FeatureCollection``, a ``Feature`` or
            a bare geometry.

    Returns:
        The geometry objects found, in document order.

    Raises:
        ValueError: If the text is not JSON, or not an object.
    """
    try:
        parsed = json.loads(basemap)
    except json.JSONDecodeError as error:
        raise ValueError(f"basemap is not valid GeoJSON: {error}") from error
    if not isinstance(parsed, dict):
        raise ValueError("basemap is not valid GeoJSON: expected an object")

    if parsed.get("type") == "FeatureCollection":
        features = parsed.get("features")
        candidates = features if isinstance(features, list) else []
    else:
        candidates = [parsed]

    geometries: list[dict[str, object]] = []
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        geometry = candidate.get("geometry") if candidate.get("type") == "Feature" else candidate
        if isinstance(geometry, dict):
            geometries.append(geometry)
    return geometries


def _rings(geometry: Mapping[str, object]) -> list[tuple[list[Sequence[float]], bool]]:
    """The drawable rings of one geometry, each with whether it closes.

    Point geometries yield nothing — a gazetteer exported as GeoJSON is
    all points, and skipping them beats refusing the whole outline.
    """
    kind = geometry.get("type")
    coordinates = geometry.get("coordinates")
    if not isinstance(coordinates, list):
        return []
    if kind == "LineString":
        return [(coordinates, False)]
    if kind == "MultiLineString":
        return [(line, False) for line in coordinates if isinstance(line, list)]
    if kind == "Polygon":
        return [(ring, True) for ring in coordinates if isinstance(ring, list)]
    if kind == "MultiPolygon":
        return [
            (ring, True)
            for polygon in coordinates
            if isinstance(polygon, list)
            for ring in polygon
            if isinstance(ring, list)
        ]
    return []


def _ring_points(ring: Iterable[Sequence[float]]) -> list[tuple[float, float]]:
    """``[lon, lat]`` pairs as ``(latitude, longitude)``, skipping junk."""
    points: list[tuple[float, float]] = []
    for position in ring:
        if isinstance(position, (list, tuple)) and len(position) >= 2:
            longitude, latitude = position[0], position[1]
            if isinstance(longitude, (int, float)) and isinstance(latitude, (int, float)):
                points.append((float(latitude), float(longitude)))
    return points


def _graticule_step(span: float) -> float:
    """The coarsest listed spacing that still draws enough lines over ``span``."""
    wanted = span / _GRATICULE_TARGET_LINES if span > 0 else _GRATICULE_STEPS[-1]
    for step in _GRATICULE_STEPS:
        if step >= wanted:
            return step
    return _GRATICULE_STEPS[-1]


def _ticks(low: float, high: float, step: float) -> list[float]:
    """Every multiple of ``step`` inside ``[low, high]``, capped in number."""
    if step <= 0 or high <= low or (high - low) / step > _GRATICULE_MAX_LINES:
        return []
    first = math.ceil(low / step)
    last = math.floor(high / step)
    return [index * step for index in range(first, last + 1)]


def _degrees(value: float, positive: str, negative: str) -> str:
    """``52.5`` as ``"52.5°N"``, dropping a pointless trailing zero."""
    hemisphere = positive if value >= 0 else negative
    magnitude = abs(value)
    shown = f"{magnitude:.0f}" if abs(magnitude - round(magnitude)) < 1e-9 else f"{magnitude:g}"
    return f"{shown}°{hemisphere}"


def _scale_length(metres_per_pixel: float, width: float) -> tuple[float, int]:
    """Picks a round distance for the scale bar and how long it draws.

    Args:
        metres_per_pixel: Ground distance one pixel covers.
        width: Canvas width, to aim the bar at a sensible fraction of it.

    Returns:
        ``(pixels, kilometres)`` — the bar's drawn length and the number
        it is labelled with, chosen from the 1/2/5 series so that the
        label is a distance a reader can multiply by eye.
    """
    wanted_km = width * _SCALE_TARGET_FRACTION * metres_per_pixel / 1000.0
    kilometres = min(_SCALE_DISTANCES, key=lambda candidate: abs(candidate - wanted_km))
    return kilometres * 1000.0 / metres_per_pixel, kilometres


_FRAMES = frozenset({"data", "basemap", "both"})
"""What ``to_svg`` may be framed to."""


def _overlaps(
    points: Sequence[tuple[float, float]],
    south: float,
    west: float,
    north: float,
    east: float,
) -> bool:
    """Whether a ring's bounding box meets the visible box at all."""
    latitudes = [point[0] for point in points]
    longitudes = [point[1] for point in points]
    return (
        min(latitudes) <= north
        and max(latitudes) >= south
        and min(longitudes) <= east
        and max(longitudes) >= west
    )


def _tag_order(groups: Sequence[PlaceGroup]) -> list[str]:
    """Event tags present, the three known ones first and in their order."""
    present = {group.tag for group in groups}
    known = [tag for tag in DEFAULT_COLORS if tag in present]
    return known + sorted(present - set(DEFAULT_COLORS))


def _style(tags: Sequence[str], colors: Mapping[str, str]) -> str:
    """The stylesheet, with a selected dark palette rather than an inversion."""
    light = [
        f".surface {{ fill: {_SURFACE}; }}",
        f".ink {{ fill: {_INK}; }}",
        f".ink-soft {{ fill: {_INK_SOFT}; }}",
        f".basemap {{ fill: {_BASEMAP_FILL}; stroke: {_BASEMAP_LINE}; }}",
        f".route {{ stroke: {_INK_SOFT}; }}",
        f".arrowhead {{ fill: {_INK_SOFT}; }}",
        f".place-label {{ stroke: {_SURFACE}; }}",
        f".graticule {{ stroke: {_GRATICULE_LINE}; }}",
        f".graticule-label {{ fill: {_GRATICULE_INK}; }}",
        f".scalebar {{ stroke: {_INK}; }}",
        f".scalebar-label {{ fill: {_INK_SOFT}; }}",
    ]
    dark = [
        f".surface {{ fill: {_SURFACE_DARK}; }}",
        f".ink {{ fill: {_INK_DARK}; }}",
        f".ink-soft {{ fill: {_INK_SOFT_DARK}; }}",
        f".basemap {{ fill: {_BASEMAP_FILL_DARK}; stroke: {_BASEMAP_LINE_DARK}; }}",
        f".route {{ stroke: {_INK_SOFT_DARK}; }}",
        f".arrowhead {{ fill: {_INK_SOFT_DARK}; }}",
        f".place-label {{ stroke: {_SURFACE_DARK}; }}",
        f".graticule {{ stroke: {_GRATICULE_LINE_DARK}; }}",
        f".graticule-label {{ fill: {_GRATICULE_INK_DARK}; }}",
        f".scalebar {{ stroke: {_INK_DARK}; }}",
        f".scalebar-label {{ fill: {_INK_SOFT_DARK}; }}",
    ]
    for index, tag in enumerate(tags):
        light.append(f".s{index} {{ fill: {colors[tag]}; stroke: {colors[tag]}; }}")
        # Only a hue this module chose has a dark counterpart it can
        # vouch for; a caller's colour is left exactly as given.
        default = DEFAULT_COLORS.get(tag, OTHER_COLOR)
        if colors[tag] == default:
            stepped = DARK_COLORS.get(tag, OTHER_DARK_COLOR)
            dark.append(f".s{index} {{ fill: {stepped}; stroke: {stepped}; }}")
    joined_light = "\n    ".join(light)
    joined_dark = "\n      ".join(dark)
    return (
        f"\n    {joined_light}\n"
        f"    @media (prefers-color-scheme: dark) {{\n"
        f"      {joined_dark}\n    }}\n  "
    )


def to_svg(
    groups: Sequence[PlaceGroup],
    *,
    routes: Sequence[MigrationRoute] = (),
    width: float = 900.0,
    height: float | None = None,
    padding: float = 56.0,
    title: str | None = None,
    colors: Mapping[str, str] | None = None,
    legend_names: Mapping[str, str] | None = None,
    labels: int = 8,
    max_radius: float = 34.0,
    basemap: str | None = None,
    frame: str = "data",
    graticule: float | None = None,
    scalebar: bool = True,
) -> str:
    """Draws located places, and optionally migrations, as an SVG map.

    Args:
        groups: The circles, from
            ``piast.analysis.places.group_by_place``. Drawn largest
            first so small circles land on top of big ones instead of
            underneath them.
        routes: Migration arrows, from
            ``piast.analysis.places.group_migrations``.
        width: Canvas width in pixels.
        height: Canvas height, or ``None`` to derive one that matches the
            shape of the data.
        padding: Margin in pixels. Circles are centred on their point, so
            this needs to exceed ``max_radius`` to keep them inside.
        title: Shown to a screen reader and available as the document
            title. No visible heading is drawn — that is a layout choice
            belonging to whatever the picture is embedded in.
        colors: Hue per event tag, overriding the defaults. Supply
            validated hues: this module cannot check somebody else's.
        legend_names: Legend text per event tag, for a reader who should
            see "urodzenia" rather than ``BIRT``.
        labels: How many of the largest places to name on the map itself.
            ``0`` turns labelling off.
        max_radius: Radius of the largest circle, in pixels.
        basemap: GeoJSON **text** for an outline to draw underneath —
            read it from a file yourself, so that a path and a payload can
            never be confused. Polygons and lines are drawn; points are
            skipped. Geometry entirely outside the frame is not drawn,
            so handing over a file of every country on earth costs
            nothing. ``piast.geo.basemap.fetch`` will get you a
            public-domain one.
        frame: What the picture is framed to. ``"data"`` (the default)
            fits the places and routes and treats the outline purely as
            background — the right answer when the outline is a world
            file, which zooming out to would reduce a family to a dot.
            ``"basemap"`` fits the outline instead ("draw Poland, with my
            villages on it"). ``"both"`` fits everything.
        graticule: Degrees between reference lines, ``0`` for none, or
            ``None`` to pick a spacing from the extent. On by default:
            without it, and without a basemap, the picture cannot say
            *where* anything is, only how the places sit relative to one
            another.
        scalebar: Whether to draw a scale bar. Measured at the middle of
            the canvas, which is honest for one country and misleading
            across a hemisphere — a property of Mercator, not of this
            drawing.

    Returns:
        A complete, self-contained SVG document.

    Raises:
        ValueError: If there is nothing to draw at all, or if ``basemap``
            is not readable GeoJSON.
    """
    if not groups and not routes and basemap is None:
        raise ValueError(
            "nothing to draw: no located places. Gazetteer.missing() reports "
            "which place names still need coordinates"
        )

    ordered = sorted(groups, key=lambda group: (-group.count, group.place, group.tag))
    palette = dict(DEFAULT_COLORS)
    tags = _tag_order(ordered)
    resolved = {tag: palette.get(tag, OTHER_COLOR) for tag in tags}
    if colors:
        resolved.update({tag: colors[tag] for tag in tags if tag in colors})
    class_of = {tag: f"s{index}" for index, tag in enumerate(tags)}

    geometries = _basemap_geometries(basemap) if basemap is not None else []
    outline: list[tuple[list[tuple[float, float]], bool]] = []
    for geometry in geometries:
        for ring, closed in _rings(geometry):
            points = _ring_points(ring)
            if len(points) >= 2:
                outline.append((points, closed))

    if frame not in _FRAMES:
        raise ValueError(f"unknown frame {frame!r}; choose from {sorted(_FRAMES)}")

    from_data: list[tuple[float, float]] = [(g.latitude, g.longitude) for g in ordered]
    for route in routes:
        from_data.append((route.origin_latitude, route.origin_longitude))
        from_data.append((route.destination_latitude, route.destination_longitude))
    from_outline: list[tuple[float, float]] = [point for points, _ in outline for point in points]

    framed = {
        "data": from_data,
        "basemap": from_outline,
        "both": from_data + from_outline,
    }[frame]
    if not framed and frame == "data":
        framed = from_outline
    if not framed:
        raise ValueError("nothing to draw: the basemap holds no drawable geometry")

    viewport = Viewport.fit(framed, width=width, height=height, padding=padding)
    largest = max((group.count for group in ordered), default=1)
    heaviest = max((route.count for route in routes), default=1)

    parts: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{_num(viewport.width)}" '
        f'height="{_num(viewport.height)}" '
        f'viewBox="0 0 {_num(viewport.width)} {_num(viewport.height)}" role="img">',
    ]
    if title:
        parts.append(f"  <title>{_escape(title)}</title>")
    parts.append(
        f"  <desc>{len(ordered)} places, {sum(g.count for g in ordered)} events"
        f"{f', {len(routes)} migration routes' if routes else ''}.</desc>"
    )
    parts.append(f"  <style>{_style(tags, resolved)}</style>")
    if routes:
        parts.append(
            # userSpaceOnUse, or SVG multiplies the head by the line's
            # stroke-width and a heavy route sprouts an arrowhead larger
            # than the towns it connects.
            '  <defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" '
            'markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" '
            'orient="auto-start-reverse">'
            '<polygon class="arrowhead" points="0,0 10,5 0,10"/></marker></defs>'
        )
    parts.append(
        f'  <rect class="surface" x="0" y="0" width="{_num(viewport.width)}" '
        f'height="{_num(viewport.height)}"/>'
    )

    south, west, north, east = viewport.bounds()

    for points, closed in outline:
        # A world file holds every country; the ones off-screen would
        # cost a path element each and draw nothing.
        if not _overlaps(points, south, west, north, east):
            continue
        drawn = " ".join(
            f"{'M' if index == 0 else 'L'} {_num(x)} {_num(y)}"
            for index, (x, y) in enumerate(viewport.place(*point) for point in points)
        )
        suffix = " Z" if closed else ""
        fill = "" if closed else ' fill="none"'
        parts.append(f'  <path class="basemap" d="{drawn}{suffix}"{fill} stroke-width="1"/>')

    # Over the outline, not under it: land polygons are opaque, so a
    # graticule drawn first vanishes under the first country. Still
    # under the data -- it is reference, not content.
    latitude_step = _graticule_step(north - south) if graticule is None else graticule
    longitude_step = _graticule_step(east - west) if graticule is None else graticule
    for latitude in _ticks(south, north, latitude_step):
        y = viewport.place(latitude, west)[1]
        parts.append(
            f'  <line class="graticule" x1="0" y1="{_num(y)}" '
            f'x2="{_num(viewport.width)}" y2="{_num(y)}" stroke-width="1"/>'
        )
        parts.append(
            f'  <text class="graticule-label" x="{_num(viewport.width - 4)}" '
            f'y="{_num(y - 3)}" text-anchor="end" font-family="sans-serif" '
            f'font-size="11">{_degrees(latitude, "N", "S")}</text>'
        )
    for longitude in _ticks(west, east, longitude_step):
        x = viewport.place(south, longitude)[0]
        parts.append(
            f'  <line class="graticule" x1="{_num(x)}" y1="0" '
            f'x2="{_num(x)}" y2="{_num(viewport.height)}" stroke-width="1"/>'
        )
        parts.append(
            f'  <text class="graticule-label" x="{_num(x + 3)}" '
            f'y="{_num(viewport.height - 5)}" font-family="sans-serif" '
            f'font-size="11">{_degrees(longitude, "E", "W")}</text>'
        )

    for route in routes:
        x1, y1 = viewport.place(route.origin_latitude, route.origin_longitude)
        x2, y2 = viewport.place(route.destination_latitude, route.destination_longitude)
        # Width above the minimum encodes how many *more* than one person
        # took a road, so a map where everybody moved once is drawn thin
        # rather than uniformly at the heaviest weight.
        share = math.sqrt((route.count - 1) / (heaviest - 1)) if heaviest > 1 else 0.0
        thickness = _ROUTE_MIN_WIDTH + (_ROUTE_MAX_WIDTH - _ROUTE_MIN_WIDTH) * share
        length = math.hypot(x2 - x1, y2 - y1)
        if length > _ROUTE_TIP_GAP:
            x2 -= (x2 - x1) / length * _ROUTE_TIP_GAP
            y2 -= (y2 - y1) / length * _ROUTE_TIP_GAP
        parts.append(
            f'  <line class="route" x1="{_num(x1)}" y1="{_num(y1)}" x2="{_num(x2)}" '
            f'y2="{_num(y2)}" stroke-width="{_num(thickness)}" stroke-opacity="0.55" '
            f'marker-end="url(#arrow)"/>'
        )

    for group in ordered:
        x, y = viewport.place(group.latitude, group.longitude)
        radius = max(_MIN_RADIUS, max_radius * math.sqrt(group.count / largest))
        colour = resolved[group.tag]
        parts.append(
            f'  <circle class="{class_of[group.tag]}" cx="{_num(x)}" cy="{_num(y)}" '
            f'r="{_num(radius)}" fill="{colour}" fill-opacity="{_FILL_OPACITY}" '
            f'stroke="{colour}" stroke-width="1.5" '
            f'data-place="{_escape(group.place)}" data-tag="{_escape(group.tag)}"/>'
        )

    named: set[str] = set()
    for group in ordered:
        if len(named) >= labels:
            break
        if group.place in named:
            continue
        named.add(group.place)
        x, y = viewport.place(group.latitude, group.longitude)
        radius = max(_MIN_RADIUS, max_radius * math.sqrt(group.count / largest))
        parts.append(
            f'  <text class="place-label ink" x="{_num(x)}" '
            f'y="{_num(y + radius + _LABEL_GAP + 8)}" '
            f'text-anchor="middle" font-family="sans-serif" font-size="12" '
            f'paint-order="stroke" stroke-width="3">{_escape(group.place)}</text>'
        )

    legend_top = padding / 2
    if title:
        parts.append(
            f'  <text class="map-title ink" x="{_num(padding / 2)}" y="{_num(padding / 2 + 4)}" '
            f'font-family="sans-serif" font-size="15" font-weight="600">{_escape(title)}</text>'
        )
        legend_top += _LEGEND_STEP

    for index, tag in enumerate(tags):
        top = legend_top + index * _LEGEND_STEP
        parts.append(
            f'  <rect class="legend-swatch {class_of[tag]}" x="{_num(padding / 2)}" '
            f'y="{_num(top)}" width="{_num(_LEGEND_SWATCH)}" height="{_num(_LEGEND_SWATCH)}" '
            f'fill="{resolved[tag]}" fill-opacity="{_FILL_OPACITY}" '
            f'stroke="{resolved[tag]}" stroke-width="1.5" rx="2"/>'
        )
        label = (legend_names or {}).get(tag, tag)
        parts.append(
            f'  <text class="ink-soft" x="{_num(padding / 2 + _LEGEND_SWATCH + 7)}" '
            f'y="{_num(top + _LEGEND_SWATCH - 1)}" font-family="sans-serif" '
            f"font-size=\"12\">{_escape(label)}</text>"
        )

    if scalebar:
        length, kilometres = _scale_length(viewport.metres_per_pixel(), viewport.width)
        left = padding / 2
        bottom = viewport.height - padding / 2
        parts.append(
            f'  <line class="scalebar" x1="{_num(left)}" y1="{_num(bottom)}" '
            f'x2="{_num(left + length)}" y2="{_num(bottom)}" stroke-width="2"/>'
        )
        for end in (left, left + length):
            parts.append(
                f'  <line class="scalebar" x1="{_num(end)}" y1="{_num(bottom - 4)}" '
                f'x2="{_num(end)}" y2="{_num(bottom)}" stroke-width="2"/>'
            )
        parts.append(
            f'  <text class="scalebar-label" x="{_num(left)}" y="{_num(bottom - 8)}" '
            f'font-family="sans-serif" font-size="11">{kilometres} km</text>'
        )

    parts.append("</svg>")
    return "\n".join(parts)
