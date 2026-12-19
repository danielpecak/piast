"""Tests for piast.geo.projection — globe to flat drawing surface."""

from __future__ import annotations

import pytest

from piast.geo.projection import MERCATOR_LATITUDE_LIMIT, Viewport, project


class TestProject:
    """Web Mercator onto the unit square, y growing downwards."""

    def test_null_island_is_the_centre(self) -> None:
        x, y = project(0.0, 0.0)
        assert x == pytest.approx(0.5)
        assert y == pytest.approx(0.5)

    def test_longitude_spans_the_full_width(self) -> None:
        assert project(0.0, -180.0)[0] == pytest.approx(0.0)
        assert project(0.0, 180.0)[0] == pytest.approx(1.0)

    def test_longitude_is_linear(self) -> None:
        assert project(0.0, 90.0)[0] == pytest.approx(0.75)

    def test_north_is_up(self) -> None:
        # The one property every other drawing decision depends on.
        assert project(52.4, 16.9)[1] < project(50.0, 16.9)[1]

    def test_east_is_right(self) -> None:
        assert project(52.0, 16.9)[0] < project(52.0, 19.9)[0]

    def test_the_latitude_limit_maps_to_the_edges(self) -> None:
        assert project(MERCATOR_LATITUDE_LIMIT, 0.0)[1] == pytest.approx(0.0, abs=1e-6)
        assert project(-MERCATOR_LATITUDE_LIMIT, 0.0)[1] == pytest.approx(1.0, abs=1e-6)

    def test_the_poles_are_clamped_rather_than_infinite(self) -> None:
        # Mercator sends the poles to infinity; a drawing cannot have that.
        assert project(90.0, 0.0)[1] == pytest.approx(0.0, abs=1e-6)
        assert project(-90.0, 0.0)[1] == pytest.approx(1.0, abs=1e-6)

    def test_latitude_is_not_linear(self) -> None:
        # If it were, this would be a plate carrée and the shapes would be
        # wrong; the growing spacing towards the pole is the whole point.
        equatorial = project(0.0, 0.0)[1] - project(20.0, 0.0)[1]
        northern = project(40.0, 0.0)[1] - project(60.0, 0.0)[1]
        assert northern > equatorial


class TestUnproject:
    """Back from the drawing surface to the globe."""

    @pytest.mark.parametrize(
        "point", [(0.0, 0.0), (52.4064, 16.9252), (-33.8688, 151.2093), (60.0, -120.0)]
    )
    def test_round_trips(self, point: tuple[float, float]) -> None:
        from piast.geo.projection import unproject

        latitude, longitude = point
        back = unproject(*project(latitude, longitude))
        assert back[0] == pytest.approx(latitude)
        assert back[1] == pytest.approx(longitude)

    def test_the_corners_of_the_unit_square_are_the_corners_of_the_world(self) -> None:
        from piast.geo.projection import unproject

        assert unproject(0.0, 0.0) == pytest.approx((MERCATOR_LATITUDE_LIMIT, -180.0))
        assert unproject(1.0, 1.0) == pytest.approx((-MERCATOR_LATITUDE_LIMIT, 180.0))

    def test_positions_off_the_world_are_clamped_not_fatal(self) -> None:
        # A viewport framing a single point has no extent to scale to, so
        # its canvas corners land hundreds of worlds away. The inverse has
        # to answer something rather than overflow.
        from piast.geo.projection import unproject

        assert unproject(-4000.0, -4000.0) == pytest.approx((MERCATOR_LATITUDE_LIMIT, -180.0))
        assert unproject(4000.0, 4000.0) == pytest.approx((-MERCATOR_LATITUDE_LIMIT, 180.0))

    def test_a_single_point_viewport_still_has_bounds(self) -> None:
        bounds = Viewport.fit([POZNAN], width=800, height=800).bounds()
        assert bounds == pytest.approx(
            (-MERCATOR_LATITUDE_LIMIT, -180.0, MERCATOR_LATITUDE_LIMIT, 180.0)
        )


POZNAN = (52.4064, 16.9252)
KRAKOW = (50.0647, 19.9450)
GDANSK = (54.3520, 18.6466)


class TestViewportFit:
    """Framing a set of points inside a picture."""

    def test_requires_at_least_one_point(self) -> None:
        with pytest.raises(ValueError, match="no coordinates"):
            Viewport.fit([], width=800)

    def test_extremes_land_on_the_padding(self) -> None:
        viewport = Viewport.fit([POZNAN, KRAKOW, GDANSK], width=800, height=800, padding=40)
        xs = [viewport.place(*point)[0] for point in (POZNAN, KRAKOW, GDANSK)]
        ys = [viewport.place(*point)[1] for point in (POZNAN, KRAKOW, GDANSK)]
        # The wider-in-scale axis binds; the other is centred inside it.
        assert min(min(xs), min(ys)) == pytest.approx(40.0)
        assert max(max(xs), max(ys)) == pytest.approx(760.0)

    def test_everything_stays_inside_the_canvas(self) -> None:
        viewport = Viewport.fit([POZNAN, KRAKOW, GDANSK], width=800, height=300, padding=10)
        for point in (POZNAN, KRAKOW, GDANSK):
            x, y = viewport.place(*point)
            assert 10 <= x <= 790
            assert 10 <= y <= 290

    def test_the_aspect_ratio_is_preserved(self) -> None:
        # Equal scale on both axes, or Poland comes out stretched.
        viewport = Viewport.fit([POZNAN, KRAKOW, GDANSK], width=1000, height=200, padding=0)
        west = viewport.place(52.0, 16.0)
        east = viewport.place(52.0, 17.0)
        north = viewport.place(53.0, 16.0)
        south = viewport.place(52.0, 16.0)
        degrees_x = project(52.0, 17.0)[0] - project(52.0, 16.0)[0]
        degrees_y = project(52.0, 16.0)[1] - project(53.0, 16.0)[1]
        assert (east[0] - west[0]) / degrees_x == pytest.approx(
            (south[1] - north[1]) / degrees_y
        )

    def test_north_is_still_up_after_fitting(self) -> None:
        viewport = Viewport.fit([POZNAN, KRAKOW, GDANSK], width=800)
        assert viewport.place(*GDANSK)[1] < viewport.place(*KRAKOW)[1]

    def test_east_is_still_right_after_fitting(self) -> None:
        viewport = Viewport.fit([POZNAN, KRAKOW, GDANSK], width=800)
        assert viewport.place(*POZNAN)[0] < viewport.place(*KRAKOW)[0]

    def test_height_defaults_to_the_shape_of_the_data(self) -> None:
        # These three cities span more north-south than east-west, so the
        # honest picture is a tall one. Deriving a height that keeps the
        # canvas comfortable would mean stretching or cropping.
        viewport = Viewport.fit([POZNAN, KRAKOW, GDANSK], width=800, padding=0)
        span_x = project(0.0, 19.9450)[0] - project(0.0, 16.9252)[0]
        span_y = project(50.0647, 0.0)[1] - project(54.3520, 0.0)[1]
        assert viewport.height / viewport.width == pytest.approx(span_y / span_x)
        assert viewport.height > viewport.width

    def test_a_wide_spread_derives_a_wide_picture(self) -> None:
        viewport = Viewport.fit([(52.0, 0.0), (52.0, 40.0), (52.4, 20.0)], width=800, padding=0)
        assert viewport.height < viewport.width

    def test_a_single_point_derives_a_square(self) -> None:
        # No extent means no shape to preserve; anything else would be a
        # number invented out of one coordinate.
        viewport = Viewport.fit([POZNAN], width=800, padding=0)
        assert viewport.height == pytest.approx(viewport.width)

    def test_a_single_point_lands_in_the_middle(self) -> None:
        # No extent to scale to; the alternative is a division by zero.
        viewport = Viewport.fit([POZNAN], width=800, height=400)
        assert viewport.place(*POZNAN) == pytest.approx((400.0, 200.0))

    def test_points_sharing_a_latitude_do_not_collapse_the_height(self) -> None:
        viewport = Viewport.fit([(52.0, 16.0), (52.0, 20.0)], width=800, height=400)
        x1, y1 = viewport.place(52.0, 16.0)
        x2, y2 = viewport.place(52.0, 20.0)
        assert y1 == pytest.approx(y2)
        assert x1 < x2

    def test_points_sharing_a_longitude_do_not_collapse_the_width(self) -> None:
        viewport = Viewport.fit([(50.0, 18.0), (54.0, 18.0)], width=800, height=400)
        x1, y1 = viewport.place(50.0, 18.0)
        x2, y2 = viewport.place(54.0, 18.0)
        assert x1 == pytest.approx(x2)
        assert y1 > y2

    def test_padding_larger_than_the_canvas_is_refused(self) -> None:
        with pytest.raises(ValueError, match="padding"):
            Viewport.fit([POZNAN, KRAKOW], width=100, height=100, padding=60)

    def test_a_non_positive_width_is_refused(self) -> None:
        with pytest.raises(ValueError, match="width"):
            Viewport.fit([POZNAN], width=0)

    def test_bounds_describe_the_visible_canvas(self) -> None:
        # What a graticule needs: which degrees are actually on screen,
        # including the padding, which shows more than the data's extent.
        viewport = Viewport.fit([POZNAN, KRAKOW, GDANSK], width=800, height=800, padding=40)
        south, west, north, east = viewport.bounds()
        assert south < KRAKOW[0] < GDANSK[0] < north
        assert west < POZNAN[1] < KRAKOW[1] < east

    def test_bounds_agree_with_place(self) -> None:
        viewport = Viewport.fit([POZNAN, KRAKOW], width=800, height=600, padding=20)
        south, west, north, east = viewport.bounds()
        assert viewport.place(north, west) == pytest.approx((0.0, 0.0), abs=1e-6)
        assert viewport.place(south, east) == pytest.approx((800.0, 600.0), abs=1e-6)

    def test_metres_per_pixel_shrinks_as_the_map_zooms_in(self) -> None:
        wide = Viewport.fit([(50.0, 10.0), (54.0, 24.0)], width=800, height=800, padding=0)
        tight = Viewport.fit([(52.0, 16.9), (52.5, 17.4)], width=800, height=800, padding=0)
        assert tight.metres_per_pixel() < wide.metres_per_pixel()

    def test_metres_per_pixel_is_plausible_for_poland(self) -> None:
        # ~4 degrees of latitude across 800 px is roughly 550 m/px; the
        # assertion is loose because the point is catching a unit error,
        # not pinning a constant.
        viewport = Viewport.fit([(50.0, 19.0), (54.0, 19.0)], width=800, height=800, padding=0)
        assert 200.0 < viewport.metres_per_pixel() < 1500.0

    def test_extra_coordinates_can_widen_the_frame(self) -> None:
        # A basemap outline has to fit in the same picture as the points.
        narrow = Viewport.fit([POZNAN], width=800, height=800, padding=0)
        wide = Viewport.fit([POZNAN, (49.0, 14.0), (55.0, 24.0)], width=800, height=800, padding=0)
        assert wide.place(*POZNAN) != narrow.place(*POZNAN)
