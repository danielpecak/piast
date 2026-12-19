Matching names
==============

In the examples, ``doc`` is the :doc:`sample file </quickstart>`, already read with
``parse_file``.

Search a document
-----------------

.. doctest::

   >>> from piast.analysis.search import find_by_name
   >>> [person.name.value for person in find_by_name(doc, "wladyslaw lokietek")]
   ['Władysław I Łokietek']

Case, Polish letters and words in between do not matter, but the order of words
does. Married names that MyHeritage and other programs store in ``_MARNM`` are
searched too.

Compare two names
-----------------

The same person is spelled several ways across parish records. The functions in
``piast.matching`` each handle one kind of difference, so you can combine the
ones your records need. They take plain strings and know nothing about GEDCOM.

**Left-out names**

.. doctest::

   >>> from piast.matching.tokens import is_name_subset
   >>> is_name_subset("Judyta Salicka", "Judyta Maria /Salicka/")
   True

**The same sound, spelled differently.** Daitch–Mokotoff codes are designed for
Central and Eastern European surnames. Two names match if they share a code:

.. doctest::

   >>> from piast.matching.phonetic import daitch_mokotoff
   >>> daitch_mokotoff("Salicka") & daitch_mokotoff("Salitzka")
   {'484500'}

**Typing and reading errors.** The result runs from 0 to 1:

.. doctest::

   >>> from piast.matching.similarity import jaro_winkler
   >>> round(jaro_winkler("Salicka", "Salitzka"), 2)
   0.92

**Polish surnames and Latin given names**

.. doctest::

   >>> from piast.matching.normalize import (
   ...     normalize_latin_given_name, normalize_surname_gender)
   >>> normalize_surname_gender("Śląska")
   'Śląski'
   >>> normalize_latin_given_name("Ioannes")
   'Jan'
