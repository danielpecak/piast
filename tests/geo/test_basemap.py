"""Tests for piast.geo.basemap — getting a public-domain outline to draw on.

As with the geocoder, no test here touches the network.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from piast.geo.basemap import DATASETS, SCALES, clip, fetch

POLAND = json.dumps(
    {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"NAME": "Poland"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[14.0, 49.0], [24.0, 49.0], [24.0, 55.0], [14.0, 55.0]]],
                },
            },
            {
                "type": "Feature",
                "properties": {"NAME": "Australia"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[113.0, -43.0], [154.0, -43.0], [154.0, -10.0], [113.0, -10.0]]
                    ],
                },
            },
        ],
    }
)


class Service:
    """A stand-in for the download, recording what was asked for."""

    def __init__(self, body: str = POLAND) -> None:
        self.body = body
        self.urls: list[str] = []

    def __call__(self, url: str) -> str:
        self.urls.append(url)
        return self.body


class TestFetch:
    """Downloading an outline once and keeping it."""

    def test_writes_the_file(self, tmp_path: Path) -> None:
        path = tmp_path / "outline.geojson"
        fetch(path, fetch=Service())
        assert json.loads(path.read_text(encoding="utf-8"))["type"] == "FeatureCollection"

    def test_returns_the_path_it_wrote(self, tmp_path: Path) -> None:
        path = tmp_path / "outline.geojson"
        assert fetch(path, fetch=Service()) == path

    def test_an_existing_file_is_not_downloaded_again(self, tmp_path: Path) -> None:
        path = tmp_path / "outline.geojson"
        path.write_text(POLAND, encoding="utf-8")
        service = Service()
        fetch(path, fetch=service)
        assert service.urls == []

    def test_refresh_downloads_over_an_existing_file(self, tmp_path: Path) -> None:
        path = tmp_path / "outline.geojson"
        path.write_text("{}", encoding="utf-8")
        service = Service()
        fetch(path, fetch=service, refresh=True)
        assert len(service.urls) == 1
        assert "Poland" in path.read_text(encoding="utf-8")

    def test_the_default_dataset_is_country_borders(self, tmp_path: Path) -> None:
        service = Service()
        fetch(tmp_path / "o.geojson", fetch=service)
        assert "admin_0_countries" in service.urls[0]

    def test_the_dataset_and_scale_reach_the_url(self, tmp_path: Path) -> None:
        service = Service()
        fetch(tmp_path / "o.geojson", dataset="coastline", scale="50m", fetch=service)
        assert "ne_50m_coastline" in service.urls[0]

    @pytest.mark.parametrize("dataset", sorted(DATASETS))
    def test_every_offered_dataset_builds_a_url(self, dataset: str, tmp_path: Path) -> None:
        service = Service()
        fetch(tmp_path / f"{dataset}.geojson", dataset=dataset, fetch=service)
        assert dataset in service.urls[0]

    def test_an_unknown_dataset_is_refused(self, tmp_path: Path) -> None:
        # The value becomes part of a URL, so it is a whitelist for the
        # same reason `render.ENGINES` is one.
        with pytest.raises(ValueError, match="dataset"):
            fetch(tmp_path / "o.geojson", dataset="../../etc/passwd", fetch=Service())

    def test_an_unknown_scale_is_refused(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="scale"):
            fetch(tmp_path / "o.geojson", scale="1m", fetch=Service())

    def test_scales_are_the_three_natural_earth_publishes(self) -> None:
        assert frozenset({"10m", "50m", "110m"}) == SCALES

    def test_a_body_that_is_not_geojson_is_refused_before_writing(
        self, tmp_path: Path
    ) -> None:
        # Otherwise a rate-limit page or a 404 body gets cached as if it
        # were the map, and every later run reuses it.
        path = tmp_path / "o.geojson"
        with pytest.raises(ValueError, match="not GeoJSON"):
            fetch(path, fetch=Service("<html>404</html>"))
        assert not path.exists()

    def test_json_that_is_not_a_feature_collection_is_refused(self, tmp_path: Path) -> None:
        path = tmp_path / "o.geojson"
        with pytest.raises(ValueError, match="not GeoJSON"):
            fetch(path, fetch=Service('{"error": "nope"}'))
        assert not path.exists()

    def test_the_parent_directory_is_created(self, tmp_path: Path) -> None:
        path = tmp_path / "cache" / "outline.geojson"
        fetch(path, fetch=Service())
        assert path.exists()


class TestClip:
    """Cutting a world outline down to the part being drawn."""

    def test_keeps_features_that_overlap_the_box(self) -> None:
        kept = json.loads(clip(POLAND, south=49.0, west=14.0, north=55.0, east=24.0))
        names = [feature["properties"]["NAME"] for feature in kept["features"]]
        assert names == ["Poland"]

    def test_drops_features_entirely_outside(self) -> None:
        # A world file is 250 countries; drawing Australia's coastline
        # into a map of Wielkopolska is work with no pixels to show.
        kept = json.loads(clip(POLAND, south=49.0, west=14.0, north=55.0, east=24.0))
        assert len(kept["features"]) == 1

    def test_a_box_covering_everything_keeps_everything(self) -> None:
        kept = json.loads(clip(POLAND, south=-90.0, west=-180.0, north=90.0, east=180.0))
        assert len(kept["features"]) == 2

    def test_a_box_covering_nothing_keeps_nothing(self) -> None:
        kept = json.loads(clip(POLAND, south=0.0, west=0.0, north=1.0, east=1.0))
        assert kept["features"] == []
        assert kept["type"] == "FeatureCollection"

    def test_a_partial_overlap_counts_as_overlap(self) -> None:
        # Clipping by bounding box keeps whole features: a country half in
        # frame must not vanish, and cutting its polygon is a job for a
        # GIS, not for this.
        kept = json.loads(clip(POLAND, south=54.0, west=20.0, north=60.0, east=30.0))
        assert len(kept["features"]) == 1

    def test_unparsable_input_is_refused(self) -> None:
        with pytest.raises(ValueError, match="not GeoJSON"):
            clip("{oops", south=0.0, west=0.0, north=1.0, east=1.0)
