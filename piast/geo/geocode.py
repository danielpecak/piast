"""Filling a gazetteer from an online geocoding service.

Opt-in, and separated from everything that draws. Nothing in
``piast.export`` reaches this module, so rendering a map never sends
anything anywhere: a tree of living relatives would otherwise hand a
third party every place name in it as a side effect of asking for a
picture.

Two consequences visible in the signature:

- **The network call is a parameter.** ``fetch`` defaults to a plain
  ``urllib`` request, and injecting it is how the tests run without a
  network, but it is also how a caller points this at their own
  Nominatim instance or wraps it in their own retry policy.
- **Nothing fails silently.** Every name either lands in the gazetteer or
  in ``GeocodeResult`` under the reason it did not — not found, an error
  from the service, or never asked because ``limit`` ran out. Same
  principle as ``doc.repairs`` in ``piast.parser.repair``: an automatic
  answer that is not reported is a guess.

Work is done in frequency order, most common place first, because the
report from ``Gazetteer.missing`` is the worklist. Cutting a run short
with ``limit`` then leaves the rarest places undone rather than an
arbitrary set.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from piast.geo.gazetteer import Gazetteer, Place

NOMINATIM_ENDPOINT = "https://nominatim.openstreetmap.org/search"
"""OpenStreetMap's public geocoder."""

NOMINATIM_SOURCE = "nominatim"
"""Recorded as ``Place.source`` for anything this module adds."""

MINIMUM_PUBLIC_DELAY = 1.0
"""Seconds between requests to the public endpoint, per its usage policy.

Enforced rather than documented: a library that hardcodes somebody's
endpoint should not make it easy to hammer it. A privately run Nominatim
is not covered by the policy, so the floor applies to the public
endpoint only.
"""

_TIMEOUT = 30.0
"""Seconds to wait for the default fetcher, so a run cannot hang forever."""

Fetch = Callable[[str, str], str]
"""Takes a URL and a User-Agent, returns the response body."""


@dataclass(frozen=True, slots=True)
class GeocodeResult:
    """What a geocoding run did, name by name.

    Attributes:
        added: The places resolved and written into the gazetteer.
        not_found: Names the service had no answer for. Typically
            building-level entries ("katedra poznańska") and
            no-longer-existing settlements — the ones that need a human.
        errors: ``(name, message)`` for names whose request or answer
            failed. A failure never stops the run, so a long job keeps
            what it already resolved.
        not_requested: Names left unasked because ``limit`` was reached.
    """

    added: list[Place] = field(default_factory=list)
    not_found: list[str] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)
    not_requested: list[str] = field(default_factory=list)


def _urlopen_fetch(url: str, user_agent: str) -> str:
    """Fetches ``url`` with a User-Agent header, using the standard library."""
    request = Request(url, headers={"User-Agent": user_agent})
    with urlopen(request, timeout=_TIMEOUT) as response:  # noqa: S310 - fixed https endpoint
        body: bytes = response.read()
    return body.decode("utf-8")


def _coordinates(payload: str) -> tuple[float, float] | None:
    """Reads the first result's latitude/longitude out of a response body.

    Args:
        payload: The response body, expected to be a JSON array of
            results in Nominatim's shape.

    Returns:
        The first result's coordinate, or ``None`` if the service
        returned no results.

    Raises:
        ValueError: If the body is not JSON, is not an array, or its
            first entry has no usable ``lat``/``lon``.
    """
    try:
        results = json.loads(payload)
    except json.JSONDecodeError as error:
        raise ValueError(f"response is not JSON: {error}") from error
    if not isinstance(results, list):
        raise ValueError(f"expected a list of results, got {type(results).__name__}")
    if not results:
        return None
    first = results[0]
    if not isinstance(first, dict) or "lat" not in first or "lon" not in first:
        raise ValueError("result has no lat/lon")
    try:
        return float(first["lat"]), float(first["lon"])
    except (TypeError, ValueError) as error:
        raise ValueError(f"unreadable coordinate: {error}") from error


def geocode(
    names: Iterable[str],
    gazetteer: Gazetteer,
    *,
    user_agent: str,
    fetch: Fetch | None = None,
    sleep: Callable[[float], None] = time.sleep,
    delay: float = MINIMUM_PUBLIC_DELAY,
    endpoint: str = NOMINATIM_ENDPOINT,
    limit: int | None = None,
) -> GeocodeResult:
    """Looks up the places ``gazetteer`` does not know yet and adds them.

    Mutates ``gazetteer`` in place, in keeping with the rest of the
    library, and returns a report rather than a new gazetteer. Names
    already resolvable — including under a different spelling — cost no
    request, so re-running after adding records is cheap and safe.

    Args:
        names: Place names as written, with repetitions. Normally
            ``(occurrence.place for occurrence in event_places(document))``:
            counting the repetitions is what puts the worklist in
            frequency order.
        gazetteer: The gazetteer to fill in. Save it afterwards to keep
            the answers.
        user_agent: Identifies the caller to the service, as its usage
            policy requires. Must not be blank.
        fetch: Called as ``fetch(url, user_agent)`` and expected to return
            the response body. Defaults to a plain ``urllib`` request.
        sleep: Called between requests. Injectable so tests need not wait.
        delay: Seconds between requests.
        endpoint: The search URL to query.
        limit: Stop after this many requests. Use it to geocode the
            common places of a large tree first and look at the result
            before spending an hour on the tail.

    Returns:
        A ``GeocodeResult`` accounting for every name that needed one.

    Raises:
        ValueError: If ``user_agent`` is blank, or ``delay`` is below the
            public endpoint's one-second floor while that endpoint is in
            use.
    """
    if not user_agent.strip():
        raise ValueError("user_agent must identify the caller and must not be blank")
    if endpoint == NOMINATIM_ENDPOINT and delay < MINIMUM_PUBLIC_DELAY:
        raise ValueError(
            f"delay must be at least {MINIMUM_PUBLIC_DELAY}s for {NOMINATIM_ENDPOINT}; "
            "point `endpoint` at your own Nominatim instance to go faster"
        )
    request_fetch = _urlopen_fetch if fetch is None else fetch

    worklist = [name for name, _count in gazetteer.missing(names)]
    todo = worklist if limit is None else worklist[:limit]
    result = GeocodeResult(not_requested=worklist[len(todo) :])

    for index, name in enumerate(todo):
        if index:
            sleep(delay)
        url = f"{endpoint}?{urlencode({'q': name, 'format': 'jsonv2', 'limit': '1'})}"
        try:
            coordinates = _coordinates(request_fetch(url, user_agent))
        except Exception as error:  # noqa: BLE001 - any failure is reported, never fatal
            result.errors.append((name, str(error)))
            continue
        if coordinates is None:
            result.not_found.append(name)
            continue
        latitude, longitude = coordinates
        try:
            place = Place(name, latitude, longitude, NOMINATIM_SOURCE)
        except ValueError as error:
            result.errors.append((name, str(error)))
            continue
        gazetteer.add(place.name, place.latitude, place.longitude, source=place.source)
        result.added.append(place)
    return result
