Dates
=====

A date in a record is the text from the file, for example ``"ABT 1211"``. Parse it
when you need its parts:

.. doctest::

   >>> from piast.util.dates import parse_date_value
   >>> date = parse_date_value("ABT 1211")
   >>> date.kind, date.modifier, date.date.year
   ('approximated', 'ABT', 1211)
   >>> span = parse_date_value("BET 1260 AND 1261")
   >>> span.date.year, span.date2.year
   (1260, 1261)

The whole GEDCOM date grammar is supported: approximate dates, ranges, periods,
free-text phrases, double years such as ``1750/51``, and the Julian, Hebrew and
French Republican calendars. Hebrew and French month names are kept as text and
not converted.

Parsing never raises an error. A part that cannot be read becomes ``None``, and
``raw`` always holds the original:

.. doctest::

   >>> parse_date_value("around Easter").raw
   'around Easter'

Show a date
-----------

.. doctest::

   >>> from piast.util.dates import format_date_value
   >>> format_date_value("30 APR 1310")
   '1310-04-30'
   >>> format_date_value("30 APR 1310", "{day}.{month:02d}.{year}")
   '30.04.1310'
   >>> format_date_value("ABT 1211")
   'ABT 1211'

A date that is not exact is shown as the file has it. If you would rather get
``None`` in that case, use :func:`~piast.util.dates.format_date`.
