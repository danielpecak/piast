piast
=====

A Python library for reading, analysing and writing **GEDCOM 5.5.5** genealogy
files.

GEDCOM is the interchange format every genealogy program can export: Gramps,
Ancestry, MyHeritage, FamilySearch. ``piast`` turns a ``.ged`` file into typed
Python objects you can navigate, query, validate and write back, without
mangling the parts it does not understand.

.. doctest::

   >>> from piast import parse_file
   >>> doc = parse_file("piast-family.ged")
   >>> person = doc.get("@I1@")
   >>> person.name.value
   'Kazimierz III Wielki'
   >>> person.birth.date, person.birth.place
   ('30 APR 1310', 'Kowal')
   >>> [ancestor.name.value for ancestor in person.ancestors(generations=1)]
   ['Władysław I Łokietek', 'Jadwiga Bolesławówna']

It needs Python 3.10 or newer and nothing else: no runtime dependencies.

.. note::

   piast is in alpha (0.x). Until 1.0 a minor release may still change the API.
   :doc:`limitations` lists what is known to be missing or wrong.

Where to start
--------------

- New here? :doc:`quickstart` goes from installation to a saved file.
- Looking for how to do one thing? The guide has a page per task.
- Need an exact signature? :doc:`api/index` is generated from the source.

.. toctree::
   :hidden:

   quickstart

.. toctree::
   :caption: Guide
   :hidden:

   guide/records
   guide/editing
   guide/ancestors
   guide/relationships
   guide/subsets
   guide/versions
   guide/drawing
   guide/maps
   guide/checking
   guide/dates
   guide/names

.. toctree::
   :caption: Reference
   :hidden:

   api/index
   limitations
