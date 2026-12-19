#!/usr/bin/env python3
"""Generate the piast logo (wheel mark + wordmark) as plain SVG. Stdlib only.

Everything is built from circles, lines and arcs, so every detail is a
parameter in MarkStyle / WordStyle below.

Usage:
    python make_logo.py [outdir] [--mark classic|sym|sym-top|sym-pi]

Writes piast-logo.svg (lockup), piast-mark.svg and piast-favicon.svg.
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass, replace
from pathlib import Path

RED = "#DC143C"
DARK_RED = "#8A0B24"


@dataclass(frozen=True)
class MarkStyle:
    """Wheel geometry, in units where the rim centerline radius is 1."""

    stroke: float = 0.10  # uniform stroke width (rim, spokes, legs)
    hub: float = 0.21  # radius of the solid hub
    pi_count: int = 1  # pi forks on the axes: 1 = top, 2 = top/bottom, 4 = all four
    spokes_between: int = 6  # forked spokes between neighbouring pi forks
    fork_at: float = 0.60  # radius where a spoke forks into two branches
    fork_deg: float = 13.0  # half-angle of the fork, measured at the branch tips
    branch_end: float = 0.86  # radius of branch tips; 1.0 = branches touch the rim
    forks: bool = True  # False -> plain straight spokes (favicon)
    leg_dx: float = 0.30  # distance of each pi leg from the vertical axis
    leg_bend: float = 0.50  # height where a leg turns diagonally into the hub
    pi_stem: float = 0.0  # > 0: legs join a single stem of this length instead of the hub
    pi_bar: float | None = None  # y of a straight pi bar (e.g. 0.80); None = rim is the bar
    pi_overhang: float | None = None  # bar sticks out this far past the legs; None = rim to rim
    pi_color: str | None = None  # accent colour of the pi (legs, stem, bar); None = RED
    pi_stroke: float | None = None  # accent stroke width of the pi; None = stroke
    pi_accent_top_only: bool = False  # accent only the top pi
    pi_accent_y: bool = True  # False: the Y joining the legs to the hub stays RED


@dataclass(frozen=True)
class WordStyle:
    """Monoline geometric letters, in units where the x-height is 1."""

    stroke: float = 0.16
    gap: float = 0.15  # space between letter boxes
    descender: float = 0.38
    s_width: float = 0.66
    s_terminal_deg: float = 32.0  # where the s terminals are cut
    t_top: float = 1.30
    t_width: float = 0.52
    t_stem: float = 0.20  # stem position from the left of the crossbar
    t_hook: float = 0.22  # radius of the bottom hook


def _f(v: float) -> str:
    """Format a coordinate compactly."""
    return f"{v:.4f}".rstrip("0").rstrip(".")


def _pt(x: float, y: float, deg: float = 0.0) -> str:
    """Point (x, y) rotated clockwise by deg around the origin, as 'x,y'."""
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return f"{_f(x * c - y * s)},{_f(x * s + y * c)}"


def mark_elements(st: MarkStyle) -> str:
    """SVG elements of the wheel, centred at the origin, rim radius 1."""
    paths: list[str] = []
    span = 360 / st.pi_count  # angle between neighbouring pi forks

    # Forked spokes, spread with equal gaps between the pi forks.
    leg_phi = math.degrees(math.asin(st.leg_dx))
    gap = (span - 2 * leg_phi) / (st.spokes_between + 1)
    for j in range(st.pi_count):
        for k in range(1, st.spokes_between + 1):
            phi = j * span + leg_phi + k * gap
            if st.forks:
                f = _pt(0, -st.fork_at, phi)
                a = _pt(0, -st.branch_end, phi - st.fork_deg)
                b = _pt(0, -st.branch_end, phi + st.fork_deg)
                paths.append(f"M0,0 L{f} M{a} L{f} L{b}")
            else:
                paths.append(f"M0,0 L{_pt(0, -1, phi)}")

    # Pi forks: two parallel legs; the bar is either the rim itself or a chord.
    accent: list[str] = []  # pi parts drawn in pi_color / pi_stroke
    rim_bars: list[str] = []  # accented rim arcs acting as the pi bar
    red_y: list[str] = []  # Y of accented forks kept RED, drawn over the accent
    has_accent = st.pi_color is not None or st.pi_stroke is not None
    pi_w = st.pi_stroke or st.stroke
    top = st.pi_bar if st.pi_bar is not None else math.sqrt(1 - st.leg_dx**2)
    for j in range(st.pi_count):
        rot = j * span
        accented = has_accent and (j == 0 or not st.pi_accent_top_only)
        out = accent if accented else paths
        y_out = red_y if accented and not st.pi_accent_y else out
        for side in (1, -1):
            x = side * st.leg_dx
            if st.leg_dx < st.hub and not st.pi_stem:  # leg drops straight into the hub
                out.append(f"M{_pt(x, -top, rot)} L{_pt(x, 0, rot)}")
                continue
            # leg bends into the hub (or stem), forming one more fork
            leg = f"M{_pt(x, -top, rot)} L{_pt(x, -st.leg_bend, rot)}"
            diag = f"L{_pt(0, -st.pi_stem, rot)}"
            if y_out is out:
                out.append(f"{leg} {diag}")
            else:
                out.append(leg)
                y_out.append(f"M{_pt(x, -st.leg_bend, rot)} {diag}")
        if st.pi_stem:
            y_out.append(f"M0,0 L{_pt(0, -st.pi_stem, rot)}")
        if st.pi_bar is not None:
            hx = (
                st.leg_dx + st.pi_overhang
                if st.pi_overhang is not None
                else math.sqrt(1 - st.pi_bar**2)
            )
            out.append(f"M{_pt(-hx, -st.pi_bar, rot)} L{_pt(hx, -st.pi_bar, rot)}")
        elif accented:  # recolour the rim between the legs, flush with their outer edges
            half = leg_phi + math.degrees(pi_w / 2)
            rim_bars.append(
                f"M{_pt(0, -1, rot - half)} A1,1 0 0,1 {_pt(0, -1, rot + half)}"
            )

    svg = (
        f'<g fill="none" stroke="{RED}" stroke-width="{_f(st.stroke)}" '
        'stroke-linecap="round" stroke-linejoin="round">'
        f'<circle r="1"/><path d="{" ".join(paths)}"/></g>'
    )
    if accent:
        svg += (
            f'<g fill="none" stroke="{st.pi_color or RED}" stroke-width="{_f(pi_w)}" '
            'stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="{" ".join(accent)}"/>'
            + (f'<path d="{" ".join(rim_bars)}" stroke-linecap="butt"/>' if rim_bars else "")
            + "</g>"
        )
    if red_y:
        svg += (
            f'<path d="{" ".join(red_y)}" fill="none" stroke="{RED}" '
            f'stroke-width="{_f(st.stroke)}" stroke-linecap="round" stroke-linejoin="round"/>'
        )
    return svg + f'<circle r="{_f(st.hub)}" fill="{RED}"/>'


def _ring(cx: float, cy: float, r: float) -> str:
    return (
        f"M{_f(cx - r)},{_f(cy)} a{_f(r)},{_f(r)} 0 1,0 {_f(2 * r)},0 "
        f"a{_f(r)},{_f(r)} 0 1,0 {_f(-2 * r)},0"
    )


def word_elements(ws: WordStyle) -> tuple[str, float]:
    """SVG elements of 'piast' with baseline y=0 and x-height 1.

    Returns:
        The elements and the total width of the word.
    """
    w = ws.stroke
    r = (1 - w) / 2  # bowl centreline radius
    d: list[str] = []
    x = 0.0

    # p
    d += [f"M{_f(x + w / 2)},-1 V{_f(ws.descender)}", _ring(x + w / 2 + r, -0.5, r)]
    x += 1 + ws.gap

    # i (dot added separately as a filled circle)
    i_x = x + w / 2
    d.append(f"M{_f(i_x)},-1 V0")
    x += w + ws.gap

    # a (single storey)
    d += [_ring(x + w / 2 + r, -0.5, r), f"M{_f(x + w / 2 + 2 * r)},-1 V0"]
    x += 1 + ws.gap

    # s: two stacked elliptical arcs meeting at mid-height
    rx, ry = (ws.s_width - w) / 2, (1 - w) / 4
    cx, yu, yl = x + ws.s_width / 2, -1 + w / 2 + ry, -w / 2 - ry
    t = math.radians(ws.s_terminal_deg)
    sx0, sy0 = cx + rx * math.cos(t), yu - ry * math.sin(t)
    sx1, sy1 = cx - rx * math.cos(t), yl + ry * math.sin(t)
    d.append(
        f"M{_f(sx0)},{_f(sy0)} A{_f(rx)},{_f(ry)} 0 1,0 {_f(cx)},-0.5 "
        f"A{_f(rx)},{_f(ry)} 0 1,1 {_f(sx1)},{_f(sy1)}"
    )
    x += ws.s_width + ws.gap

    # t
    st_x, h = x + ws.t_stem, ws.t_hook
    d.append(f"M{_f(x)},{_f(-1 + w / 2)} H{_f(x + ws.t_width)}")
    d.append(
        f"M{_f(st_x)},{_f(-ws.t_top)} V{_f(-w / 2 - h)} "
        f"A{_f(h)},{_f(h)} 0 0,0 {_f(st_x + h)},{_f(-w / 2)} H{_f(x + ws.t_width)}"
    )
    x += ws.t_width

    dot_r = w * 0.62
    elements = (
        f'<path d="{" ".join(d)}" fill="none" stroke="{RED}" stroke-width="{_f(w)}"/>'
        f'<circle cx="{_f(i_x)}" cy="{_f(-1 - 0.22 - dot_r)}" r="{_f(dot_r)}" fill="{RED}"/>'
    )
    return elements, x


def _svg(width: float, height: float, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_f(width)} {_f(height)}">'
        f"<title>piast</title>{body}</svg>\n"
    )


def logo_svg(mark: MarkStyle, word: WordStyle, radius: float = 200) -> str:
    """Horizontal lockup: wheel on the left, wordmark on the right."""
    outer = radius * (1 + mark.stroke / 2)
    margin = 0.25 * outer
    x_height = 0.72 * outer
    gap = 0.34 * outer
    word, word_w = word_elements(word)
    width = 2 * margin + 2 * outer + gap + word_w * x_height
    height = 2 * margin + 2 * outer
    cx = cy = margin + outer
    body = (
        f'<g transform="translate({_f(cx)} {_f(cy)}) scale({_f(radius)})">'
        f"{mark_elements(mark)}</g>"
        f'<g transform="translate({_f(cx + outer + gap)} {_f(cy + x_height / 2)}) '
        f'scale({_f(x_height)})">{word}</g>'
    )
    return _svg(width, height, body)


def mark_svg(mark: MarkStyle, pad: float = 0.0) -> str:
    """Square SVG with the wheel only (transparent background)."""
    half = 1 + mark.stroke / 2 + pad
    return _svg(
        100, 100,
        f'<g transform="translate(50 50) scale({_f(50 / half)})">{mark_elements(mark)}</g>',
    )


_CLASSIC = MarkStyle()
_SYM = MarkStyle(
    pi_count=4, spokes_between=1, branch_end=1.0,
    leg_dx=0.24, leg_bend=0.58, pi_stem=0.36, fork_at=0.58, fork_deg=12,
)
# sym with real pi bars (overhanging the legs) in a darker red.
_SYM_PI = replace(
    _SYM, leg_dx=0.22, leg_bend=0.52, pi_stem=0.34,
    pi_bar=0.80, pi_overhang=0.09, pi_color=DARK_RED,
)
# name -> (mark, favicon); favicons are simplified so they survive 16x16.
PRESETS: dict[str, tuple[MarkStyle, MarkStyle]] = {
    "classic": (
        _CLASSIC,
        replace(_CLASSIC, forks=False, spokes_between=4, stroke=0.17, hub=0.27, leg_dx=0.33),
    ),
    "sym": (
        _SYM,
        replace(_SYM, spokes_between=0, stroke=0.17, hub=0.26, leg_dx=0.32, leg_bend=0.62,
                pi_stem=0.38),
    ),
    "sym-top": (  # sym with only the top pi (rim bar + legs) in DARK_RED
        replace(_SYM, pi_color=DARK_RED, pi_accent_top_only=True, pi_accent_y=False),
        replace(_SYM, spokes_between=0, stroke=0.17, hub=0.26, leg_dx=0.32, leg_bend=0.62,
                pi_stem=0.38, pi_color=DARK_RED, pi_accent_top_only=True, pi_accent_y=False),
    ),
    "sym-pi": (
        _SYM_PI,
        replace(_SYM_PI, spokes_between=0, stroke=0.17, hub=0.26, leg_dx=0.26, leg_bend=0.55,
                pi_stem=0.36, pi_bar=0.74, pi_overhang=0.12),
    ),
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("outdir", nargs="?", default=".", type=Path)
    parser.add_argument("--mark", choices=PRESETS, default="classic")
    args = parser.parse_args()
    out: Path = args.outdir
    out.mkdir(parents=True, exist_ok=True)
    mark, favicon = PRESETS[args.mark]
    word = WordStyle()

    (out / "piast-logo.svg").write_text(logo_svg(mark, word))
    (out / "piast-mark.svg").write_text(mark_svg(mark))
    (out / "piast-favicon.svg").write_text(mark_svg(favicon))
    print(f"written to {out.resolve()}")


if __name__ == "__main__":
    main()
