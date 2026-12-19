Cutting a file down
===================

In the examples, ``doc`` is the :doc:`sample file </quickstart>`, already read with
``parse_file``.

Choose people, then extract
---------------------------

Cutting a file takes two steps. First select the people:

.. doctest::

   >>> from piast.analysis.subset import direct_ancestors, hourglass
   >>> kazimierz = doc.get("@I1@")
   >>> len(direct_ancestors(kazimierz)), len(hourglass(kazimierz))
   (7, 10)

``hourglass`` is everyone above and below a person. Selections are sets, so they
combine: ``a | b``, ``a & b``, ``a - b``.

Then turn the selection into a document of its own:

.. doctest::

   >>> from piast.analysis.extract import extract
   >>> ancestors = extract(doc, direct_ancestors(kazimierz))
   >>> len(ancestors.individuals), len(ancestors.families)
   (7, 3)
   >>> ancestors.save("ancestors.ged")

The result keeps every family that still links two of the selected people, and
the notes, sources and media they use. Pointers to anything left behind are
removed. The original document is not changed.

Split a tree into branches
--------------------------

``connected_components`` finds the separate islands in a file. Leave somebody
out and it shows what falls apart without them:

.. doctest::

   >>> from piast.analysis.components import connected_components
   >>> len(connected_components(doc))
   1
   >>> lokietek = doc.get("@I2@")
   >>> branches = connected_components(doc, exclude_individuals=[lokietek])
   >>> [len(branch) for branch in branches]
   [9, 7]

``cut_individuals`` lists everyone whose removal splits the file:

.. doctest::

   >>> from piast.analysis.cuts import cut_individuals
   >>> [person.name.value for person in cut_individuals(doc)]
   ['Kazimierz III Wielki', 'Władysław I Łokietek', 'Kazimierz I']

.. _privacy:

Hide living people
------------------

Before you publish a file, remove the details of everyone who may be alive:

.. code-block:: python

   from piast.analysis.privacy import anonymize_living

   public = extract(doc, hourglass(me))
   anonymize_living(public, born_after=1930)
   public.save("public.ged")

.. warning::

   ``anonymize_living`` changes the document you give it. Run it on an extracted
   copy, as above, or save the result under a new name.

Links between people, sex and adoption status stay. Names, dates, places, notes,
sources and unknown tags go. Marriage records are **not** touched, so the date
and place of a living couple's wedding remain in the file.

An uncertain birth is read as the latest year it allows: ``BET 1900 AND 1960``
counts as 1960, and ``ABT 1925`` as 1935. Someone with no recorded death and no
usable birth year, or only an open one such as ``AFT 1900``, counts as living,
because that is the safe reading of missing evidence. In a medieval file this is
visibly overcautious:

.. doctest::

   >>> from piast.analysis.privacy import living_individuals
   >>> living = living_individuals(doc, born_after=1930)
   >>> [person.name.value for person in living]
   ['Aldona Anna Giedyminówna', 'Jadwiga Żagańska', 'Konstancja']
   >>> len(living_individuals(
   ...     doc, born_after=1930, unknown_birth_is_living=False))
   0
