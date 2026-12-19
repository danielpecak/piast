"""A place name to a coordinate, and the file that remembers the answer.

A GEDCOM may carry coordinates itself (``PLAC.MAP``), but need not: the
Piast file has 74 ``PLAC`` lines and not one ``LATI``. Coordinates then
have to come from somewhere else, and this module is where a caller keeps
them: a four-column CSV that sits next to the tree, gets committed, and is
edited by hand as readily as by ``piast.geo.geocode``.

Matching a written place name to an entry is the whole difficulty, and it
is the same difficulty ``piast.matching`` handles for surnames, plus one
extra: ``PLAC`` is a *hierarchy*, smallest unit first, so the same town
is "Szczecinek" in one record and "Szczecinek, Województwo
zachodniopomorskie, Polska" in the next — real exports mix both forms
freely, often for the same person. The two are split deliberately:

- ``place_key`` normalizes **spelling only** — case, spacing, accents.
  It cannot be wrong about which place is meant.
- the locality fallback in ``lookup`` reads past the hierarchy, and
  *can* be wrong: two Krakóws in two countries share a first component.
  So it is a separate step, on by default because parish data needs it,
  and switchable off — and when a locality is genuinely ambiguous within
  one gazetteer, it answers nothing rather than guessing.
"""

from __future__ import annotations

import csv
import unicodedata
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from piast.matching.normalize import strip_polish_diacritics

_COLUMNS = ("name", "latitude", "longitude", "source")
"""The CSV header, in order. ``source`` may be omitted from a file."""

DEFAULT_SOURCE = "manual"
"""Provenance assumed for an entry that does not state one.

Kept as a value rather than an empty string so that a hand-written file
and a geocoded one are told apart by reading, not by inference.
"""


def place_key(name: str) -> str:
    """Normalizes a place name to a comparison key.

    Folds case, collapses runs of whitespace, normalizes spacing around
    the ``,`` hierarchy separator, drops empty hierarchy components and
    reduces accented letters to their base form. Nothing here changes
    *which* place is named — only how it happens to be written.

    Accent folding is broader than
    ``piast.matching.normalize.strip_polish_diacritics``, which is
    deliberately limited to Polish letters: a gazetteer is multilingual
    by nature (the Piast file alone names Brauweiler, Ravenna and Köln),
    so this additionally strips combining marks from any Latin letter.

    Args:
        name: A place name as written, possibly hierarchical.

    Returns:
        The comparison key, or ``""`` for a blank or separator-only name.
    """
    decomposed = unicodedata.normalize("NFKD", strip_polish_diacritics(name))
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    components = (" ".join(part.split()) for part in plain.casefold().split(","))
    return ", ".join(part for part in components if part)


def locality_key(name: str) -> str:
    """Normalizes a place name down to its smallest named unit.

    GEDCOM orders a ``PLAC`` hierarchy from the smallest unit upwards, so
    the first component is the village, town or building.

    Args:
        name: A place name as written, possibly hierarchical.

    Returns:
        The key of the first non-empty hierarchy component, or ``""`` for
        a blank or separator-only name.
    """
    key = place_key(name)
    return key.split(",")[0].strip()


def _components(key: str) -> list[str]:
    """Splits a normalized key back into its hierarchy components."""
    return [stripped for part in key.split(",") if (stripped := part.strip())]


def _prefix_compatible(one: str, other: str) -> bool:
    """Whether two keys can name the same place at different depths.

    True when the shorter key's components are exactly the start of the
    longer one's — ``"szczecinek"`` against
    ``"szczecinek, pomorze zachodnie, polska"``.

    False as soon as they diverge, which is the case sharing a first
    component alone gets wrong: the Piast file names three Poor Clares
    convents, in Budapeszt, Wrocław and Zawichost, all beginning
    ``"klasztor klarysek"``. Matching on that head handed the Zawichost
    one Budapest's coordinates, which is a wrong dot on the map rather
    than a missing one.
    """
    left, right = _components(one), _components(other)
    depth = min(len(left), len(right))
    return left[:depth] == right[:depth]


@dataclass(frozen=True, slots=True)
class Place:
    """One gazetteer entry: a named point on the globe.

    Attributes:
        name: The place name as it should be written back out. Kept
            verbatim rather than normalized, because a gazetteer is read
            by people as well as by ``lookup``.
        latitude: Degrees north, ``-90.0`` to ``90.0``.
        longitude: Degrees east, ``-180.0`` to ``180.0``.
        source: Where the coordinate came from — ``"manual"``,
            ``"nominatim"``, or whatever a caller wants to record. Exists
            so a hand-checked entry can later be told from an automatic
            one.

    Raises:
        ValueError: If the name is blank or a coordinate is out of range.
            A latitude/longitude pair written the wrong way round is a
            common and otherwise silent error: Poznań reversed becomes
            ``(168.9, 52.4)``, which is caught here and nowhere else.
    """

    name: str
    latitude: float
    longitude: float
    source: str = DEFAULT_SOURCE

    def __post_init__(self) -> None:
        """Rejects a blank name or an impossible coordinate."""
        if not self.name.strip():
            raise ValueError("place name must not be blank")
        if not -90.0 <= self.latitude <= 90.0:
            raise ValueError(f"latitude out of range for {self.name!r}: {self.latitude}")
        if not -180.0 <= self.longitude <= 180.0:
            raise ValueError(f"longitude out of range for {self.name!r}: {self.longitude}")


class Gazetteer:
    """A lookup from place names to coordinates, backed by a CSV file.

    Membership and lookup go through ``place_key``, so a place found once
    is found again however the next record spells it. ``lookup`` then
    falls back to the locality — see the module docstring for why that
    step is separate and switchable.

    Mutable, in keeping with the rest of the library: ``add`` changes the
    gazetteer in place rather than returning a new one.
    """

    def __init__(self, places: Iterable[Place] = ()) -> None:
        """Indexes ``places``, rejecting duplicate keys.

        Args:
            places: Initial entries.

        Raises:
            ValueError: If two entries share a normalized key. A gazetteer
                that says two things about one place is broken, and
                choosing between them silently would be guessing.
        """
        self._by_key: dict[str, Place] = {}
        self._by_locality: dict[str, list[Place]] = {}
        for place in places:
            key = place_key(place.name)
            if key in self._by_key:
                raise ValueError(
                    f"duplicate place {place.name!r}: already present as "
                    f"{self._by_key[key].name!r}"
                )
            self._by_key[key] = place
        self._reindex_localities()

    def __repr__(self) -> str:
        """A count, not a dump — a gazetteer routinely holds hundreds."""
        return f"<Gazetteer: {len(self._by_key)} places>"

    def _reindex_localities(self) -> None:
        """Rebuilds the index from first hierarchy component to entries.

        A bucket, not a single entry: sharing a first component is only a
        reason to *consider* two names the same place, and ``lookup``
        still has to check that one is a prefix of the other and that
        exactly one candidate survives.
        """
        index: dict[str, list[Place]] = {}
        for place in self._by_key.values():
            key = locality_key(place.name)
            if key:
                index.setdefault(key, []).append(place)
        self._by_locality = index

    def add(
        self,
        name: str,
        latitude: float,
        longitude: float,
        *,
        source: str = DEFAULT_SOURCE,
    ) -> None:
        """Adds or replaces the entry for ``name``.

        Replacement rather than an error, unlike construction: calling
        ``add`` states an intent, and the intent is normally a
        hand-checked coordinate overriding a geocoded one.

        Args:
            name: The place name, stored verbatim.
            latitude: Degrees north.
            longitude: Degrees east.
            source: Provenance to record.

        Raises:
            ValueError: If the name is blank or the coordinate is out of
                range.
        """
        self._by_key[place_key(name)] = Place(name, latitude, longitude, source)
        self._reindex_localities()

    def lookup(self, name: str, *, fallback_to_locality: bool = True) -> Place | None:
        """Finds the entry for a place name as written in a record.

        Args:
            name: The place name to resolve, spelled any way.
            fallback_to_locality: Whether a name with no exact entry may
                be matched to one that is a hierarchical prefix of it, or
                that it is a prefix of. On by default because the same
                village written bare in one record and fully in the next
                is the normal shape of parish data. Turn it off when a
                tree spans places whose names repeat across countries.

        Returns:
            The matching ``Place``, or ``None`` if there is no entry, if
            the name is blank, or if the fallback would have to choose
            between two entries.
        """
        key = place_key(name)
        if not key:
            return None
        exact = self._by_key.get(key)
        if exact is not None or not fallback_to_locality:
            return exact
        candidates = [
            place
            for place in self._by_locality.get(locality_key(name), [])
            if _prefix_compatible(key, place_key(place.name))
        ]
        return candidates[0] if len(candidates) == 1 else None

    def missing(
        self, names: Iterable[str], *, fallback_to_locality: bool = True
    ) -> list[tuple[str, int]]:
        """Reports the place names that have no coordinate, most common first.

        The point of this report is that geocoding a tree is a bounded
        job done in frequency order: 44 distinct places in the Piast
        file, and in a 1295-place export a couple of dozen names cover
        most events. Spellings of one place are counted together — under
        the same rule ``lookup`` uses, so the report cannot suggest work
        that ``lookup`` would then ignore.

        Args:
            names: Place names as written, with repetitions — normally
                ``(occurrence.place for occurrence in event_places(doc))``.
            fallback_to_locality: Passed to ``lookup``, and also decides
                whether variant spellings differing only in hierarchy
                depth are counted as one place.

        Returns:
            ``(name, count)`` pairs sorted by descending count then name,
            where ``name`` is the most frequent spelling seen. Blank
            names are ignored.
        """
        spellings: dict[str, Counter[str]] = {}
        for name in names:
            if self.lookup(name, fallback_to_locality=fallback_to_locality) is not None:
                continue
            key = place_key(name)
            if not key:
                continue
            spellings.setdefault(key, Counter())[name] += 1

        report: list[tuple[str, int]] = []
        for cluster in self._cluster(list(spellings), merge=fallback_to_locality):
            counts: Counter[str] = Counter()
            for key in cluster:
                counts.update(spellings[key])
            label = min(sorted(counts), key=lambda spelling: -counts[spelling])
            report.append((label, sum(counts.values())))
        return sorted(report, key=lambda entry: (-entry[1], entry[0]))

    @staticmethod
    def _cluster(keys: list[str], *, merge: bool) -> list[list[str]]:
        """Gathers keys that are depth-variants of one place.

        Shallowest key first, so a bare ``"szczecinek"`` becomes the
        representative that its longer spellings attach to. A key
        compatible with *two* existing clusters starts its own instead of
        joining either — an ambiguous name is not evidence for merging.
        """
        if not merge:
            return [[key] for key in keys]
        buckets: dict[str, list[str]] = {}
        for key in keys:
            buckets.setdefault(_components(key)[0] if _components(key) else "", []).append(key)
        clusters: list[list[str]] = []
        for bucket in buckets.values():
            local: list[list[str]] = []
            for key in sorted(bucket, key=lambda k: (len(_components(k)), k)):
                joinable = [cluster for cluster in local if _prefix_compatible(cluster[0], key)]
                if len(joinable) == 1:
                    joinable[0].append(key)
                else:
                    local.append([key])
            clusters.extend(local)
        return clusters

    @classmethod
    def load(cls, path: Path | str) -> Gazetteer:
        """Reads a gazetteer from a CSV file.

        Args:
            path: The file to read. Must start with a
                ``name,latitude,longitude`` header, optionally followed by
                a ``source`` column. Blank lines are skipped.

        Returns:
            The loaded gazetteer.

        Raises:
            ValueError: If the header is missing or wrong, a row is short,
                a coordinate is unparsable or out of range, or two rows
                describe the same place. Every message names the line, so
                a broken file can be fixed rather than merely rejected.
        """
        places: list[Place] = []
        with Path(path).open(encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            try:
                header = next(reader)
            except StopIteration:
                raise ValueError(f"{path}: missing header row") from None
            if tuple(header) not in (_COLUMNS, _COLUMNS[:3]):
                raise ValueError(f"{path}: unexpected header {header!r}; expected {list(_COLUMNS)}")
            for row in reader:
                if not row:
                    continue
                if len(row) < 3:
                    raise ValueError(f"{path} line {reader.line_num}: expected at least 3 columns")
                name, latitude, longitude = row[0], row[1], row[2]
                source = row[3] if len(row) > 3 and row[3] else DEFAULT_SOURCE
                try:
                    place = Place(name, float(latitude), float(longitude), source)
                except ValueError as error:
                    raise ValueError(f"{path} line {reader.line_num}: {error}") from error
                places.append(place)
        return cls(places)

    def save(self, path: Path | str) -> None:
        """Writes the gazetteer to a CSV file, sorted by name.

        Sorted so that adding one place shows up in a diff as one added
        line — the file is meant to live in a repository next to the tree
        it describes.

        Args:
            path: The file to write. Overwritten if it exists.
        """
        with Path(path).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(_COLUMNS)
            for place in self:
                writer.writerow([place.name, place.latitude, place.longitude, place.source])

    def __iter__(self) -> Iterator[Place]:
        """Yields every entry, sorted by name."""
        return iter(sorted(self._by_key.values(), key=lambda place: place.name))

    def __len__(self) -> int:
        """The number of entries."""
        return len(self._by_key)

    def __contains__(self, name: object) -> bool:
        """Whether ``name`` resolves, under the same rules as ``lookup``."""
        return isinstance(name, str) and self.lookup(name) is not None
