"""Turning a document into something other programs can draw or read.

**The tree**, as a graph of people and marriages — two steps, kept apart
because only the second one needs anything installed:

- ``piast.export.dot.to_dot`` — a ``GedcomDocument`` as Graphviz DOT
  text. Pure, deterministic, no dependencies.
- ``piast.export.render.render`` — that text as SVG/PNG/PDF, by piping
  it through the Graphviz binary.

**The map**, as where those people's events happened — the same split,
except that here nothing external is needed for the picture either,
because a map projection is a dozen lines:

- ``piast.export.geojson.to_geojson`` — points and migration lines that
  QGIS, geojson.io, GitHub and Leaflet all read.
- ``piast.export.svgmap.to_svg`` — the same thing as a self-contained
  picture, over an outline the caller supplies.

What to draw is chosen upstream, in ``piast.analysis``. For the tree:
pick a set of people (``direct_ancestors``, ``hourglass``, the people
along a ``FamilyGraph.shortest_path``), turn it into a document with
``extract``, and hand that over::

    from piast.analysis.extract import extract
    from piast.analysis.subset import direct_ancestors
    from piast.export import render, to_dot

    pedigree = extract(document, direct_ancestors(proband, 4))
    render(to_dot(pedigree), "pedigree.svg")

For the map, the upstream step is ``piast.analysis.places`` plus a
gazetteer, since a GEDCOM rarely carries coordinates of its own::

    from piast.analysis.places import event_places, group_by_place
    from piast.export import to_svg
    from piast.geo.gazetteer import Gazetteer

    places = group_by_place(event_places(document), Gazetteer.load("places.csv"))
    Path("map.svg").write_text(to_svg(places), encoding="utf-8")
"""

from __future__ import annotations

from piast.export.dot import to_dot
from piast.export.geojson import to_geojson
from piast.export.render import ENGINES, FORMATS, GraphvizError, GraphvizNotFound, render
from piast.export.svgmap import to_svg

__all__ = [
    "ENGINES",
    "FORMATS",
    "GraphvizError",
    "GraphvizNotFound",
    "render",
    "to_dot",
    "to_geojson",
    "to_svg",
]
