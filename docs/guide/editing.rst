Editing
=======

In the examples, ``doc`` is the :doc:`sample file </quickstart>`, already read with
``parse_file``.

Add people and families
-----------------------

.. doctest::

   >>> stefan = doc.add_individual()
   >>> stefan.xref_id
   '@I18@'
   >>> stefan.set_name(given="Stefan", surname="Mieszkowic")
   >>> stefan.set_sex("M")
   >>> stefan.set_birth_date("ABT 1150")
   >>> stefan.set_birth_place("Poznań")
   >>> stefan.name.value
   'Stefan /Mieszkowic/'

``set_name`` takes the parts of a name rather than a finished
``"Stefan /Mieszkowic/"``, because GEDCOM 5.5.5 requires the ``NAME`` line and its
``GIVN`` and ``SURN`` pieces to agree.

.. doctest::

   >>> family = doc.add_family(husband=stefan)
   >>> child = doc.add_individual()
   >>> child.set_name(given="Judyta")
   >>> family.add_child(child, pedigree="adopted")
   >>> family.set_marriage_date("1175")
   >>> child.pedigree(family)
   'adopted'

Links are always written on both sides, on the family and on the person, so the
file never holds a link that only one of them knows about.

Change or remove a value
------------------------

A setter changes the line its getter reads. If the file repeats a tag, that is
the first one. ``None`` removes the value:

.. doctest::

   >>> kazimierz = doc.get("@I1@")
   >>> kazimierz.set_death_place("Kraków, Wawel")
   >>> kazimierz.death.place
   'Kraków, Wawel'
   >>> kazimierz.set_death_place(None)
   >>> kazimierz.death.place is None
   True

Changing a value also removes the lines that described the old one. Coordinates
stored under a place, for example, would otherwise end up on the new place.

What changes in the file
------------------------

Editing one field changes one line of the saved file. Nothing is reordered, and
a new line joins the lines of its own kind. :doc:`versions` shows how to list
the changes.

There are setters for names, sex, births, deaths, marriages and family links.
Other fields can be read but not written; see :doc:`/limitations`.
