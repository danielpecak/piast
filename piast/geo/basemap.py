"""Getting a public-domain outline to draw a map on top of.

``to_svg`` draws a graticule and a scale bar from arithmetic alone, but
no amount of arithmetic produces a coastline. Without one, a map of a
family says how its places sit relative to each other and nothing about
where on earth that is. This module fetches the missing half.

**Natural Earth**, which is in the public domain, at the three scales it
publishes. 1:110m is a few hundred kilobytes and right for a country or a
continent; 1:10m is tens of megabytes and right for one region.

Deliberately *not* bundled with the library. A map data set is not source
code, it dates, and different trees want different scales and layers —
so this downloads on request and caches to a file the caller names, the
same shape as ``piast.geo.geocode``: opt-in, explicitly called, with the
network call injectable. Nothing in ``piast.export`` can reach it.

    from piast.geo.basemap import fetch
    from piast.export.svgmap import to_svg

    outline = fetch("basemap.geojson")            # once; cached after
    to_svg(groups, basemap=outline.read_text(encoding="utf-8"))

Still not shipped, and not intended to be: every village. That needs an
OpenStreetMap extract, gigabytes of it. The villages in a tree are on the
map already, as labelled dots.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from urllib.request import Request, urlopen

SOURCE = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson"
"""Natural Earth's own vector repository, which publishes GeoJSON directly.

Natural Earth's website ships zipped shapefiles; this mirror is
maintained by the project and needs no unpacking, which keeps the
stdlib-only rule honest rather than merely technically satisfied.
"""

DATASETS = frozenset(
    {
        "admin_0_countries",
        "admin_1_states_provinces",
        "coastline",
        "lakes",
        "rivers_lake_centerlines",
        "populated_places",
    }
)
"""The layers this module will fetch.

A whitelist because the value goes into a URL — the same reasoning that
makes ``piast.export.render.ENGINES`` one. ``admin_1_states_provinces``
is the voivodeship layer; ``populated_places`` holds only towns above
roughly 50 000 people, which is worth knowing before reaching for it to
find a village.
"""

SCALES = frozenset({"10m", "50m", "110m"})
"""The three scales Natural Earth publishes, smaller number = more detail."""

_TIMEOUT = 120.0
"""Seconds. The 10m layers are tens of megabytes."""

Fetch = Callable[[str], str]
"""Takes a URL, returns the response body."""


def _urlopen_fetch(url: str) -> str:
    """Fetches ``url`` with the standard library."""
    request = Request(url, headers={"User-Agent": "piast/0.1"})
    with urlopen(request, timeout=_TIMEOUT) as response:  # noqa: S310 - fixed https host
        body: bytes = response.read()
    return body.decode("utf-8")


def _feature_collection(text: str) -> dict[str, object]:
    """Parses ``text``, insisting it really is a GeoJSON FeatureCollection.

    Raises:
        ValueError: If it is not. Checked *before* anything is written,
            so that a rate-limit page or a 404 body cannot be cached in
            place of the map and silently reused by every later run.
    """
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"downloaded body is not GeoJSON: {error}") from error
    if not isinstance(parsed, dict) or parsed.get("type") != "FeatureCollection":
        raise ValueError("downloaded body is not GeoJSON: expected a FeatureCollection")
    return parsed


def fetch(
    path: Path | str,
    *,
    dataset: str = "admin_0_countries",
    scale: str = "110m",
    refresh: bool = False,
    fetch: Fetch | None = None,
) -> Path:
    """Downloads a Natural Earth layer to ``path``, unless it is there already.

    Args:
        path: Where to keep the file. Its parent is created if needed.
        dataset: Which layer — one of ``DATASETS``. The default is
            country borders, which is what a map of one family usually
            wants under it.
        scale: One of ``SCALES``. ``"110m"`` is a few hundred kilobytes
            and enough for a country; ``"10m"`` is tens of megabytes.
        refresh: Download even if the file exists.
        fetch: Called as ``fetch(url)``, returning the body. Defaults to
            a plain ``urllib`` request; injectable so that tests, and
            callers with their own proxy or retry policy, need not use it.

    Returns:
        ``path``, so the call can be chained into reading the file.

    Raises:
        ValueError: If ``dataset`` or ``scale`` is not one this module
            offers, or if what came back is not a GeoJSON
            FeatureCollection.
    """
    if dataset not in DATASETS:
        raise ValueError(f"unknown dataset {dataset!r}; choose from {sorted(DATASETS)}")
    if scale not in SCALES:
        raise ValueError(f"unknown scale {scale!r}; choose from {sorted(SCALES)}")

    target = Path(path)
    if target.exists() and not refresh:
        return target

    body = (_urlopen_fetch if fetch is None else fetch)(f"{SOURCE}/ne_{scale}_{dataset}.geojson")
    _feature_collection(body)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body, encoding="utf-8")
    return target


def _extent(coordinates: object) -> tuple[float, float, float, float] | None:
    """The bounding box of any nesting of ``[lon, lat]`` pairs."""
    if (
        isinstance(coordinates, list)
        and len(coordinates) >= 2
        and all(isinstance(value, (int, float)) for value in coordinates[:2])
    ):
        longitude, latitude = float(coordinates[0]), float(coordinates[1])
        return latitude, longitude, latitude, longitude
    if not isinstance(coordinates, list):
        return None
    boxes = [box for child in coordinates if (box := _extent(child)) is not None]
    if not boxes:
        return None
    return (
        min(box[0] for box in boxes),
        min(box[1] for box in boxes),
        max(box[2] for box in boxes),
        max(box[3] for box in boxes),
    )


def clip(
    basemap: str, *, south: float, west: float, north: float, east: float
) -> str:
    """Drops the features of ``basemap`` that lie wholly outside a box.

    A world file holds 250 countries; drawing Australia's outline into a
    map of Wielkopolska is work that produces no pixels, and at 1:10m it
    is a lot of work. Pair it with ``Viewport.bounds()``.

    Whole features are kept or dropped — a country half in frame stays
    whole. Actually cutting a polygon to a rectangle is a GIS operation
    and not what this is for.

    Args:
        basemap: GeoJSON text.
        south: Southern edge of the box, in degrees.
        west: Western edge.
        north: Northern edge.
        east: Eastern edge.

    Returns:
        GeoJSON text holding only the overlapping features.

    Raises:
        ValueError: If ``basemap`` is not a GeoJSON FeatureCollection.
    """
    parsed = _feature_collection(basemap)
    features = parsed.get("features")
    kept: list[object] = []
    for feature in features if isinstance(features, list) else []:
        if not isinstance(feature, dict):
            continue
        geometry = feature.get("geometry")
        box = _extent(geometry.get("coordinates")) if isinstance(geometry, dict) else None
        if box is None:
            continue
        if box[0] <= north and box[2] >= south and box[1] <= east and box[3] >= west:
            kept.append(feature)
    return json.dumps({"type": "FeatureCollection", "features": kept}, ensure_ascii=False)
