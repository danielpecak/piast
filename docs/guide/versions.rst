Comparing and merging files
===========================

In the examples, ``doc`` is the :doc:`sample file </quickstart>`, already read with
``parse_file``.

What changed
------------

.. doctest::

   >>> from piast.analysis.diff import diff_documents
   >>> newer = parse_file("piast-family.ged")
   >>> newer.get("@I9@").set_birth_date("1326")
   >>> changes = diff_documents(doc, newer)
   >>> for record in changes.modified:
   ...     for change in record.changes:
   ...         print(record.xref_id, change.path, change.old, "->", change.new)
   @I9@ BIRT.DATE ABT 1326 -> 1326
   >>> len(changes.added), len(changes.removed)
   (0, 0)

Records are paired by identifier, the only one a GEDCOM file has. If a program
renumbers people on export, the two files cannot be compared this way.

The order of lines is ignored, since exporters shuffle it freely.

Put a branch back
-----------------

``merge_documents`` is the reverse of :func:`~piast.analysis.extract.extract`: cut
out a branch, work on it, write it back.

.. doctest::

   >>> from piast.analysis.merge import merge_documents
   >>> merged = merge_documents(doc, newer, mode="hard")
   >>> merged.get("@I9@").birth.date
   '1326'

The mode decides how much the incoming file is trusted:

``"soft"`` (default)
   Adds what is missing and never overwrites or removes. The worst result is a
   visible duplicate.

``"hard"``
   Replaces every record the incoming file contains. Fields it does not have are
   deleted from those records.

.. warning::

   A file made by ``extract`` has lost its links to the people left out. Merging
   it back with ``"hard"`` deletes those links from the full file too. Use
   ``"soft"`` unless you have checked the result with ``diff_documents``.

Neither input is changed; the result is a new document.
