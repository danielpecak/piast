Known limitations
=================

Not yet fixed in version |release|:

- **Only Gregorian dates are compared.** ``check_plausibility`` says nothing about
  the order of events whose dates are marked as Julian, Hebrew or French
  Republican, or lie before our era.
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
