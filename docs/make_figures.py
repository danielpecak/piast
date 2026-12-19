"""Draw the pictures used in the guide. Run by hand; the SVGs are committed.

    python docs/make_figures.py

Needs Graphviz. The map takes its coastline from
``examples/basemap_110m.geojson`` when that file is there (it is downloaded
by ``piast.geo.basemap.fetch``, never by this script) and is drawn without
an outline otherwise.
"""

from __future__ import annotations

import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent
sys.path.insert(0, str(DOCS.parent))

from piast import parse_file  # noqa: E402
from piast.analysis.extract import extract  # noqa: E402
from piast.analysis.graph import FamilyGraph  # noqa: E402
from piast.analysis.places import (  # noqa: E402
    event_places,
    group_by_place,
    group_migrations,
    migrations,
)
from piast.analysis.subset import direct_ancestors  # noqa: E402
from piast.export import render, to_dot, to_svg  # noqa: E402
from piast.geo.gazetteer import Gazetteer  # noqa: E402

FIGURES = DOCS / "_static" / "figures"
BASEMAP = DOCS.parent / "examples" / "basemap_110m.geojson"


def main() -> None:
    doc = parse_file(DOCS / "sample" / "piast-family.ged")
    kazimierz, elzbieta, leszek = doc.get("@I1@"), doc.get("@I9@"), doc.get("@I14@")

    render(to_dot(extract(doc, direct_ancestors(kazimierz))), FIGURES / "pedigree.svg")

    steps = FamilyGraph(doc).shortest_path(elzbieta, leszek)
    path = [elzbieta, *(step.person for step in steps), *(step.family for step in steps)]
    render(to_dot(doc, highlight=path), FIGURES / "relationship.svg")

    gazetteer = Gazetteer.load(DOCS / "sample" / "places.csv")
    svg = to_svg(
        group_by_place(event_places(doc), gazetteer),
        routes=group_migrations(migrations(doc), gazetteer),
        basemap=BASEMAP.read_text(encoding="utf-8") if BASEMAP.exists() else None,
        height=640,
        title="Births, marriages and deaths",
        legend_names={"BIRT": "birth", "MARR": "marriage", "DEAT": "death"},
    )
    (FIGURES / "map.svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
