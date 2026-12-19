#!/usr/bin/env python3
"""Generate the fractal piast wheels (F1, F2, F3) and the logo as plain SVG.

The wheel is one recursive rule. Every node is a small pi: an arc (its bar)
and two legs; each leg ends in a node of the next level, half as wide.
Levels approach the rim geometrically, so the gap left to radius 1 shrinks
by the factor `ratio` every time.

Usage:
    python make_fractal.py F1 -o F1-inv.svg
    python make_fractal.py F1 --word -o piast-logo-f1.svg  # wheel + "piast"
    python make_fractal.py F1 --pi drawn -o piast-logo-pi.svg        # wheel + "πast"
    python make_fractal.py F1 --pi latex -o piast-logo-pi-latex.svg  # LaTeX's own \\pi
    python make_fractal.py icon -o piast-icon.svg         # readable at 16 px
    python make_fractal.py F1 --depth 3 --stroke 0.08 -o try.svg

`--size` is the height in pixels a viewer opens the file at (SVG scales
freely either way); `--size 0` leaves it out, as in the original F1-F3 files.

The wheels need the stdlib only. `--word` and `--pi` also need fontTools, which reads the
letter shapes from the font in fonts/ and stores them as curves, so the SVG
looks the same where the font is not installed.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path

from make_logo import RED, _f, _pt

VIEW = 1.08  # half-side of the square view box around the wheel
FONT = Path(__file__).parent / "fonts" / "UniversalisADFStd-Bold.otf"
X_HEIGHT = 0.80  # height of the letter x, in wheel radii
LETTER_GAP = 0.09  # gap between p and i in x-heights; sets the tracking of the word
WORD_GAP = 0.34  # space between the wheel and the word
PI_GAP = 0.058  # gap between a pi and the a, in x-heights

# Letters that can stand for the "pi" of "piast": outlines with y up and the
# baseline at y=0. Any scale will do, they are resized to the x-height.
PI_OUTLINES: dict[str, str] = {
    # The shape of \pi with the stem width and the flat cuts of Universalis Bold,
    # whose own pi is slanted and does not match the upright "ast".
    "drawn": (
        "M612,448 H204 C100,448 34,390 4,280 L98,252 C116,320 146,355 192,355 "
        "C192,220 160,104 84,0 H208 C272,104 302,220 302,355 H404 V142 "
        "C404,44 456,-10 536,-10 C562,-10 584,-5 604,5 V98 C592,92 580,89 566,89 "
        "C532,89 514,108 514,146 V355 H612 Z"
    ),
    # U+1D745 (bold italic pi) of Latin Modern Math 1.959, (c) B. Jackowski,
    # P. Strzelczyk and P. Pianowski, GUST Font License.
    "latex": (
        "M668,405 C668,444 633,444 615,444 H222 C201,444 158,444 105,396 "
        "C70,364 31,313 31,303 C31,289 43,289 54,289 C69,289 70,290 79,301 "
        "C117,348 183,348 202,348 H262 C237,269 197,187 143,86 C127,56 124,51 124,37 "
        "C124,10 146,-8 172,-8 C193,-8 208,3 215,9 C230,24 231,28 236,49 L312,348 H424 "
        "C402,255 391,194 391,135 C391,67 409,-9 457,-9 C490,-9 526,24 526,56 "
        "C526,68 523,74 514,89 C468,170 468,247 468,274 C468,298 468,308 474,348 H598 "
        "C617,348 633,348 648,363 C655,370 668,382 668,405 Z"
    ),
}


@dataclass(frozen=True)
class FractalStyle:
    """Fractal wheel geometry, in units where the limit circle has radius 1."""

    stems: int = 4  # spokes leaving the hub; each carries one fractal
    depth: int = 4  # levels of pi forks on every stem
    stem_r: float = 0.34  # radius of the first arc, i.e. stem length
    ratio: float = 0.56  # gap to the rim shrinks by this factor per level
    bar: float = 0.35  # half-length of an arc as a fraction of its sector (0.5 = arcs touch)
    stroke: float = 0.06  # stroke width of the stems and the first level
    taper: float = 0.74  # stroke width factor per level
    hub: float = 0.14  # radius of the solid hub
    disc: float = 1.05  # radius of the background disc
    reach_rim: bool = False  # True: the last legs run all the way to radius 1
    ink: str = "#FFF"  # colour of the lines and the hub
    disc_color: str = RED  # colour of the background disc
    top_color: str | None = None  # accent colour of the fractal on the top stem; None = ink


PRESETS: dict[str, FractalStyle] = {
    "F1": FractalStyle(),
    "F2": FractalStyle(stems=2, depth=5, stem_r=0.30, bar=0.33),
    "F3": FractalStyle(depth=5, disc=1.0, reach_rim=True, top_color="#F4B6C2"),
    # One level only, with thick lines: deeper levels blur into noise below ~64 px.
    "icon": FractalStyle(depth=1, stem_r=0.54, ratio=0.40, stroke=0.15, hub=0.24),
}


def _stroke_path(parts: list[str], color: str, width: float) -> str:
    return (
        f'<path d="{" ".join(parts)}" fill="none" stroke="{color}" stroke-width="{_f(width)}" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
    )


def wheel_elements(st: FractalStyle) -> str:
    """SVG elements of the wheel, centred at the origin."""
    sector = 360 / st.stems
    stems = [f"M0,0 L{_pt(0, -st.stem_r, j * sector)}" for j in range(st.stems)]
    body = [
        f'<circle r="{st.disc}" fill="{st.disc_color}"/>',
        _stroke_path(stems, st.ink, st.stroke),
    ]

    # (angle of the node, is it on the top stem)
    nodes = [(j * sector, j == 0) for j in range(st.stems)]
    for level in range(st.depth):
        r = 1 - (1 - st.stem_r) * st.ratio**level
        r_next = 1 - (1 - st.stem_r) * st.ratio ** (level + 1)
        if st.reach_rim and level == st.depth - 1:
            r_next = 1.0
        half = st.bar * sector
        plain: list[str] = []
        accent: list[str] = []
        children: list[tuple[float, bool]] = []
        for phi, top in nodes:
            out = accent if top and st.top_color else plain
            out.append(f"M{_pt(0, -r, phi - half)} A{_f(r)},{_f(r)} 0 0,1 {_pt(0, -r, phi + half)}")
            for leg in (phi - sector / 4, phi + sector / 4):
                out.append(f"M{_pt(0, -r, leg)} L{_pt(0, -r_next, leg)}")
                children.append((leg, top))
        width = st.stroke * st.taper**level
        if plain:
            body.append(_stroke_path(plain, st.ink, width))
        if accent:
            body.append(_stroke_path(accent, st.top_color or st.ink, width))
        nodes = children
        sector /= 2

    body.append(f'<circle r="{_f(st.hub)}" fill="{st.ink}"/>')
    return "".join(body)


def _svg(x: float, y: float, width: float, height: float, body: str, size: int) -> str:
    pixels = f' width="{round(size * width / height)}" height="{size}"' if size else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg"{pixels} '
        f'viewBox="{_f(x)} {_f(y)} {_f(width)} {_f(height)}">{body}</svg>\n'
    )


def mark_svg(st: FractalStyle, size: int = 1024) -> str:
    """Square SVG with the wheel only, `size` pixels high (0 = unspecified)."""
    return _svg(-VIEW, -VIEW, 2 * VIEW, 2 * VIEW, wheel_elements(st), size)


def word_path(font_path: Path, pi: str | None = None) -> tuple[str, float]:
    """Outline of "piast" with the left edge at x=0 and the x-height centred on y=0.

    Args:
        font_path: Font the letters are read from.
        pi: Key of `PI_OUTLINES`: that letter replaces "pi". None keeps "pi".

    Returns:
        The SVG path data and the width of the word.
    """
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.svgLib.path import parse_path
    from fontTools.ttLib import TTFont

    font = TTFont(font_path)
    glyphs, cmap = font.getGlyphSet(), font.getBestCmap()

    def bounds(char: str) -> tuple[float, float, float, float]:
        pen = BoundsPen(glyphs)
        glyphs[cmap[ord(char)]].draw(pen)
        return pen.bounds

    x_height = bounds("x")[3]
    scale = X_HEIGHT / x_height
    natural_gap = glyphs[cmap[ord("p")]].width - bounds("p")[2] + bounds("i")[0]
    tracking = LETTER_GAP * x_height - natural_gap

    pen = SVGPathPen(glyphs, ntos=_f)
    if pi is None:
        text = "piast"
        x = -bounds("p")[0]
    else:
        outline = PI_OUTLINES[pi]
        pi_bounds = BoundsPen(None)
        parse_path(outline, pi_bounds)
        left, _, pi_right, top = pi_bounds.bounds
        fit = X_HEIGHT / top
        parse_path(outline, TransformPen(pen, (fit, 0, 0, -fit, -left * fit, X_HEIGHT / 2)))
        text = "ast"
        x = (pi_right - left) * fit / scale + PI_GAP * x_height - bounds("a")[0]
    right = 0.0
    for char in text:
        glyph = glyphs[cmap[ord(char)]]
        glyph.draw(TransformPen(pen, (scale, 0, 0, -scale, x * scale, X_HEIGHT / 2)))
        right = (x + bounds(char)[2]) * scale
        x += glyph.width + tracking
    return pen.getCommands(), right


def logo_svg(
    st: FractalStyle, size: int = 1024, font_path: Path = FONT, pi: str | None = None
) -> str:
    """Horizontal lockup: wheel on the left, "piast" (or "πast", see `word_path`) on the right."""
    letters, letters_w = word_path(font_path, pi)
    word_x = st.disc + WORD_GAP
    body = (
        f"<title>piast</title>{wheel_elements(st)}"
        f'<path transform="translate({_f(word_x)} 0)" d="{letters}" fill="{RED}"/>'
    )
    width = VIEW + word_x + letters_w + (VIEW - st.disc)
    return _svg(-VIEW, -VIEW, width, 2 * VIEW, body, size)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("preset", choices=PRESETS)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--word", action="store_true", help='add the word "piast"')
    parser.add_argument(
        "--pi", choices=PI_OUTLINES, help='add the word "πast", with this shape of the π'
    )
    parser.add_argument("--size", type=int, default=1024, help="height in pixels, 0 = none")
    defaults = asdict(FractalStyle())
    for field in fields(FractalStyle):
        flag = "--" + field.name.replace("_", "-")
        default = defaults[field.name]
        if isinstance(default, bool):
            parser.add_argument(flag, action=argparse.BooleanOptionalAction, default=None)
        else:
            parser.add_argument(flag, type=str if default is None else type(default))
    args = vars(parser.parse_args())
    preset, output = PRESETS[args.pop("preset")], args.pop("output")
    word, pi, size = args.pop("word"), args.pop("pi"), args.pop("size")
    style = replace(preset, **{k: v for k, v in args.items() if v is not None})
    svg = logo_svg(style, size, pi=pi) if word or pi else mark_svg(style, size)
    output.write_text(svg, encoding="utf-8")
    print(f"written to {output.resolve()}")


if __name__ == "__main__":
    main()
