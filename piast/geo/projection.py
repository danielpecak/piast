"""Turning latitude/longitude into positions in a drawing.

Web Mercator, the projection every online map uses, so a picture made
here looks like the map a reader already has in their head. Its cost is
well known and worth stating: areas far from the equator are inflated.
For a tree that fits inside one country this is invisible; for one
spanning Europe and Australia it is not, and no genealogical drawing has
a reason to prefer it in that case beyond familiarity.

The poles are clamped rather than projected — Mercator sends them to
infinity, which a canvas cannot hold.

``Viewport`` frames a set of points inside a rectangle **at equal scale
on both axes**. Stretching to fill the canvas would gain a little ink
and lose the one thing a map is for: shape.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

MERCATOR_LATITUDE_LIMIT = 85.05112878
"""Latitude at which the projection reaches the edge of the square.

The conventional Web Mercator cutoff — the value that makes the world a
square. Anything nearer a pole is clamped to it.
"""


def project(latitude: float, longitude: float) -> tuple[float, float]:
    """Projects a coordinate onto the unit square.

    Args:
        latitude: Degrees north. Clamped to ±``MERCATOR_LATITUDE_LIMIT``.
        longitude: Degrees east.

    Returns:
        ``(x, y)`` in ``0.0``–``1.0``, with ``x`` growing east and ``y``
        growing **south** — screen order, so a caller never has to
        remember to flip an axis.
    """
    clamped = max(-MERCATOR_LATITUDE_LIMIT, min(MERCATOR_LATITUDE_LIMIT, latitude))
    radians = math.radians(clamped)
    x = (longitude + 180.0) / 360.0
    y = 0.5 - math.log(math.tan(math.pi / 4.0 + radians / 2.0)) / (2.0 * math.pi)
    return x, y


EARTH_CIRCUMFERENCE = 40075016.686
"""Metres round the equator (WGS 84), for turning pixels into distance."""


def unproject(x: float, y: float) -> tuple[float, float]:
    """The inverse of ``project``: a point on the unit square as a coordinate.

    Positions outside the unit square are clamped to its edge, the same
    way ``project`` clamps the poles. A canvas can extend past the world —
    a viewport framing a single point covers it hundreds of times over —
    and the honest answer for "which coordinate is off the edge of the
    globe" is the edge itself, not an overflow.

    Args:
        x: Position across, ``0.0``–``1.0``.
        y: Position down, ``0.0``–``1.0``.

    Returns:
        ``(latitude, longitude)`` in degrees.
    """
    clamped_x = max(0.0, min(1.0, x))
    clamped_y = max(0.0, min(1.0, y))
    longitude = clamped_x * 360.0 - 180.0
    latitude = math.degrees(
        2.0 * math.atan(math.exp((0.5 - clamped_y) * 2.0 * math.pi)) - math.pi / 2.0
    )
    return latitude, longitude


@dataclass(frozen=True, slots=True)
class Viewport:
    """A fixed mapping from coordinates to pixel positions in one picture.

    Attributes:
        width: Canvas width in pixels.
        height: Canvas height in pixels.
        scale: Pixels per unit of projected space, the same for both axes.
        offset_x: Pixels added to the scaled ``x``.
        offset_y: Pixels added to the scaled ``y``.
    """

    width: float
    height: float
    scale: float
    offset_x: float
    offset_y: float

    @classmethod
    def fit(
        cls,
        coordinates: Iterable[tuple[float, float]],
        *,
        width: float,
        height: float | None = None,
        padding: float = 20.0,
    ) -> Viewport:
        """Frames ``coordinates`` inside a canvas, centred and unstretched.

        Args:
            coordinates: ``(latitude, longitude)`` pairs that must all be
                visible. Pass basemap corners along with the data points
                when the outline has to fit too.
            width: Canvas width in pixels.
            height: Canvas height in pixels, or ``None`` to derive one
                that matches the shape of the data — which for a
                north–south spread means a tall picture, not a wide one.
            padding: Pixels of margin on every side. Circles are drawn
                centred on their point, so leave room for their radius.

        Returns:
            A viewport whose ``place`` maps every given coordinate inside
            the padded area.

        Raises:
            ValueError: If no coordinates are given, if ``width`` is not
                positive, or if the padding leaves no room to draw in.
        """
        projected = [project(latitude, longitude) for latitude, longitude in coordinates]
        if not projected:
            raise ValueError("no coordinates to fit")
        if width <= 0:
            raise ValueError(f"width must be positive, got {width}")

        min_x = min(point[0] for point in projected)
        max_x = max(point[0] for point in projected)
        min_y = min(point[1] for point in projected)
        max_y = max(point[1] for point in projected)
        span_x = max_x - min_x
        span_y = max_y - min_y

        inner_width = width - 2.0 * padding
        if inner_width <= 0:
            raise ValueError(f"padding {padding} leaves no width to draw in")
        if height is None:
            # A single point, or one line of them, says nothing about the
            # shape of the picture; a square is the neutral answer.
            ratio = span_y / span_x if span_x > 0 and span_y > 0 else 1.0
            height = inner_width * ratio + 2.0 * padding
        inner_height = height - 2.0 * padding
        if inner_height <= 0:
            raise ValueError(f"padding {padding} leaves no height to draw in")

        scales = [
            inner_width / span_x if span_x > 0 else math.inf,
            inner_height / span_y if span_y > 0 else math.inf,
        ]
        # Both spans zero means one point (or several at one spot): any
        # scale places it, and centring is the only sensible framing.
        scale = min(scales) if min(scales) < math.inf else 1.0

        offset_x = padding + (inner_width - span_x * scale) / 2.0 - min_x * scale
        offset_y = padding + (inner_height - span_y * scale) / 2.0 - min_y * scale
        return cls(width=width, height=height, scale=scale, offset_x=offset_x, offset_y=offset_y)

    def bounds(self) -> tuple[float, float, float, float]:
        """The coordinates of the canvas corners.

        Wider than the extent of the points it was fitted to, because of
        the padding — which is what a graticule has to know, since it
        draws across the whole picture rather than across the data.

        Returns:
            ``(south, west, north, east)`` in degrees.
        """
        north, west = unproject(-self.offset_x / self.scale, -self.offset_y / self.scale)
        south, east = unproject(
            (self.width - self.offset_x) / self.scale,
            (self.height - self.offset_y) / self.scale,
        )
        return south, west, north, east

    def metres_per_pixel(self) -> float:
        """Ground distance one pixel covers, at the middle of the canvas.

        Mercator stretches with latitude, so this is a single honest
        number only near the latitude it is measured at — fine for a
        scale bar on a map of one country, misleading on a map of the
        world. That is a property of the projection, not of this method.

        Returns:
            Metres per pixel at the canvas's middle latitude.
        """
        south, _west, north, _east = self.bounds()
        middle = math.radians((south + north) / 2.0)
        return EARTH_CIRCUMFERENCE * math.cos(middle) / self.scale

    def place(self, latitude: float, longitude: float) -> tuple[float, float]:
        """Maps a coordinate to a pixel position in this picture.

        Args:
            latitude: Degrees north.
            longitude: Degrees east.

        Returns:
            ``(x, y)`` in pixels, ``y`` measured downwards from the top
            edge, as SVG expects.
        """
        x, y = project(latitude, longitude)
        return x * self.scale + self.offset_x, y * self.scale + self.offset_y
