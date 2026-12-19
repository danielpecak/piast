"""Facts that cannot all be true: the checks the spec has no opinion on.

``validate`` asks whether a file obeys GEDCOM 5.5.5. This asks whether it
obeys reality — a child born before their mother, a marriage after the
groom's death, someone recorded as their own great-grandfather. Both
kinds of file parse perfectly; only the second kind is wrong about the
family.

Every check here is deliberately **conservative about partial dates**,
because most genealogical dates are partial. Two events recorded as
"1935" might fall in either order, so nothing is reported; the same two
recorded to the day are settled, so a contradiction is. Qualified dates
are read the same way: "BEF 1300" has no beginning, "AFT 1300" no end, and
"ABT 1300" reaches ten years either way. The rule throughout is to report
only what the data makes certain — a plausibility report full of false
alarms is one nobody reads.

Adoption is respected too: an adoptive mother is not measured against
childbearing age, because none of these biological limits apply to her.
"""

from __future__ import annotations

import calendar
import math
from dataclasses import dataclass
from datetime import MAXYEAR, date

from piast.model.document import GedcomDocument
from piast.model.family import Family
from piast.model.individual import Individual
from piast.parser.node import GedcomNode
from piast.util.dates import GedcomDate, parse_date_value

_MIN_PARENT_AGE_YEARS = 12
"""Below this, a parent is certainly a recording error rather than a rarity."""

_MAX_MOTHER_AGE_YEARS = 55
"""Upper bound on childbearing age. Applied to mothers only — fatherhood
has no comparable limit, so flagging an old father would be noise."""

_GESTATION_DAYS = 280
"""How long before a birth the father must still have been alive."""

_MIN_SIBLING_GAP_DAYS = 270
"""Closer than this and two siblings cannot both be single births. A gap
of one day or less is read as twins rather than as an error."""

_APPROXIMATE_DAYS = 3652
"""Ten years: how far from the recorded date an ``ABT``, ``CAL`` or ``EST``
one may lie. The specification gives no number, so this is a judgement:
wide enough for an age guessed at a burial, narrow enough that a death
thirty years before the birth is still reported."""

_FIRST_GREGORIAN_YEAR = 1582
"""An unmarked date is Gregorian by the specification, but before this year
there was no Gregorian calendar for it to be in."""

_LONGEST_MONTHS = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
"""Days in each month, with February as in a leap year."""

_BIRTH_LINKS = ("birth",)
"""Only these ``PEDI`` links carry the biology these checks are about."""


@dataclass(frozen=True, slots=True)
class PlausibilityIssue:
    """One thing in the file that cannot be true as recorded.

    Separate from ``ValidationIssue`` on purpose: that one answers "does
    this file obey the specification", this one "does it obey reality",
    and a caller usually wants to act on them differently.

    Attributes:
        kind: A stable machine-readable label, e.g.
            ``"death_before_birth"``, for filtering and counting.
        message: Human-readable description, naming the records involved.
        xref_id: The record the issue is reported against — the *child*
            for a parent-age problem, since that is the record whose
            dates are most likely wrong.
        related_xref_id: The other record involved, where there is one.
    """

    kind: str
    message: str
    xref_id: str | None = None
    related_xref_id: str | None = None


@dataclass(frozen=True, slots=True)
class SourceCoverage:
    """How much of a tree rests on cited evidence.

    Attributes:
        sourced: Events carrying at least one ``SOUR`` citation.
        total: Events found at all.
        unsourced: ``(record xref, event tag)`` for each event without a
            citation, in document order.
    """

    sourced: int
    total: int
    unsourced: list[tuple[str, str]]

    @property
    def ratio(self) -> float | None:
        """The sourced fraction, or ``None`` when there are no events."""
        return self.sourced / self.total if self.total else None


def check_plausibility(document: GedcomDocument) -> list[PlausibilityIssue]:
    """Finds statements in ``document`` that contradict each other or reality.

    Covers: impossible and reversed dates; a death before its own birth;
    a child born before a parent, or to a parent too young, a mother too
    old, a mother already dead or a father dead too long before; siblings
    born closer together than a pregnancy allows; a marriage outside both
    spouses' lifetimes; a sex contradicting a ``HUSB``/``WIFE`` role;
    somebody who is their own ancestor; and people linked to nobody.

    Not covered, because ``piast.validation.validator.validate`` already
    reports them: dangling pointers, duplicate xrefs, and values outside
    the spec's closed vocabularies.

    Args:
        document: The parsed document to examine.

    Returns:
        Every issue found, grouped by check in a fixed order; empty for a
        file that says nothing impossible.
    """
    issues: list[PlausibilityIssue] = []
    issues.extend(_check_dates(document))
    issues.extend(_check_lifespans(document))
    issues.extend(_check_parents(document))
    issues.extend(_check_siblings(document))
    issues.extend(_check_marriages(document))
    issues.extend(_check_roles(document))
    issues.extend(_check_ancestor_cycles(document))
    issues.extend(_check_unconnected(document))
    return issues


def source_coverage(document: GedcomDocument) -> SourceCoverage:
    """Measures how many recorded events cite a source.

    A quality measure rather than an error report: an unsourced birth is
    not wrong, it is merely unevidenced. Counts events (``BIRT``,
    ``DEAT``, ``MARR``, ...) on individuals and families, and looks for
    ``SOUR`` **on the event itself** — a citation on the record says
    where the person came from, not which fact it supports.

    Args:
        document: The document to measure.

    Returns:
        The counts and the list of unsourced events.
    """
    sourced = 0
    unsourced: list[tuple[str, str]] = []
    for record in _records_carrying_events(document):
        for event in record.raw_node.children:
            if not _is_event(event):
                continue
            if event.child_by_tag("SOUR") is not None:
                sourced += 1
            else:
                unsourced.append((record.xref_id, event.tag))
    return SourceCoverage(sourced, sourced + len(unsourced), unsourced)


def _records_carrying_events(document: GedcomDocument) -> list[Individual | Family]:
    """Every record that can hold a dated event, individuals first."""
    return [*document.individuals, *document.families]


def _is_event(node: GedcomNode) -> bool:
    """Whether a record's sub-structure is an event rather than a detail.

    Judged by shape, not by a tag list: an event is a line carrying no
    value of its own but holding a ``DATE`` or a ``PLAC``. That covers
    the custom event tags exporters invent without needing to know them.
    """
    if node.value:
        return False
    return node.child_by_tag("DATE") is not None or node.child_by_tag("PLAC") is not None


@dataclass(frozen=True, slots=True)
class _Span:
    """The earliest and latest day an imprecisely recorded date could be.

    A date given as "1935" spans the whole year; one given to the day
    spans a single day; "BEF 1935" has no earliest day at all, which is
    minus infinity here. Comparing spans rather than points is what keeps
    every check here free of false alarms: two events are only out of
    order when even their most forgiving readings say so.
    """

    earliest: float
    latest: float

    def certainly_before(self, other: _Span) -> bool:
        """Whether this date must fall before ``other``, on any reading."""
        return self.latest < other.earliest

    def at_least_days_before(self, other: _Span, days: int) -> bool:
        """Whether this date must precede ``other`` by more than ``days``."""
        return other.earliest - self.latest > days

    def min_years_to(self, other: _Span) -> float:
        """The smallest gap in years that the two dates could span."""
        return (other.earliest - self.latest) / 365.2425

    def max_years_to(self, other: _Span) -> float:
        """The largest gap in years that the two dates could span."""
        return (other.latest - self.earliest) / 365.2425


def _span_of(raw: str | None) -> _Span | None:
    """The range of days a ``DATE`` value could mean, if it means one at all.

    ``BEF`` and ``AFT`` include the date they name. "BEF 1935" is what
    people write for someone a 1935 document already calls dead, so a
    death later in 1935 does not contradict it.

    Args:
        raw: A ``DATE`` line's value.

    Returns:
        The span, or ``None`` for a missing, unparseable or impossible
        date — the last of these being reported separately, not silently
        turned into a plausible one. A range with one such end is open on
        that side.
    """
    if raw is None:
        return None
    value = parse_date_value(raw)
    first = _bounds(value.date)
    second = _bounds(value.date2)
    if first and second:
        return _Span(min(first.earliest, second.earliest), max(first.latest, second.latest))
    if second:
        return _Span(-math.inf, second.latest)
    if first is None:
        return None
    if value.modifier in ("BEF", "TO"):
        return _Span(-math.inf, first.latest)
    if value.modifier in ("AFT", "BET", "FROM"):
        return _Span(first.earliest, math.inf)
    if value.kind == "approximated":
        return _Span(first.earliest - _APPROXIMATE_DAYS, first.latest + _APPROXIMATE_DAYS)
    return first


def _bounds(point: GedcomDate | None) -> _Span | None:
    """One parsed date as a span, or ``None`` if it cannot be placed in time.

    Only Gregorian dates of the common era can be: converting the others
    is out of scope, and comparing them unconverted would be a guess.
    """
    if point is None or point.bce or point.calendar != "GREGORIAN" or _is_impossible(point):
        return None
    years = _years(point)
    if point.month is None:  # then a day, if any, belongs to an unreadable month
        return _Span(_ordinal(min(years), 1, 1), _ordinal(max(years), 12, 31))
    return _Span(
        _ordinal(min(years), point.month, point.day or 1),
        _ordinal(max(years), point.month, point.day or 31),
    )


def _ordinal(year: int, month: int, day: int) -> int:
    """The day's number, taking a day past the end of the month as its last."""
    year = min(year, MAXYEAR)
    return date(year, month, min(day, calendar.monthrange(year, month)[1])).toordinal()


def _years(point: GedcomDate) -> list[int]:
    """The years a date may be in: both of them for a dual one like 1750/51."""
    return [year for year in (point.year, point.dual_style_year) if year is not None]


def _is_impossible(point: GedcomDate) -> bool:
    """Whether a date names a day its own calendar does not have.

    Hebrew and French Republican dates are never called impossible, since
    nothing here knows how long their months are.
    """
    if point.calendar not in ("GREGORIAN", "JULIAN"):
        return False
    if point.year == 0:  # 1 BC was followed by AD 1
        return True
    if point.day is None:
        return False
    if not 1 <= point.day <= (_LONGEST_MONTHS[point.month - 1] if point.month else 31):
        return True
    if (point.month, point.day) != (2, 29) or point.bce:
        return False
    years = _years(point)
    if point.calendar == "JULIAN" or min(years) < _FIRST_GREGORIAN_YEAR:
        return all(year % 4 for year in years)
    return not any(calendar.isleap(year) for year in years)


def _check_dates(document: GedcomDocument) -> list[PlausibilityIssue]:
    """Dates that name a day no calendar has, or run backwards."""
    issues: list[PlausibilityIssue] = []
    for record in _records_carrying_events(document):
        for node in _walk(record.raw_node):
            if node.tag != "DATE" or node.text is None:
                continue
            value = parse_date_value(node.text)
            for point in (value.date, value.date2):
                if point is not None and _is_impossible(point):
                    issues.append(
                        PlausibilityIssue(
                            "impossible_date",
                            f"{node.text!r} is not a date any calendar has",
                            record.xref_id,
                        )
                    )
            first, second = _bounds(value.date), _bounds(value.date2)
            if first and second and second.certainly_before(first):
                issues.append(
                    PlausibilityIssue(
                        "reversed_date_range",
                        f"{node.text!r} ends before it begins",
                        record.xref_id,
                    )
                )
    return issues


def _check_lifespans(document: GedcomDocument) -> list[PlausibilityIssue]:
    """Deaths recorded before the birth they follow."""
    issues: list[PlausibilityIssue] = []
    for person in document.individuals:
        birth, death = _birth_span(person), _death_span(person)
        if birth and death and death.certainly_before(birth):
            issues.append(
                PlausibilityIssue(
                    "death_before_birth",
                    f"{person.xref_id} died before being born",
                    person.xref_id,
                )
            )
    return issues


def _check_parents(document: GedcomDocument) -> list[PlausibilityIssue]:
    """Ages, orders and overlaps between a child and their birth parents."""
    issues: list[PlausibilityIssue] = []
    for child in document.individuals:
        child_birth = _birth_span(child)
        if child_birth is None:
            continue
        for family in child.families_as_child:
            if not _is_birth_link(child, family):
                continue
            for parent, is_mother in ((family.husband, False), (family.wife, True)):
                if parent is None:
                    continue
                issues.extend(_check_one_parent(child, child_birth, parent, is_mother))
    return issues


def _check_one_parent(
    child: Individual, child_birth: _Span, parent: Individual, is_mother: bool
) -> list[PlausibilityIssue]:
    """Every age and ordering check for one child and one of their parents."""
    issues: list[PlausibilityIssue] = []
    parent_birth = _birth_span(parent)
    if parent_birth is not None:
        if child_birth.certainly_before(parent_birth):
            issues.append(
                PlausibilityIssue(
                    "child_born_before_parent",
                    f"{child.xref_id} was born before their parent {parent.xref_id}",
                    child.xref_id,
                    parent.xref_id,
                )
            )
        elif parent_birth.max_years_to(child_birth) < _MIN_PARENT_AGE_YEARS:
            issues.append(
                PlausibilityIssue(
                    "parent_too_young",
                    f"{parent.xref_id} was under {_MIN_PARENT_AGE_YEARS} "
                    f"when {child.xref_id} was born",
                    child.xref_id,
                    parent.xref_id,
                )
            )
        elif is_mother and parent_birth.min_years_to(child_birth) > _MAX_MOTHER_AGE_YEARS:
            issues.append(
                PlausibilityIssue(
                    "mother_too_old",
                    f"{parent.xref_id} was over {_MAX_MOTHER_AGE_YEARS} "
                    f"when {child.xref_id} was born",
                    child.xref_id,
                    parent.xref_id,
                )
            )

    parent_death = _death_span(parent)
    if parent_death is not None:
        if is_mother and parent_death.certainly_before(child_birth):
            issues.append(
                PlausibilityIssue(
                    "mother_died_before_birth",
                    f"{parent.xref_id} died before giving birth to {child.xref_id}",
                    child.xref_id,
                    parent.xref_id,
                )
            )
        elif not is_mother and parent_death.at_least_days_before(child_birth, _GESTATION_DAYS):
            issues.append(
                PlausibilityIssue(
                    "father_died_before_conception",
                    f"{parent.xref_id} died more than nine months before "
                    f"{child.xref_id} was born",
                    child.xref_id,
                    parent.xref_id,
                )
            )
    return issues


def _check_siblings(document: GedcomDocument) -> list[PlausibilityIssue]:
    """Births too close together to be separate pregnancies.

    Only compares dates given to the day: two siblings both recorded as
    "1930" may be eleven months apart, and guessing otherwise would flag
    half of every parish file.
    """
    issues: list[PlausibilityIssue] = []
    for family in document.families:
        births = [
            (child, span)
            for child in family.children
            if _is_birth_link(child, family)
            for span in [_birth_span(child)]
            if span is not None and span.earliest == span.latest
        ]
        for index, (first, first_span) in enumerate(births):
            for second, second_span in births[index + 1 :]:
                gap = abs(first_span.earliest - second_span.earliest)
                if 1 < gap < _MIN_SIBLING_GAP_DAYS:
                    issues.append(
                        PlausibilityIssue(
                            "siblings_born_too_close",
                            f"{first.xref_id} and {second.xref_id} were born "
                            f"{gap} days apart, too close for separate births",
                            first.xref_id,
                            second.xref_id,
                        )
                    )
    return issues


def _check_marriages(document: GedcomDocument) -> list[PlausibilityIssue]:
    """Marriages falling outside a spouse's lifetime."""
    issues: list[PlausibilityIssue] = []
    for family in document.families:
        marriage = _event_span(family.raw_node, "MARR")
        if marriage is None:
            continue
        for spouse in (family.husband, family.wife):
            if spouse is None:
                continue
            death = _death_span(spouse)
            if death is not None and death.certainly_before(marriage):
                issues.append(
                    PlausibilityIssue(
                        "marriage_after_death",
                        f"{family.xref_id} records a marriage after {spouse.xref_id} died",
                        family.xref_id,
                        spouse.xref_id,
                    )
                )
            birth = _birth_span(spouse)
            if birth is not None and marriage.certainly_before(birth):
                issues.append(
                    PlausibilityIssue(
                        "marriage_before_birth",
                        f"{family.xref_id} records a marriage before {spouse.xref_id} was born",
                        family.xref_id,
                        spouse.xref_id,
                    )
                )
    return issues


def _check_roles(document: GedcomDocument) -> list[PlausibilityIssue]:
    """A recorded sex contradicting the ``HUSB``/``WIFE`` role held."""
    issues: list[PlausibilityIssue] = []
    for family in document.families:
        for spouse, expected, role in (
            (family.husband, "M", "HUSB"),
            (family.wife, "F", "WIFE"),
        ):
            if spouse is None or spouse.sex is None:
                continue
            if spouse.sex.upper() != expected:
                issues.append(
                    PlausibilityIssue(
                        "sex_does_not_match_role",
                        f"{spouse.xref_id} is recorded as {spouse.sex!r} "
                        f"but stands as {role} in {family.xref_id}",
                        spouse.xref_id,
                        family.xref_id,
                    )
                )
    return issues


def _check_ancestor_cycles(document: GedcomDocument) -> list[PlausibilityIssue]:
    """People who are among their own ancestors.

    ``Individual.ancestors()`` cannot answer this — its visited-set
    excludes the starting person by construction, which is exactly what
    stops it looping — so the parent graph is searched here directly, in
    one depth-first pass that marks every node on a cycle.
    """
    parents = {
        person.xref_id: [
            parent.xref_id
            for family in person.families_as_child
            for parent in (family.husband, family.wife)
            if parent is not None
        ]
        for person in document.individuals
    }

    colour: dict[str, int] = {}  # 0 = being explored, 1 = finished
    on_cycle: set[str] = set()
    for start in parents:
        if start in colour:
            continue
        stack: list[tuple[str, bool]] = [(start, False)]
        path: list[str] = []
        while stack:
            node, leaving = stack.pop()
            if leaving:
                colour[node] = 1
                path.pop()
                continue
            if colour.get(node) == 1:
                continue
            if colour.get(node) == 0:
                # Met a node still on the current path: everything from
                # it onwards is inside a cycle.
                on_cycle.update(path[path.index(node) :])
                continue
            colour[node] = 0
            path.append(node)
            stack.append((node, True))
            for parent in parents.get(node, ()):
                stack.append((parent, False))

    return [
        PlausibilityIssue(
            "ancestor_cycle",
            f"{xref_id} is recorded as their own ancestor",
            xref_id,
        )
        for xref_id in document._xref_map  # noqa: SLF001 - document order
        if xref_id in on_cycle
    ]


def _check_unconnected(document: GedcomDocument) -> list[PlausibilityIssue]:
    """People with no family link of any kind."""
    return [
        PlausibilityIssue(
            "unconnected_person",
            f"{person.xref_id} belongs to no family",
            person.xref_id,
        )
        for person in document.individuals
        if not person.families_as_child and not person.families_as_spouse
    ]


def _is_birth_link(child: Individual, family: Family) -> bool:
    """Whether ``child``'s link to ``family`` is a biological one."""
    linkage = child.pedigree(family)
    return linkage is not None and linkage.casefold() in _BIRTH_LINKS


def _birth_span(person: Individual) -> _Span | None:
    """When this person could have been born."""
    return _event_span(person.raw_node, "BIRT")


def _death_span(person: Individual) -> _Span | None:
    """When this person could have died."""
    return _event_span(person.raw_node, "DEAT")


def _event_span(record: GedcomNode, tag: str) -> _Span | None:
    """The span of an event's ``DATE``, or ``None`` if it has none."""
    event = record.child_by_tag(tag)
    if event is None:
        return None
    date_node = event.child_by_tag("DATE")
    return _span_of(date_node.text) if date_node is not None else None


def _walk(node: GedcomNode) -> list[GedcomNode]:
    """Every node below ``node``, at any depth."""
    found: list[GedcomNode] = []
    stack = list(node.children)
    while stack:
        current = stack.pop()
        found.append(current)
        stack.extend(current.children)
    return found
