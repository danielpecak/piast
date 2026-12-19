Checking a file
===============

In the examples, ``doc`` is the :doc:`sample file </quickstart>`, already read with
``parse_file``.

Two separate checks answer two questions.

Does it follow the specification?
---------------------------------

.. doctest::

   >>> from piast.validation.validator import validate
   >>> validate(doc)
   []

``validate`` looks at the header, duplicate identifiers, pointers to records that
do not exist or have the wrong type, tags that are missing or repeated, and
values outside the permitted set. Each issue has a ``severity``, an ``xref_id``
and a ``message``.

Most programs still export GEDCOM 5.5.1, so one complaint about the version in
the header is normal.

Can it be true?
---------------

A file can follow every rule and still say something impossible:

.. doctest::

   >>> from piast.validation.plausibility import check_plausibility
   >>> doc.get("@I1@").set_death_date("5 NOV 1270")
   >>> for issue in check_plausibility(doc):
   ...     print(issue.kind, issue.xref_id)
   death_before_birth @I1@
   father_died_before_conception @I9@
   father_died_before_conception @I10@
   father_died_before_conception @I12@
   marriage_after_death @F4@
   marriage_after_death @F5@

One wrong digit in a year shows up in every event it contradicts. The first issue
usually points at the cause.

It finds, among others, a death before a birth, parents too young or too old,
children born too close together, marriages outside somebody's lifetime, and
people linked to nobody.

Incomplete dates are read generously. Two events dated ``1935`` could have
happened in either order, so nothing is reported. ``BEF 1300`` has no beginning
and ``AFT 1300`` no end, though both include 1300 itself. ``ABT``, ``CAL`` and
``EST`` mean ten years either way. Adoptive parents are not held to biological
age limits.

What has no source?
-------------------

.. doctest::

   >>> from piast.validation.plausibility import source_coverage
   >>> coverage = source_coverage(parse_file("piast-family.ged"))
   >>> print(coverage.sourced, "of", coverage.total, "events have a source")
   1 of 34 events have a source
   >>> coverage.unsourced[0]
   ('@I1@', 'DEAT')
