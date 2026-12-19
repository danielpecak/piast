Quickstart
==========

Install
-------

.. code-block:: bash

   pip install piast-gedcom

The package is ``piast-gedcom`` on PyPI and ``piast`` in code: ``import piast``.

Drawing family trees also needs the `Graphviz <https://graphviz.org>`_ program
(``apt install graphviz`` or ``brew install graphviz``). Everything else,
maps included, works without it.

The sample file
---------------

The examples in this documentation use a small file with 17 people: Kazimierz
III Wielki, king of Poland, and his closest family. Download
:download:`piast-family.ged <sample/piast-family.ged>` to follow along, or use
an export from your own genealogy program.

Read a file
-----------

.. doctest::

   >>> from piast import parse_file
   >>> doc = parse_file("piast-family.ged")
   >>> len(doc.individuals), len(doc.families)
   (17, 6)

Every record has an identifier, written ``@I1@`` in the file. ``doc.get()``
finds a record by it:

.. doctest::

   >>> kazimierz = doc.get("@I1@")
   >>> kazimierz.summary()
   'Kazimierz III Wielki [@I1@, b. 1310-04-30]'

If you know the name but not the identifier, search for it. The result is
always a set, because a name identifies nobody:

.. doctest::

   >>> from piast.analysis.search import find_by_name
   >>> for person in find_by_name(doc, "Kazimierz"):
   ...     print(person.summary())
   Kazimierz III Wielki [@I1@, b. 1310-04-30]
   Kazimierz I [@I4@, b. ABT 1211]

Move around
-----------

.. doctest::

   >>> for family in kazimierz.families_as_spouse:
   ...     print(family.wife.name.value)
   ...     for child in family.children:
   ...         print("-", child.name.value)
   Aldona Anna Giedyminówna
   - Elżbieta Kazimierzówna
   - Kunegunda Kazimierzówna
   Jadwiga Żagańska
   - Anna Kazimierzówna

Change something and save
-------------------------

.. doctest::

   >>> doc.get("@I8@").set_death_date("26 MAY 1339")
   >>> doc.save("corrected.ged")
   >>> parse_file("corrected.ged").get("@I8@").death.date
   '26 MAY 1339'

Nothing else in the file changes.
