"""Coordinates for place names, independent of GEDCOM.

Built the way ``piast.matching`` is: nothing in here imports the parser or
the model, and every function can be exercised without a single ``.ged``
file. The knowledge that a GEDCOM writes coordinates as ``N52.4064``
lives in ``piast.analysis.places``, on the other side of that line.

Three modules, three jobs:

- ``gazetteer`` — a place name to a latitude/longitude, loaded from and
  saved to a plain CSV file meant to be committed alongside a tree.
- ``geocode`` — filling such a file in from an online service. Opt-in,
  explicitly called, never reached from drawing code.
- ``projection`` — latitude/longitude to flat x/y for a drawing.
- ``basemap`` — fetching a public-domain outline to draw underneath.
  Opt-in in the same way ``geocode`` is, and for the same reason.
"""
