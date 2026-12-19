Ancestors and descendants
=========================

In the examples, ``doc`` is the :doc:`sample file </quickstart>`, already read with
``parse_file``.

Walk the tree
-------------

.. doctest::

   >>> kazimierz = doc.get("@I1@")
   >>> [person.name.value for person in kazimierz.ancestors(generations=2)]
   ['Władysław I Łokietek', 'Jadwiga Bolesławówna', 'Kazimierz I', 'Eufrozyna']
   >>> [person.name.value for person in kazimierz.descendants()]
   ['Elżbieta Kazimierzówna', 'Kunegunda Kazimierzówna', 'Anna Kazimierzówna']

The closest generation comes first. Somebody reachable by two routes, which is
normal where cousins married, is returned once. A file in which someone is
recorded as their own ancestor does not cause an endless loop.

To follow blood lines only and skip adoptive and foster parents:

.. doctest::

   >>> len(kazimierz.ancestors(pedigree={"birth"}))
   6

Number a pedigree
-----------------

Ahnentafel (Sosa-Stradonitz) numbering gives the starting person number 1, and
the parents of number *k* the numbers *2k* and *2k + 1*:

.. doctest::

   >>> from piast.analysis.numbering import ahnentafel
   >>> for number, ancestor in ahnentafel(kazimierz).items():
   ...     print(number, ancestor.name.value)
   1 Kazimierz III Wielki
   2 Władysław I Łokietek
   3 Jadwiga Bolesławówna
   4 Kazimierz I
   5 Eufrozyna
   8 Konrad I
   9 Agafia Światosławówna

Numbers 6 and 7 are missing because Jadwiga's parents are not in the file. The
gaps in the numbering are the gaps in the research.

Only direct ancestors have a number. An ancestor reachable by two routes has
two, and the table lists both.

How complete is it?
-------------------

.. doctest::

   >>> from piast.analysis.completeness import pedigree_completeness
   >>> for row in pedigree_completeness(kazimierz):
   ...     share = f"{row.ratio:.0%}"
   ...     print(f"{row.generation}: {row.known} of {row.possible} ({share})")
   0: 1 of 1 (100%)
   1: 2 of 2 (100%)
   2: 2 of 4 (50%)
   3: 2 of 8 (25%)

*Completeness* says how far the research has got. *Collapse* answers a different
question: how many of the ancestors found are the same people twice.

.. doctest::

   >>> from piast.analysis.completeness import pedigree_collapse
   >>> pedigree_collapse(kazimierz).index
   0.0
