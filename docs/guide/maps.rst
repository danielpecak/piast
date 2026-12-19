Maps
====

In the examples, ``doc`` is the :doc:`sample file </quickstart>`, already read with
``parse_file``.

A map needs coordinates, and GEDCOM files rarely have them. You keep them in a
*gazetteer*, a CSV file with one line per place:

.. literalinclude:: /sample/places.csv
   :language: text

Draw a map
----------

.. doctest::

   >>> from piast.analysis.places import event_places, group_by_place
   >>> from piast.export import to_svg
   >>> from piast.geo.gazetteer import Gazetteer
   >>> gazetteer = Gazetteer.load("places.csv")
   >>> groups = group_by_place(event_places(doc), gazetteer)
   >>> [(group.place, group.tag, group.count) for group in groups][:2]
   [('Kraków', 'DEAT', 2), ('Budapeszt', 'DEAT', 1)]
   >>> with open("map.svg", "w", encoding="utf-8") as file:
   ...     _ = file.write(to_svg(groups))

.. image:: /_static/figures/map.svg
   :alt: Map of births, marriages and deaths, with arrows from birthplace to
         place of death

The area of a circle is the number of events. The arrows in this picture join a
birthplace to a place of death; add them with
``routes=group_migrations(migrations(doc), gazetteer)``.

No Graphviz is needed. :func:`~piast.export.geojson.to_geojson` takes the same
groups and writes a file for QGIS or a web map.

Find missing places
-------------------

A place without coordinates is left off the map, so check what is missing. The
most frequent names come first:

.. doctest::

   >>> gazetteer = Gazetteer()
   >>> gazetteer.add("Kraków", 50.0647, 19.945)
   >>> gazetteer.missing(event.place for event in event_places(doc))[:2]
   [('Budapeszt', 1), ('Inowrocław', 1)]

You can fill in the rest by hand or with :func:`piast.geo.geocode.geocode`, which
asks OpenStreetMap.

.. warning::

   ``geocode`` sends place names to an outside server, and a list of villages can
   identify a family. Nothing else in ``piast`` uses the network except
   :func:`piast.geo.basemap.fetch`, which downloads map outlines.

Outlines
--------

Without an outline the map has a grid and a scale bar. To draw coastlines and
borders, download a public-domain file once and pass its text in:

.. code-block:: python

   from piast.geo.basemap import fetch

   outline = fetch("countries.geojson").read_text(encoding="utf-8")
   to_svg(groups, basemap=outline)

The default outline is coarse. For a map of one region, pass ``scale="50m"`` or
``scale="10m"`` to ``fetch``.

The borders are **today's**. They help you find a place, but they are not the
borders your ancestors lived within.
