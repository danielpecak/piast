How two people are related
==========================

In the examples, ``doc`` is the :doc:`sample file </quickstart>`, already read with
``parse_file``.

Name the relationship
---------------------

.. doctest::

   >>> from piast.naming import describe
   >>> kazimierz, leszek = doc.get("@I1@"), doc.get("@I14@")
   >>> describe(kazimierz, leszek)
   'uncle'
   >>> describe(kazimierz, leszek, language="pl")
   'stryj'

The answer says what the second person is to the first. Polish is more specific
than English here: *stryj* is a father's brother, *wuj* a mother's. Where the
file does not say which, the Polish answer is descriptive instead of a guess.

People connected only by marriage have no such name, and the result is ``None``:

.. doctest::

   >>> describe(kazimierz, doc.get("@I13@")) is None
   True

Find the connection
-------------------

:class:`~piast.analysis.graph.FamilyGraph` is built once and then answers any
number of questions:

.. doctest::

   >>> from piast.analysis.graph import FamilyGraph
   >>> graph = FamilyGraph(doc)
   >>> elzbieta = doc.get("@I9@")
   >>> for step in graph.shortest_path(elzbieta, leszek):
   ...     print(step.relation, step.person.name.value)
   parent Kazimierz III Wielki
   parent Władysław I Łokietek
   parent Kazimierz I
   child Leszek Czarny

.. image:: /_static/figures/relationship.svg
   :alt: The family tree with the path from Elżbieta Kazimierzówna to Leszek
         Czarny highlighted

``blood_only=True`` restricts the search to blood relatives. If there may be
more than one connection:

- ``graph.k_shortest_paths(a, b, 5)`` lists different routes, which may overlap;
- ``graph.edge_disjoint_paths(a, b)`` counts the independent ones. A hundred
  routes through a single marriage are still one connection.

Shared ancestors
----------------

.. doctest::

   >>> from piast.analysis.kinship import most_recent_common_ancestors
   >>> siemowit = doc.get("@I17@")
   >>> shared = most_recent_common_ancestors(kazimierz, siemowit)
   >>> [person.name.value for person in shared]
   ['Konrad I', 'Agafia Światosławówna']

The result is a set, because it is usually a couple.

How closely
-----------

.. doctest::

   >>> from piast.analysis.kinship import relationship_coefficient
   >>> kunegunda, anna = doc.get("@I10@"), doc.get("@I12@")
   >>> relationship_coefficient(elzbieta, kunegunda)
   0.5
   >>> relationship_coefficient(elzbieta, anna)
   0.25

Elżbieta and Anna had different mothers, so they share half as much as full
sisters. ``describe`` calls both pairs sisters; the coefficient is what tells
half-siblings apart.

Every route between two people is counted, not only the shortest, and only
birth links count unless you pass ``pedigree=None``.
``inbreeding_coefficient(person)`` measures the same for one person's parents.
