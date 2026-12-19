Drawing family trees
====================

In the examples, ``doc`` is the :doc:`sample file </quickstart>`, already read with
``parse_file``.

.. code-block:: python

   from piast.analysis.extract import extract
   from piast.analysis.subset import direct_ancestors
   from piast.export import render, to_dot

   people = direct_ancestors(doc.get("@I1@"))
   render(to_dot(extract(doc, people)), "pedigree.svg")

.. image:: /_static/figures/pedigree.svg
   :alt: Pedigree of Kazimierz III Wielki: parents, two grandparents and two
         great-grandparents
   :width: 70%

The whole document is drawn, so select and extract first, as in
:doc:`subsets`. The file extension sets the format: SVG, PNG or PDF.

``to_dot`` only produces text. ``render`` passes it to the Graphviz program and
raises :exc:`~piast.export.render.GraphvizNotFound` if that is not installed.

Reading the picture
-------------------

- A box is a man, an ellipse a woman, an octagon somebody whose sex is not
  recorded.
- The small dot is a marriage. Because it is a point of its own, you can see
  which marriage a child comes from and who is a half-sibling.

Highlight a path
----------------

.. code-block:: python

   from piast.analysis.graph import FamilyGraph

   steps = FamilyGraph(doc).shortest_path(me, cousin)
   people = [me, *(step.person for step in steps)]
   families = [step.family for step in steps]
   render(
       to_dot(extract(doc, people), highlight=[*people, *families]),
       "how-we-are-related.svg",
   )

The picture in :doc:`relationships` was made this way.
