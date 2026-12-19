"""Tests for piast.export.svgmap — the map as a picture.

Assertions go through a real XML parse rather than substring matching:
an SVG that a parser rejects is not a picture, and checking for `"<circle"`
in a string would not notice.
"""

from __future__ import annotations

import json
import math
import xml.etree.ElementTree as ElementTree
from collections.abc import Callable
from dataclasses import replace

import pytest

from piast.analysis.places import (
    MigrationRoute,
    PlaceEvent,
    PlaceGroup,
    event_places,
    group_by_place,
)
from piast.export.svgmap import DEFAULT_COLORS, OTHER_COLOR, to_svg
from piast.geo.gazetteer import Gazetteer, Place
from piast.geo.projection import Viewport
from piast.model.document import GedcomDocument

BuildDocument = Callable[[list[str]], GedcomDocument]

SVG_NS = "{http://www.w3.org/2000/svg}"


def parse(svg: str) -> ElementTree.Element:
    """Parses the drawing, failing the test if it is not well-formed XML."""
    return ElementTree.fromstring(svg)


def find(root: ElementTree.Element, tag: str) -> list[ElementTree.Element]:
    """Every element with the given SVG tag, at any depth."""
    return list(root.iter(f"{SVG_NS}{tag}"))


def with_class(
    root: ElementTree.Element, tag: str, name: str
) -> list[ElementTree.Element]:
    """Every ``tag`` element carrying ``name`` among its classes."""
    return [
        element for element in find(root, tag) if name in (element.get("class") or "").split()
    ]


def group(
    place: str, tag: str, latitude: float, longitude: float, count: int
) -> PlaceGroup:
    """A PlaceGroup with no real events behind it, for geometry tests."""
    return PlaceGroup(
        place=place,
        tag=tag,
        latitude=latitude,
        longitude=longitude,
        count=count,
        events=(),
    )


SZCZECINEK = group("Szczecinek", "BIRT", 53.7089, 16.6947, 4)
KRAKOW = group("Kraków", "DEAT", 50.0647, 19.9450, 1)
POZNAN = group("Poznań", "MARR", 52.4064, 16.9252, 2)


class TestDocumentShape:
    """Is it an SVG at all."""

    def test_the_root_is_an_svg(self) -> None:
        assert parse(to_svg([SZCZECINEK, KRAKOW])).tag == f"{SVG_NS}svg"

    def test_the_canvas_is_sized(self) -> None:
        root = parse(to_svg([SZCZECINEK, KRAKOW], width=800, height=600))
        assert root.get("width") == "800"
        assert root.get("height") == "600"
        assert root.get("viewBox") == "0 0 800 600"

    def test_the_height_can_follow_the_data(self) -> None:
        root = parse(to_svg([SZCZECINEK, KRAKOW], width=800))
        assert root.get("height") is not None
        assert float(root.get("height") or 0) > 0

    def test_it_announces_itself_to_a_screen_reader(self) -> None:
        root = parse(to_svg([SZCZECINEK, KRAKOW], title="Dynastia Piastów"))
        assert root.get("role") == "img"
        assert find(root, "title")[0].text == "Dynastia Piastów"

    def test_a_title_is_also_drawn_where_a_reader_can_see_it(self) -> None:
        # The file gets opened on its own, not only embedded somewhere
        # that supplies a heading.
        root = parse(to_svg([SZCZECINEK], title="Dynastia Piastów"))
        assert "Dynastia Piastów" in [element.text for element in find(root, "text")]

    def test_without_a_title_nothing_is_drawn_for_it(self) -> None:
        root = parse(to_svg([SZCZECINEK]))
        assert with_class(root, "text", "map-title") == []

    def test_a_title_with_markup_in_it_cannot_break_out(self) -> None:
        root = parse(to_svg([SZCZECINEK], title='Rok <1900> & "potem"'))
        assert find(root, "title")[0].text == 'Rok <1900> & "potem"'

    def test_a_place_name_with_markup_in_it_cannot_break_out(self) -> None:
        odd = group("Ba<r>&z", "BIRT", 52.0, 17.0, 1)
        texts = [element.text for element in find(parse(to_svg([odd])), "text")]
        assert "Ba<r>&z" in texts

    def test_drawing_nothing_is_refused(self) -> None:
        # An empty picture looks like a working pipeline that found no
        # data; the message has to say where the data went.
        with pytest.raises(ValueError, match="nothing to draw"):
            to_svg([])


class TestCircles:
    """The marks that carry the distribution."""

    def test_one_circle_per_group(self) -> None:
        circles = find(parse(to_svg([SZCZECINEK, KRAKOW, POZNAN])), "circle")
        assert len(circles) == 3

    def test_area_is_proportional_to_the_count(self) -> None:
        # Radius proportional to count would inflate a big place
        # quadratically -- 186 events would swallow the map.
        radii = {
            circle.get("data-place"): float(circle.get("r") or 0)
            for circle in find(parse(to_svg([SZCZECINEK, KRAKOW])), "circle")
        }
        assert radii["Szczecinek"] / radii["Kraków"] == pytest.approx(math.sqrt(4))

    def test_the_largest_circle_gets_the_full_radius(self) -> None:
        circles = find(parse(to_svg([SZCZECINEK, KRAKOW], max_radius=40)), "circle")
        assert max(float(circle.get("r") or 0) for circle in circles) == pytest.approx(40)

    def test_a_lone_event_stays_visible(self) -> None:
        # sqrt(1/500) of a 40px radius is under two pixels; a dot nobody
        # can see is the same as a dropped record.
        big = group("Giedlarowa", "BIRT", 50.24, 22.37, 500)
        circles = find(parse(to_svg([big, KRAKOW])), "circle")
        assert min(float(circle.get("r") or 0) for circle in circles) >= 2.0

    def test_big_circles_are_drawn_before_small_ones(self) -> None:
        # Otherwise a village with one birth vanishes under a city with a
        # hundred, and the map silently loses it.
        circles = find(parse(to_svg([KRAKOW, SZCZECINEK, POZNAN])), "circle")
        radii = [float(circle.get("r") or 0) for circle in circles]
        assert radii == sorted(radii, reverse=True)

    def test_north_is_up(self) -> None:
        circles = {
            circle.get("data-place"): float(circle.get("cy") or 0)
            for circle in find(parse(to_svg([SZCZECINEK, KRAKOW])), "circle")
        }
        assert circles["Szczecinek"] < circles["Kraków"]

    def test_east_is_right(self) -> None:
        circles = {
            circle.get("data-place"): float(circle.get("cx") or 0)
            for circle in find(parse(to_svg([POZNAN, KRAKOW])), "circle")
        }
        assert circles["Poznań"] < circles["Kraków"]

    def test_circles_are_translucent_so_overlaps_show(self) -> None:
        circle = find(parse(to_svg([SZCZECINEK, KRAKOW])), "circle")[0]
        opacity = float(circle.get("fill-opacity") or 1.0)
        assert 0.0 < opacity < 1.0

    def test_the_ring_carries_the_colour_at_full_strength(self) -> None:
        # The translucent fill shows density; the solid ring is what keeps
        # the three event colours distinguishable where they overlap.
        circle = find(parse(to_svg([SZCZECINEK, KRAKOW])), "circle")[0]
        assert circle.get("stroke") == circle.get("fill")
        assert circle.get("stroke-opacity") in (None, "1")


class TestColour:
    """One hue per kind of event, fixed."""

    def test_the_three_events_get_the_three_validated_hues(self) -> None:
        colours = {
            circle.get("data-tag"): circle.get("fill")
            for circle in find(parse(to_svg([SZCZECINEK, KRAKOW, POZNAN])), "circle")
        }
        assert colours == {
            "BIRT": DEFAULT_COLORS["BIRT"],
            "DEAT": DEFAULT_COLORS["DEAT"],
            "MARR": DEFAULT_COLORS["MARR"],
        }

    def test_the_three_hues_are_distinct(self) -> None:
        assert len(set(DEFAULT_COLORS.values())) == 3

    def test_a_tag_keeps_its_colour_when_others_disappear(self) -> None:
        # Colour follows the entity, never its rank: filtering a map down
        # to deaths must not repaint them with the first slot.
        alone = find(parse(to_svg([KRAKOW])), "circle")[0]
        assert alone.get("fill") == DEFAULT_COLORS["DEAT"]

    def test_an_unnamed_event_kind_shares_one_neutral(self) -> None:
        # Never invent a fourth hue: an unvalidated colour pair is worse
        # than an honest "other".
        residence = group("Warszawa", "RESI", 52.2297, 21.0122, 3)
        burial = group("Tyniec", "BURI", 50.0219, 19.8073, 2)
        colours = {
            circle.get("data-tag"): circle.get("fill")
            for circle in find(parse(to_svg([SZCZECINEK, residence, burial])), "circle")
        }
        assert colours["RESI"] == colours["BURI"] == OTHER_COLOR

    def test_the_caller_may_supply_their_own_hues(self) -> None:
        root = parse(to_svg([SZCZECINEK], colors={"BIRT": "#123456"}))
        assert find(root, "circle")[0].get("fill") == "#123456"

    def test_dark_mode_is_selected_not_inverted(self) -> None:
        style = find(parse(to_svg([SZCZECINEK, KRAKOW])), "style")[0].text or ""
        assert "prefers-color-scheme: dark" in style
        assert DEFAULT_COLORS["BIRT"] not in style.split("prefers-color-scheme: dark")[1]


class TestLegend:
    """Identity is never colour alone."""

    def test_every_event_kind_present_is_named(self) -> None:
        texts = [element.text for element in find(parse(to_svg([SZCZECINEK, KRAKOW])), "text")]
        assert "BIRT" in texts
        assert "DEAT" in texts

    def test_an_absent_event_kind_is_not_named(self) -> None:
        texts = [element.text for element in find(parse(to_svg([SZCZECINEK])), "text")]
        assert "DEAT" not in texts

    def test_the_legend_can_be_renamed_for_a_reader(self) -> None:
        root = parse(to_svg([SZCZECINEK], legend_names={"BIRT": "urodzenia"}))
        assert "urodzenia" in [element.text for element in find(root, "text")]

    def test_the_legend_has_a_swatch_per_entry(self) -> None:
        swatches = with_class(parse(to_svg([SZCZECINEK, KRAKOW])), "rect", "legend-swatch")
        assert len(swatches) == 2


class TestLabels:
    """Direct labels, because two of the hues sit under 3:1 on white."""

    def test_the_biggest_places_are_named_on_the_map(self) -> None:
        texts = [element.text for element in find(parse(to_svg([SZCZECINEK, KRAKOW])), "text")]
        assert "Szczecinek" in texts

    def test_labelling_stops_where_it_would_become_clutter(self) -> None:
        groups = [
            group(f"Wieś {n}", "BIRT", 52.0 + n / 10, 17.0 + n / 10, 20 - n) for n in range(9)
        ]
        texts = [element.text for element in find(parse(to_svg(groups, labels=3)), "text")]
        assert "Wieś 0" in texts
        assert "Wieś 8" not in texts

    def test_labels_can_be_turned_off(self) -> None:
        texts = [element.text for element in find(parse(to_svg([SZCZECINEK], labels=0)), "text")]
        assert "Szczecinek" not in texts

    def test_a_label_is_haloed_so_it_survives_a_dark_circle(self) -> None:
        labels = with_class(parse(to_svg([SZCZECINEK])), "text", "place-label")
        assert labels[0].get("paint-order") == "stroke"


class TestMigrations:
    """Arrows over the same picture."""

    @pytest.fixture
    def route(self) -> MigrationRoute:
        return MigrationRoute(
            origin="Szczecinek",
            destination="Kraków",
            origin_latitude=53.7089,
            origin_longitude=16.6947,
            destination_latitude=50.0647,
            destination_longitude=19.9450,
            count=3,
            migrations=(),
        )

    def test_a_route_is_drawn_as_a_line(self, route: MigrationRoute) -> None:
        root = parse(to_svg([SZCZECINEK, KRAKOW], routes=[route]))
        assert len(with_class(root, "line", "route")) == 1

    def test_the_line_joins_the_two_circles(self, route: MigrationRoute) -> None:
        root = parse(to_svg([SZCZECINEK, KRAKOW], routes=[route]))
        line = with_class(root, "line", "route")[0]
        circles = {
            circle.get("data-place"): (float(circle.get("cx") or 0), float(circle.get("cy") or 0))
            for circle in find(root, "circle")
        }
        assert (float(line.get("x1") or 0), float(line.get("y1") or 0)) == pytest.approx(
            circles["Szczecinek"]
        )

    def test_a_heavier_route_is_drawn_thicker(self, route: MigrationRoute) -> None:
        light = replace(route, count=1, destination="Poznań", destination_longitude=16.9252)
        root = parse(to_svg([SZCZECINEK, KRAKOW], routes=[route, light]))
        widths = sorted(
            float(line.get("stroke-width") or 0) for line in with_class(root, "line", "route")
        )
        assert widths[0] < widths[1]

    def test_routes_of_equal_weight_are_drawn_thin(self, route: MigrationRoute) -> None:
        # Width encodes how many people took a road. When every road was
        # taken once, that number is one, and drawing them all at the
        # maximum width says the opposite.
        # The Piast file's own shape: eight moves, eight distinct routes,
        # every one of them walked once.
        once = replace(route, count=1)
        root = parse(to_svg([SZCZECINEK, KRAKOW], routes=[once, once]))
        assert all(
            float(line.get("stroke-width") or 0) <= 1.5
            for line in with_class(root, "line", "route")
        )

    def test_the_arrow_says_which_way(self, route: MigrationRoute) -> None:
        root = parse(to_svg([SZCZECINEK, KRAKOW], routes=[route]))
        assert find(root, "marker")
        assert with_class(root, "line", "route")[0].get("marker-end") is not None

    def test_the_arrowhead_does_not_grow_with_the_line(self, route: MigrationRoute) -> None:
        # SVG scales markers by stroke-width by default, so a heavy route
        # gets an arrowhead several times the size of the towns.
        marker = find(parse(to_svg([SZCZECINEK, KRAKOW], routes=[route])), "marker")[0]
        assert marker.get("markerUnits") == "userSpaceOnUse"

    def test_the_arrow_stops_short_of_its_destination(self, route: MigrationRoute) -> None:
        # Landing on the centre puts the head over the circle it points at.
        root = parse(to_svg([SZCZECINEK, KRAKOW], routes=[route]))
        line = with_class(root, "line", "route")[0]
        target = next(c for c in find(root, "circle") if c.get("data-place") == "Kraków")
        gap = math.dist(
            (float(line.get("x2") or 0), float(line.get("y2") or 0)),
            (float(target.get("cx") or 0), float(target.get("cy") or 0)),
        )
        assert 0 < gap < 15

    def test_routes_alone_can_frame_a_map(self, route: MigrationRoute) -> None:
        # Both endpoints have to be inside the canvas even when no circle
        # asked for them.
        root = parse(to_svg([], routes=[route], width=600, height=400))
        line = find(root, "line")[0]
        for coordinate in ("x1", "y1", "x2", "y2"):
            assert 0 <= float(line.get(coordinate) or -1) <= 600


class TestGraticule:
    """Reference lines, because circles on white say nothing about where."""

    def test_meridians_and_parallels_are_drawn_by_default(self) -> None:
        lines = with_class(parse(to_svg([SZCZECINEK, KRAKOW, POZNAN])), "line", "graticule")
        assert len(lines) >= 4

    def test_meridians_are_vertical_and_parallels_horizontal(self) -> None:
        lines = with_class(parse(to_svg([SZCZECINEK, KRAKOW, POZNAN])), "line", "graticule")
        for line in lines:
            x1, y1 = float(line.get("x1") or 0), float(line.get("y1") or 0)
            x2, y2 = float(line.get("x2") or 0), float(line.get("y2") or 0)
            assert x1 == pytest.approx(x2) or y1 == pytest.approx(y2)

    def test_the_lines_are_labelled_in_degrees(self) -> None:
        texts = [
            element.text or ""
            for element in with_class(
                parse(to_svg([SZCZECINEK, KRAKOW])), "text", "graticule-label"
            )
        ]
        assert any("°N" in text for text in texts)
        assert any("°E" in text for text in texts)

    def test_the_western_hemisphere_is_labelled_w(self) -> None:
        boston = group("Boston", "BIRT", 42.36, -71.06, 1)
        chicago = group("Chicago", "DEAT", 41.88, -87.63, 1)
        texts = [
            element.text or ""
            for element in with_class(parse(to_svg([boston, chicago])), "text", "graticule-label")
        ]
        assert any("°W" in text for text in texts)

    def test_the_spacing_adapts_to_the_extent(self) -> None:
        # A map of one county and a map of a continent cannot share a step
        # without one of them being unreadable.
        county = [group("A", "BIRT", 53.70, 16.69, 1), group("B", "DEAT", 53.75, 16.74, 1)]
        continent = [group("A", "BIRT", 36.0, -9.0, 1), group("B", "DEAT", 60.0, 30.0, 1)]
        assert len(with_class(parse(to_svg(county)), "line", "graticule")) < 40
        assert len(with_class(parse(to_svg(continent)), "line", "graticule")) < 40

    def test_a_step_can_be_chosen(self) -> None:
        coarse = with_class(parse(to_svg([SZCZECINEK, KRAKOW], graticule=10)), "line", "graticule")
        fine = with_class(parse(to_svg([SZCZECINEK, KRAKOW], graticule=1)), "line", "graticule")
        assert len(fine) > len(coarse)

    def test_the_graticule_can_be_turned_off(self) -> None:
        root = parse(to_svg([SZCZECINEK, KRAKOW], graticule=0))
        assert with_class(root, "line", "graticule") == []

    def test_the_graticule_is_drawn_under_the_data(self) -> None:
        root = parse(to_svg([SZCZECINEK, KRAKOW]))
        tags = [child.tag for child in root.iter()]
        assert tags.index(f"{SVG_NS}line") < tags.index(f"{SVG_NS}circle")


class TestScaleBar:
    """How far apart two circles actually are."""

    def test_a_scale_bar_is_drawn(self) -> None:
        assert with_class(parse(to_svg([SZCZECINEK, KRAKOW])), "line", "scalebar")

    def test_it_is_labelled_with_a_round_distance(self) -> None:
        texts = [
            element.text or ""
            for element in with_class(parse(to_svg([SZCZECINEK, KRAKOW])), "text", "scalebar-label")
        ]
        assert len(texts) == 1
        assert texts[0].endswith("km")
        number = float(texts[0].removesuffix(" km"))
        assert number in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000)

    def test_the_bar_is_the_length_it_claims(self) -> None:
        root = parse(to_svg([SZCZECINEK, KRAKOW], width=900, height=900, padding=40))
        bar = with_class(root, "line", "scalebar")[0]
        label = with_class(root, "text", "scalebar-label")[0].text or ""
        drawn = abs(float(bar.get("x2") or 0) - float(bar.get("x1") or 0))
        # Reconstruct the claim independently of the drawing code.
        viewport = Viewport.fit(
            [(SZCZECINEK.latitude, SZCZECINEK.longitude), (KRAKOW.latitude, KRAKOW.longitude)],
            width=900,
            height=900,
            padding=40,
        )
        claimed_metres = float(label.removesuffix(" km")) * 1000.0
        assert drawn == pytest.approx(claimed_metres / viewport.metres_per_pixel(), rel=0.01)

    def test_a_smaller_map_gets_a_smaller_distance(self) -> None:
        def claim(groups: list[PlaceGroup]) -> float:
            root = parse(to_svg(groups, width=900, height=900))
            text = with_class(root, "text", "scalebar-label")[0].text or ""
            return float(text.removesuffix(" km"))

        county = [group("A", "BIRT", 53.70, 16.69, 1), group("B", "DEAT", 53.75, 16.74, 1)]
        assert claim(county) < claim([SZCZECINEK, KRAKOW])

    def test_the_scale_bar_can_be_turned_off(self) -> None:
        root = parse(to_svg([SZCZECINEK, KRAKOW], scalebar=False))
        assert with_class(root, "line", "scalebar") == []


class TestBasemap:
    """An outline underneath, supplied by the caller."""

    OUTLINE = json.dumps(
        {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[14.0, 49.0], [24.0, 49.0], [24.0, 55.0], [14.0, 55.0]]],
                    },
                    "properties": {},
                }
            ],
        }
    )

    def test_a_polygon_becomes_a_path(self) -> None:
        root = parse(to_svg([SZCZECINEK, KRAKOW], basemap=self.OUTLINE))
        assert find(root, "path")

    def test_by_default_the_outline_does_not_move_the_data(self) -> None:
        # The normal outline is a file of every country on earth. Letting
        # it set the frame would zoom a family in Wielkopolska out to the
        # whole globe -- so the data frames the map and the outline is
        # background, clipped to it.
        without = parse(to_svg([SZCZECINEK, KRAKOW], width=600, height=600))
        with_outline = parse(
            to_svg([SZCZECINEK, KRAKOW], width=600, height=600, basemap=self.OUTLINE)
        )
        assert find(without, "circle")[0].get("cx") == find(with_outline, "circle")[0].get("cx")

    def test_frame_basemap_shows_the_whole_outline(self) -> None:
        # "Draw Poland, and my two villages on it" -- a different and
        # equally reasonable request from "draw my two villages".
        root = parse(
            to_svg(
                [SZCZECINEK, KRAKOW],
                width=600,
                height=600,
                basemap=self.OUTLINE,
                frame="basemap",
            )
        )
        corners = [(49.0, 14.0), (55.0, 24.0)]
        viewport = Viewport.fit(corners, width=600, height=600, padding=56.0)
        drawn = float(find(root, "circle")[0].get("cx") or 0)
        # abs=0.01 because the drawing rounds coordinates to two places.
        expected = viewport.place(SZCZECINEK.latitude, SZCZECINEK.longitude)[0]
        assert drawn == pytest.approx(expected, abs=0.01)

    def test_frame_both_covers_data_and_outline(self) -> None:
        far = group("Sydney", "BIRT", -33.87, 151.21, 1)
        root = parse(to_svg([SZCZECINEK, far], width=600, basemap=self.OUTLINE, frame="both"))
        assert len(find(root, "circle")) == 2

    def test_an_unknown_frame_is_refused(self) -> None:
        with pytest.raises(ValueError, match="frame"):
            to_svg([SZCZECINEK, KRAKOW], basemap=self.OUTLINE, frame="sideways")

    def test_geometry_outside_the_frame_is_not_drawn(self) -> None:
        # A world file is 250 countries; a map of Wielkopolska has no
        # pixels to spend on Australia's coastline.
        world = json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    json.loads(self.OUTLINE)["features"][0],
                    {
                        "type": "Feature",
                        "properties": {},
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
        assert len(find(parse(to_svg([SZCZECINEK, KRAKOW], basemap=world)), "path")) == 1

    def test_the_outline_is_drawn_before_the_data(self) -> None:
        root = parse(to_svg([SZCZECINEK, KRAKOW], basemap=self.OUTLINE))
        children = [child.tag for child in root.iter()]
        assert children.index(f"{SVG_NS}path") < children.index(f"{SVG_NS}circle")

    def test_a_line_geometry_is_accepted(self) -> None:
        rivers = json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [[18.0, 50.0], [18.5, 54.0]],
                        },
                        "properties": {},
                    }
                ],
            }
        )
        assert find(parse(to_svg([SZCZECINEK, KRAKOW], basemap=rivers)), "path")

    def test_a_multipolygon_is_accepted(self) -> None:
        # Placed over the data, since anything outside the frame is now
        # culled and would make this test about culling instead.
        islands = json.dumps(
            {
                "type": "Feature",
                "geometry": {
                    "type": "MultiPolygon",
                    "coordinates": [[[[18.0, 51.0], [19.0, 51.0], [19.0, 52.0]]]],
                },
                "properties": {},
            }
        )
        assert find(parse(to_svg([SZCZECINEK, KRAKOW], basemap=islands)), "path")

    def test_unparsable_basemap_json_is_reported(self) -> None:
        with pytest.raises(ValueError, match="basemap"):
            to_svg([SZCZECINEK], basemap="{not json")

    def test_a_geometry_type_that_is_not_drawable_is_skipped(self) -> None:
        # A gazetteer of towns exported as GeoJSON is all points; skipping
        # them is better than refusing the whole outline.
        points = json.dumps(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [18.0, 52.0]},
                "properties": {},
            }
        )
        assert find(parse(to_svg([SZCZECINEK, KRAKOW], basemap=points)), "path") == []


class TestEndToEnd:
    """The path a caller actually walks."""

    def test_a_document_becomes_a_map(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 NAME Jan /Odonic/",
                "1 BIRT",
                "2 PLAC Szczecinek",
                "1 DEAT",
                "2 PLAC Kraków",
            ]
        )
        gazetteer = Gazetteer(
            [Place("Szczecinek", 53.7089, 16.6947), Place("Kraków", 50.0647, 19.9450)]
        )
        groups = group_by_place(event_places(doc), gazetteer)
        assert len(find(parse(to_svg(groups)), "circle")) == 2

    def test_an_event_with_a_name_reaches_the_drawing(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 NAME Jan /Odonic/", "1 BIRT", "2 PLAC Szczecinek"]
        )
        gazetteer = Gazetteer([Place("Szczecinek", 53.7089, 16.6947)])
        groups = group_by_place(event_places(doc), gazetteer)
        assert isinstance(groups[0].events[0], PlaceEvent)
        assert "Szczecinek" in to_svg(groups)
