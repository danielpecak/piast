"""GEDCOM 5.5.5 DATE_VALUE parsing: modifiers, ranges, periods, calendar escapes.

No file data can make this module raise: a fragment that doesn't match
the ``<DATE>``/``<DATE_VALUE>`` grammar simply comes back as ``None``
(for ``parse_date``) or with the relevant field left ``None`` (for
``parse_date_value``) — real GEDCOM exports routinely contain date
phrases and outright garbage, and the original string is always kept on
``DateValue.raw`` so a caller can fall back to it.

``format_date`` is the one function here that goes the other way —
``GedcomDate`` back to display text — for callers who want something
other than the raw GEDCOM string kept on ``Event.date``. It is also the
one that can raise, and only ever on its ``fmt`` argument: a broken
format template is a bug in the calling code, not untrusted input, and
silencing it would just hide the bug.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

_MONTHS = {
    "JAN": 1,
    "FEB": 2,
    "MAR": 3,
    "APR": 4,
    "MAY": 5,
    "JUN": 6,
    "JUL": 7,
    "AUG": 8,
    "SEP": 9,
    "OCT": 10,
    "NOV": 11,
    "DEC": 12,
}
"""Gregorian/Julian month abbreviations. GEDCOM's Hebrew (MONTH_HEBR) and
French Republican (MONTH_FREN) calendars use an entirely different
vocabulary that this module does not translate to a month number — see
``GedcomDate.month``.
"""

_CALENDAR_ESCAPES = {
    "@#DGREGORIAN@": "GREGORIAN",
    "@#DJULIAN@": "JULIAN",
    "@#DHEBREW@": "HEBREW",
    "@#DFRENCH R@": "FRENCH_R",
    "@#DUNKNOWN@": "UNKNOWN",
}

_BCE_TOKENS = {"BCE", "BC", "B.C."}


APPROXIMATE_YEARS = 10
"""How far from the recorded year an ``ABT``, ``CAL`` or ``EST`` date may lie.

The specification gives no number, so this is a judgement: wide enough for
an age guessed at a burial, narrow enough that a death thirty years before
the birth still contradicts it. Parsing does not use it; the checks in
``piast.validation.plausibility`` and ``piast.analysis.privacy`` do.
"""


@dataclass(frozen=True, slots=True)
class GedcomDate:
    """A single point in time (one ``<DATE>`` in the GEDCOM date grammar).

    Attributes:
        year: The year, or ``None`` if nothing recognizable as a year was
            found.
        month: ``1``-``12`` if ``month_name`` is a recognized Gregorian/
            Julian abbreviation; ``None`` otherwise — including when the
            calendar is Hebrew or French Republican, whose month names
            this module preserves verbatim but does not translate.
        day: Day of month, or ``None`` if not given.
        month_name: The month token exactly as written (e.g. ``"MAR"``,
            ``"TSH"``, ``"VEND"``), or ``None`` if no month was given.
        calendar: One of ``"GREGORIAN"``, ``"JULIAN"``, ``"HEBREW"``,
            ``"FRENCH_R"``, ``"UNKNOWN"`` — from a leading ``@#D...@``
            escape, defaulting to ``"GREGORIAN"`` when none is present.
        bce: Whether the year carries a ``"BC"``/``"BCE"``/``"B.C."``
            qualifier.
        dual_style_year: The alternate ("New Style") year of a dual-dated
            year such as ``"1750/51"`` (-> ``1751``), or ``None``
            otherwise.
    """

    year: int | None
    month: int | None
    day: int | None
    month_name: str | None
    calendar: str
    bce: bool = False
    dual_style_year: int | None = None


@dataclass(frozen=True, slots=True)
class DateValue:
    """A fully parsed GEDCOM ``<DATE_VALUE>`` — the value of a ``DATE`` line.

    Attributes:
        kind: Which ``DATE_VALUE`` alternative this is: ``"date"`` (a
            plain ``<DATE>``), ``"approximated"`` (``ABT``/``CAL``/
            ``EST``), ``"range"`` (``BEF``/``AFT``/``BET``...``AND``),
            ``"period"`` (``FROM``/``TO``), ``"phrase"`` (parenthesized
            free text, no recognizable date), or ``"interpreted"``
            (``INT <DATE> (<phrase>)``).
        modifier: The specific token driving ``kind`` — one of ``"ABT"``/
            ``"CAL"``/``"EST"`` for ``"approximated"``; ``"BEF"``/
            ``"AFT"``/``"BET"`` for ``"range"``; ``"FROM"``/``"TO"`` for
            ``"period"`` (when ``modifier`` is ``"FROM"`` and ``date2``
            is set, this is a ``FROM ... TO ...`` period); ``"INT"`` for
            ``"interpreted"``; ``None`` for ``"date"``/``"phrase"``.
        date: The (only, or first) date, or ``None`` if absent/unparsed.
        date2: The second date of a ``BET ... AND`` range or a
            ``FROM ... TO`` period, or ``None``.
        phrase: The parenthesized text, for ``"phrase"``/``"interpreted"``.
        raw: The original, unparsed value — always preserved so a caller
            can fall back to it.
    """

    kind: Literal["date", "approximated", "range", "period", "phrase", "interpreted"]
    modifier: str | None
    date: GedcomDate | None
    date2: GedcomDate | None
    phrase: str | None
    raw: str


def parse_date(raw: str) -> GedcomDate | None:
    """Parses a single ``<DATE>``: an optional calendar escape plus day/month/year.

    Args:
        raw: The date text, e.g. ``"15 MAR 1900"`` or
            ``"@#DJULIAN@ 1750/51"``.

    Returns:
        The parsed date, or ``None`` if ``raw`` doesn't match any of the
        ``<DATE_GREG>``/``<DATE_JULN>``/``<DATE_HEBR>``/``<DATE_FREN>``
        token shapes (day-month-year, month-year, or year-alone) — this
        includes a bare day+month with no year, which GEDCOM 5.5.5
        explicitly defines as a date phrase, not a valid date.
    """
    text = raw.strip()
    if not text:
        return None

    calendar = "GREGORIAN"
    for escape, name in _CALENDAR_ESCAPES.items():
        if text == escape:
            return None
        if text.startswith(escape + " "):
            calendar = name
            text = text[len(escape) + 1 :]
            break

    tokens = text.split()
    if not tokens:
        return None

    bce = False
    if tokens[-1].upper() in _BCE_TOKENS:
        bce = True
        tokens = tokens[:-1]
    if not tokens or len(tokens) > 3:
        return None

    day: int | None = None
    month: int | None = None
    month_name: str | None = None

    if len(tokens) == 1:
        year_token = tokens[0]
    elif len(tokens) == 2:
        month_name = tokens[0].upper()
        month = _MONTHS.get(month_name)
        year_token = tokens[1]
    else:
        if not tokens[0].isdigit():
            return None
        day = int(tokens[0])
        month_name = tokens[1].upper()
        month = _MONTHS.get(month_name)
        year_token = tokens[2]

    year, dual_style_year = _parse_year(year_token)
    if year is None:
        return None

    return GedcomDate(
        year=year,
        month=month,
        day=day,
        month_name=month_name,
        calendar=calendar,
        bce=bce,
        dual_style_year=dual_style_year,
    )


def format_date(
    date: GedcomDate | None, fmt: str = "{year:04d}-{month:02d}-{day:02d}"
) -> str | None:
    """Renders a parsed ``GedcomDate`` as text — ``parse_date``'s counterpart.

    Deliberately narrow, in the same spirit as the rest of this module:
    only a complete day-month-year date can be reformatted without
    guessing or silently dropping information, so anything less specific
    yields ``None`` rather than a best-effort guess. That includes a bare
    year or year-month (common in genealogical data — "died 1900" with no
    exact day), and every Hebrew or French Republican date, since
    ``GedcomDate.month`` is never populated for those calendars (their
    month names are kept verbatim, not translated to a number — see
    ``GedcomDate``). A caller wanting those cases handled has the parsed
    fields (``date.year``, ``date.month_name``, ...) or ``DateValue.raw``
    to fall back to, the same escape hatch ``parse_date``/
    ``parse_date_value`` themselves leave open.

    ``date.bce`` and ``date.calendar`` are not reflected in the output —
    a BCE year is formatted as its bare number — since there is no single
    convention for either (a leading ``"-"`` vs. a ``"BCE"`` suffix; how
    to label a non-Gregorian calendar) for this function to pick on the
    caller's behalf.

    Errors raised by ``str.format`` are deliberately not caught: unlike the
    date text itself, ``fmt`` comes from the caller's own code, so a broken
    one is a bug to surface, not data to tolerate.

    Args:
        date: A parsed date, or ``None`` (accepted so a caller can chain
            straight from ``parse_date(raw)`` or ``parse_date_value(raw)
            .date`` without a separate ``None`` check).
        fmt: A ``str.format`` template with ``year``/``month``/``day``
            keys, e.g. the default ISO-like ``"{year:04d}-{month:02d}-
            {day:02d}"`` or ``"{day:02d}.{month:02d}.{year:04d}"`` for
            ``DD.MM.YYYY``.

    Returns:
        The formatted date, or ``None`` if ``date`` is ``None`` or does
        not have a year, a month, and a day all at once.

    Raises:
        KeyError: If ``fmt`` references a key other than ``year``,
            ``month`` or ``day``.
        ValueError: If ``fmt`` is not a valid format string, or applies a
            format code that makes no sense for an integer.
    """
    if date is None or date.year is None or date.month is None or date.day is None:
        return None
    return fmt.format(year=date.year, month=date.month, day=date.day)


def format_date_value(
    raw: str | None, fmt: str = "{year:04d}-{month:02d}-{day:02d}", *, missing: str = ""
) -> str:
    """Renders a raw ``DATE`` line value as text fit to print.

    The display counterpart of ``format_date``, for the common case of
    having an ``Event.date`` string in hand and needing something to put
    on a line of output. Where ``format_date`` refuses to guess and
    answers ``None``, this one always answers text, degrading in three
    steps: the formatted date; failing that the value exactly as the
    file wrote it (so ``"ABT 1943"`` stays ``"ABT 1943"`` rather than
    losing the qualifier, and a bare ``"1868"`` stays ``"1868"``);
    failing that ``missing``.

    Args:
        raw: The value of a ``DATE`` line, or ``None`` when there is no
            date at all.
        fmt: A ``str.format`` template with ``year``/``month``/``day``
            keys, as in ``format_date``.
        missing: What to return when ``raw`` is ``None``. Empty by
            default, so a caller who wants "unknown" says so.

    Returns:
        Text, never ``None``.

    Raises:
        KeyError: If ``fmt`` references an unknown key.
        ValueError: If ``fmt`` is not a valid format string. Both only
            ever come from a broken template — see ``format_date``.
    """
    if raw is None:
        return missing
    return format_date(parse_date_value(raw).date, fmt) or raw


def _parse_year(token: str) -> tuple[int | None, int | None]:
    """Parses a YEAR or DUAL_STYLE_YEAR token.

    Returns:
        ``(year, dual_style_year)`` — ``dual_style_year`` is set only for
        a ``"YYYY/YY"`` token whose suffix agrees with the year.
        ``(None, None)`` if ``token`` isn't a valid 1-4 digit year
        (optionally with a 2-digit dual-style suffix).

        GEDCOM 5.5.5's ``<YEAR>`` primitive is formally ``{Size=3:4}``,
        but the spec's own annotations call the "years must be padded to
        3 digits" demand obsolete, and short years occur for real in
        French Republican dates (e.g. ``"VEND 5"``) — so a 1-2 digit
        year is accepted here rather than rejected.

        Syntax and semantics are separated deliberately. A suffix of the
        wrong *shape* (``"1750/5"``, ``"1750/abc"``) means the token
        isn't a dual-style year at all, so nothing is returned. A
        well-formed suffix that *contradicts* the year (``"1750/99"`` —
        it must be the last two digits of ``year + 1``) leaves the year
        intact and drops only the alternate year: the year is still good
        data, and inventing a ``dual_style_year`` the file never stated
        would be worse than omitting it.
    """
    year_part, sep, suffix = token.partition("/")
    if not (year_part.isdigit() and 1 <= len(year_part) <= 4):
        return None, None
    year = int(year_part)
    if not sep:
        return year, None
    if len(suffix) != 2 or not suffix.isdigit():
        return None, None
    if (year + 1) % 100 != int(suffix):
        return year, None
    return year, year + 1


def _after_keyword(text: str, keyword: str) -> str | None:
    """The remainder of ``text`` after a leading ``keyword``, or ``None``.

    Matching ignores case: GEDCOM writes these keywords in upper case, but
    a lower-case one would otherwise be swallowed as a month name
    (``"abt 1900"`` parsing as a plain date with ``month_name="ABT"``),
    which looks like a successful parse while being wrong. No month
    abbreviation collides with any modifier keyword, so accepting either
    case costs nothing.
    """
    prefix = keyword + " "
    return text[len(prefix) :] if text[: len(prefix)].upper() == prefix else None


def _split_on_keyword(text: str, keyword: str) -> tuple[str, str] | None:
    """Splits ``text`` around a standalone ``keyword`` token.

    Splitting on the token rather than on the substring ``" AND "`` is
    what keeps a truncated range readable: in ``"1900 AND"`` the trailing
    keyword is its own token, so the ``1900`` survives instead of being
    handed to ``parse_date`` glued to a word it can't parse (which used
    to discard the year entirely).

    Returns:
        ``(before, after)`` with the keyword removed — either side may be
        empty — or ``None`` if the keyword doesn't appear as a token.
    """
    tokens = text.split()
    for index, token in enumerate(tokens):
        if token.upper() == keyword:
            return " ".join(tokens[:index]), " ".join(tokens[index + 1 :])
    return None


def parse_date_value(raw: str) -> DateValue:
    """Parses a full GEDCOM ``<DATE_VALUE>`` (the value of a ``DATE`` line).

    Modifier keywords (``ABT``, ``BET``, ``FROM``, ``INT``, ...) are
    matched case-insensitively and reported in the spec's upper-case form.

    Args:
        raw: The full date-line value, e.g. ``"BET 1904 AND 1915"``.

    Returns:
        The parsed value. Always succeeds — a modifier that doesn't
        precede a recognizable ``<DATE>`` still yields that ``kind``/
        ``modifier`` with ``date``/``date2`` left ``None``, and text
        matching no recognized form at all falls back to ``kind="date"``
        with ``date=None``. A range/period missing one endpoint keeps the
        endpoint it does have. ``raw`` always holds the original string.
    """
    text = raw.strip()

    rest = _after_keyword(text, "INT")
    if rest is not None:
        open_paren = rest.find("(")
        if open_paren != -1 and rest.endswith(")"):
            return DateValue(
                "interpreted",
                "INT",
                parse_date(rest[:open_paren]),
                None,
                rest[open_paren + 1 : -1],
                raw,
            )

    if text.startswith("(") and text.endswith(")"):
        return DateValue("phrase", None, None, None, text[1:-1], raw)

    for modifier in ("ABT", "CAL", "EST"):
        rest = _after_keyword(text, modifier)
        if rest is not None:
            return DateValue("approximated", modifier, parse_date(rest), None, None, raw)

    for modifier in ("BEF", "AFT"):
        rest = _after_keyword(text, modifier)
        if rest is not None:
            return DateValue("range", modifier, parse_date(rest), None, None, raw)

    rest = _after_keyword(text, "BET")
    if rest is not None:
        split = _split_on_keyword(rest, "AND")
        if split is not None:
            first, second = split
            return DateValue("range", "BET", parse_date(first), parse_date(second), None, raw)
        return DateValue("range", "BET", parse_date(rest), None, None, raw)

    rest = _after_keyword(text, "FROM")
    if rest is not None:
        split = _split_on_keyword(rest, "TO")
        if split is not None:
            first, second = split
            return DateValue("period", "FROM", parse_date(first), parse_date(second), None, raw)
        return DateValue("period", "FROM", parse_date(rest), None, None, raw)

    rest = _after_keyword(text, "TO")
    if rest is not None:
        return DateValue("period", "TO", parse_date(rest), None, None, raw)

    return DateValue("date", None, parse_date(text), None, None, raw)
