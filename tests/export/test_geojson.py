"""Tests for piast.export.geojson — the map as data rather than a picture."""

from __future__ import annotations

import json
from collections.abc import Callable

import pytest

from piast.analysis.places import event_places, group_by_place, group_migrations, migrations
from piast.export.geojson import to_geojson
from piast.geo.gazetteer import Gazetteer, Place
from piast.model.document import GedcomDocument

BuildDocument = Callable[[list[str]], GedcomDocument]

TREE = [
    "0 @I1@ INDI",
    "1 NAME Jan /Odonic/",
    "1 BIRT",
    "2 DATE 1901",
    "2 PLAC Szczecinek",
    "1 DEAT",
    "2 DATE 1975",
    "2 PLAC Kraków",
    "1 FAMS @F1@",
    "0 @I2@ INDI",
    "1 NAME Anna /Odonic/",
    "1 BIRT",
    "2 DATE 1905",
    "2 PLAC Szczecinek",
    "1 FAMS @F1@",
    "0 @F1@ FAM",
    "1 HUSB @I1@",
    "1 WIFE @I2@",
    "1 MARR",
    "2 DATE 1928",
    "2 PLAC Poznań",
]


@pytest.fixture
def gazetteer() -> Gazetteer:
    return Gazetteer(
        [
            Place("Szczecinek", 53.7089, 16.6947),
            Place("Kraków", 50.0647, 19.9450),
            Place("Poznań", 52.4064, 16.9252),
        ]
    )


@pytest.fixture
def document(build_document: BuildDocument) -> GedcomDocument:
    return build_document(TREE)


@pytest.fixture
def payload(document: GedcomDocument, gazetteer: Gazetteer) -> dict:
    groups = group_by_place(event_places(document), gazetteer)
    return json.loads(to_geojson(groups))


class TestStructure:
    """Enough GeoJSON for QGIS and geojson.io to open it."""

    def test_is_a_feature_collection(self, payload: dict) -> None:
        assert payload["type"] == "FeatureCollection"
        assert isinstance(payload["features"], list)

    def test_one_feature_per_group(self, document: GedcomDocument, gazetteer: Gazetteer) -> None:
        groups = group_by_place(event_places(document), gazetteer)
        assert len(json.loads(to_geojson(groups))["features"]) == len(groups)

    def test_coordinates_are_longitude_first(self, payload: dict) -> None:
        # The single most common GeoJSON mistake, and a silent one: a map
        # of Poland written the other way round lands in Somalia.
        szczecinek = next(
            feature
            for feature in payload["features"]
            if feature["properties"]["place"] == "Szczecinek"
        )
        assert szczecinek["geometry"]["coordinates"] == pytest.approx([16.6947, 53.7089])

    def test_places_are_points(self, payload: dict) -> None:
        assert {f["geometry"]["type"] for f in payload["features"]} == {"Point"}

    def test_is_compact_by_default(self, document: GedcomDocument, gazetteer: Gazetteer) -> None:
        groups = group_by_place(event_places(document), gazetteer)
        assert "\n" not in to_geojson(groups)

    def test_indent_is_available_for_reading(
        self, document: GedcomDocument, gazetteer: Gazetteer
    ) -> None:
        groups = group_by_place(event_places(document), gazetteer)
        assert "\n" in to_geojson(groups, indent=2)

    def test_no_groups_gives_an_empty_collection(self) -> None:
        # Valid GeoJSON, not an error: "nothing to show" is an answer a
        # viewer can open.
        payload = json.loads(to_geojson([]))
        assert payload["type"] == "FeatureCollection"
        assert payload["features"] == []


class TestProperties:
    """What a viewer shows when someone clicks a dot."""

    def test_carries_the_event_tag_and_count(self, payload: dict) -> None:
        births = [f for f in payload["features"] if f["properties"]["tag"] == "BIRT"]
        assert len(births) == 1
        assert births[0]["properties"]["count"] == 2

    def test_names_the_people(self, payload: dict) -> None:
        births = next(f for f in payload["features"] if f["properties"]["tag"] == "BIRT")
        assert sorted(births["properties"]["people"]) == ["Anna Odonic", "Jan Odonic"]

    def test_names_both_spouses_of_a_family_event(self, payload: dict) -> None:
        marriage = next(f for f in payload["features"] if f["properties"]["tag"] == "MARR")
        assert sorted(marriage["properties"]["people"]) == ["Anna Odonic", "Jan Odonic"]

    def test_reports_the_years_it_knows(self, payload: dict) -> None:
        births = next(f for f in payload["features"] if f["properties"]["tag"] == "BIRT")
        assert births["properties"]["years"] == [1901, 1905]

    def test_an_unknown_year_is_absent_rather_than_invented(
        self, build_document: BuildDocument, gazetteer: Gazetteer
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NAME X /Y/", "1 BIRT", "2 PLAC Szczecinek"])
        groups = group_by_place(event_places(doc), gazetteer)
        assert json.loads(to_geojson(groups))["features"][0]["properties"]["years"] == []

    def test_a_person_without_a_name_falls_back_to_the_xref(
        self, build_document: BuildDocument, gazetteer: Gazetteer
    ) -> None:
        doc = build_document(["0 @I9@ INDI", "1 BIRT", "2 PLAC Szczecinek"])
        groups = group_by_place(event_places(doc), gazetteer)
        assert json.loads(to_geojson(groups))["features"][0]["properties"]["people"] == ["@I9@"]


class TestMigrations:
    """Arrows as line features in the same collection."""

    @pytest.fixture
    def with_routes(self, document: GedcomDocument, gazetteer: Gazetteer) -> dict:
        groups = group_by_place(event_places(document), gazetteer)
        routes = group_migrations(migrations(document), gazetteer)
        return json.loads(to_geojson(groups, routes=routes))

    def test_routes_become_line_strings(self, with_routes: dict) -> None:
        lines = [f for f in with_routes["features"] if f["geometry"]["type"] == "LineString"]
        assert len(lines) == 1

    def test_a_line_runs_from_origin_to_destination(self, with_routes: dict) -> None:
        line = next(f for f in with_routes["features"] if f["geometry"]["type"] == "LineString")
        origin, destination = line["geometry"]["coordinates"]
        assert origin == pytest.approx([16.6947, 53.7089])
        assert destination == pytest.approx([19.9450, 50.0647])

    def test_a_line_carries_its_endpoints_and_weight(self, with_routes: dict) -> None:
        line = next(f for f in with_routes["features"] if f["geometry"]["type"] == "LineString")
        assert line["properties"]["origin"] == "Szczecinek"
        assert line["properties"]["destination"] == "Kraków"
        assert line["properties"]["count"] == 1

    def test_routes_are_marked_as_migrations(self, with_routes: dict) -> None:
        # So a viewer can style points and lines separately without
        # inspecting geometry types.
        kinds = {f["properties"]["kind"] for f in with_routes["features"]}
        assert kinds == {"place", "migration"}

    def test_points_still_come_out_when_routes_are_given(self, with_routes: dict) -> None:
        assert any(f["geometry"]["type"] == "Point" for f in with_routes["features"])

    def test_routes_alone_are_a_valid_collection(
        self, document: GedcomDocument, gazetteer: Gazetteer
    ) -> None:
        routes = group_migrations(migrations(document), gazetteer)
        payload = json.loads(to_geojson([], routes=routes))
        assert len(payload["features"]) == 1
