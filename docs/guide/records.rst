Reading files and records
=========================

In the examples, ``doc`` is the :doc:`sample file </quickstart>`, already read with
``parse_file``.

Two layers
----------

``piast`` keeps two views of the same file:

- **Typed records**: :class:`~piast.model.individual.Individual`, :class:`~piast.model.family.Family`,
  :class:`~piast.model.event.Event`, :class:`~piast.model.source.Source`, :class:`~piast.model.source.Repository`,
  :class:`~piast.model.media.Media` and :class:`~piast.model.note.Note`. This is what you normally use.
- **The generic tree**: every line of the file as a :class:`~piast.parser.node.GedcomNode`,
  vendor-specific tags included. Nothing is discarded on reading.

Accessors return objects, already resolved, so you never look up an identifier
by hand:

.. doctest::

   >>> kazimierz = doc.get("@I1@")
   >>> [source.title for source in kazimierz.birth.sources]
   ['Roczniki czyli kroniki sławnego Królestwa Polskiego']

What the file does not say is ``None`` or an empty list:

.. doctest::

   >>> aldona = doc.get("@I8@")
   >>> aldona.birth is None, aldona.notes
   (True, [])

Fields without an accessor
--------------------------

Each typed record has a ``raw_node``, its place in the generic tree. Use it to
read anything the typed layer does not cover:

.. doctest::

   >>> kazimierz.raw_node.child_by_tag("SEX").value
   'M'
   >>> kazimierz.raw_node.child_by_tag("_MILT") is None
   True

.. warning::

   ``raw_node`` is for reading. Changes go through the methods described in
   :doc:`editing`.

A node has both a ``value`` and a ``text``. GEDCOM writes a literal ``@`` as
``@@``; ``value`` is the spelling in the file and ``text`` is what it means. Typed
accessors always return the text.

Damaged files
-------------

Reading is strict by default: a file that breaks the line grammar raises an
error instead of being quietly patched. Two defects known from real MyHeritage
exports can be repaired on request:

.. code-block:: python

   doc = parse_file("myheritage.ged", lenient=True)

   for repair in doc.repairs:
       print(repair.line_number, repair.kind, repair.detail)

- A letter cut in half, because the exporter split a long value at a byte count.
- A line break written literally inside a value instead of as a ``CONT`` line.

Every repair is listed in ``doc.repairs`` with its line number in the original
file. Any other damage still raises. Saving the repaired document gives you a
file that reads strictly.

Writing
-------

.. doctest::

   >>> doc.save("out.ged")

Record order and structure are kept. Long and multi-line values are split into
``CONC`` and ``CONT`` lines within the limits of the specification.
