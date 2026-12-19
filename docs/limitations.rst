Known limitations
=================

Not yet fixed in version |release|:

- **Plausibility checks ignore date qualifiers.** ``BEF 1300``, ``AFT 1300``,
  ``ABT 1300`` and ``FROM 1300`` are all read as ``1300``, so
  ``check_plausibility`` can report a contradiction that is not in the data.
- **A one-sided family link is not reported.** If a family lists a child but the
  child does not point back, no check reports the mismatch.
- **Records cannot be deleted**, and a document cannot be built from nothing:
  ``add_individual`` and ``add_family`` work on a file you have read.
- **A letter and its combining accent may be split** when a long value is
  divided into ``CONC`` lines. Only text stored in decomposed form (``e`` followed
  by U+0301, rather than ``é``) is affected.
- **Anonymizing leaves marriage records alone.** See :ref:`privacy`.

The library is built for files of up to about 20,000 people. Everything is held
in memory.
