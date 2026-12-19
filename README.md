# piast

A Python library for reading, analysing, and writing **GEDCOM 5.5.5** genealogy
files.

GEDCOM is the interchange format every genealogy program can export — Gramps,
Ancestry, MyHeritage, FamilySearch. `piast` turns a `.ged` file into typed
Python objects you can navigate (`person.ancestors()`), query, validate, and
write back out without mangling the parts it doesn't understand.

```python
from piast import parse_file

doc = parse_file("family.ged")

person = doc.get("@I1@")
print(person.name.value)      # 'Judyta Maria /Salicka/'
print(person.birth.date)      # '9 APR 1047'
print(person.birth.place)     # 'Rawenna'

for ancestor in person.ancestors(generations=3):
    print(ancestor.name.value)
```

> **Status:** alpha (0.x). The API is settled enough to build on, but not yet
> frozen — until 1.0, a minor release may still change it. See *Known
> limitations* near the end before relying on it.

---

## Why 5.5.5 specifically

GEDCOM 5.5.5 (2019) is a tightened revision of the long-serving 5.5/5.5.1. Most
tools still target 5.5.1 and treat its looser corners as licence to guess.
`piast` follows 5.5.5, which matters in practice:

| | 5.5.1 | 5.5.5 |
|---|---|---|
| Encoding | ANSEL, ASCII, UTF-8, UTF-16 | **UTF-8 or UTF-16 only**, BOM required |
| Line grammar | widely varying interpretations | strict, no superfluous whitespace |
| Multimedia | many files per `OBJE` record | exactly one |

Files exported by 5.5.1-era tools generally still parse — the tolerant
behaviour is documented per method, not accidental.

## Install

```bash
pip install piast-gedcom
```

The package is `piast-gedcom` on PyPI and `piast` in code: `import piast`.

Requires Python 3.10+. No runtime dependencies — standard library only.
Rendering pictures (`piast.export.render`) additionally needs the Graphviz
program; everything else works without it.

From a source checkout, `pip install -e ".[dev]"` adds pytest, ruff and mypy.

## Documentation

The [documentation](https://danielpecak.github.io/piast/) has a quickstart, a
guide whose examples run on a small sample file, and the full API reference.

The names in the snippets below come from a genealogy of the Piast dynasty:
164 medieval Polish rulers, nobody living.

## What you get

### A hybrid data model

Two layers, and you can always drop from the upper to the lower one:

- **Generic tree** — every line in the file becomes a `GedcomNode`, including
  vendor-specific `_CUSTOM` tags. Nothing is discarded on read.
- **Typed classes** — `Individual`, `Family`, `Event`, `Source`, `Repository`,
  `Media`, `Note` built eagerly over that tree. Each keeps a `raw_node`
  reference, so a rare field the typed layer doesn't model is still one
  attribute away.

```python
person.raw_node.child_by_tag("_MILT")     # read anything, however obscure
```

A node's `value` is what the file wrote, its `text` what that says: GEDCOM
escapes a literal `@` as `@@`, so an e-mail address reads
`node.value == "jan@@example.com"` but `node.text == "jan@example.com"`. The
typed accessors all return `text`; reach for `value` only when you want the
file's own spelling.

Accessors return objects rather than tuples, so the call site reads like a
sentence:

```python
person.death.cause          # 'tyfus'
person.name.prefix          # 'Dr.'
person.pedigree(family)     # 'birth' | 'adopted' | 'foster'
family.children             # [Individual, ...]
event.sources               # [Source, ...] — resolved, not raw xrefs
```

### Graph traversal that survives real data

A family tree is a directed acyclic graph, not a tree: the same ancestor is
often reachable by several paths (cousin marriages, endogamy — *pedigree
collapse*). Traversal uses a visited-set, so an ancestor reachable twice is
returned once, and corrupt data containing a cycle terminates instead of
recursing forever.

```python
person.ancestors()                    # BFS, closest generation first
person.ancestors(generations=4)
person.ancestors(pedigree={"birth"})  # blood line only: skip adoptive/foster links
person.descendants()
```

Pointer resolution goes through a hash map built at parse time, so walking a
20 000-person tree stays linear rather than quadratic.

### Numbering a pedigree

Ahnentafel (Sosa-Stradonitz) numbering, as a whole table rather than one
number at a time:

```python
from piast.analysis.numbering import ahnentafel

for number, ancestor in ahnentafel(person, generations=3).items():
    print(number, ancestor.name.value)
    # 1 Kazimierz III Wielki
    # 2 Władysław I Łokietek     3 Jadwiga Bolesławówna
    # 4 Kazimierz I              5 Eufrozyna
    # 8 Konrad I                 9 Agafia Światosławówna
```

Numbers 6 and 7 are absent rather than empty: Jadwiga Bolesławówna's parents
are not in the file, and the slots they would occupy stay unused without
shifting anyone else. The gaps in the numbering are the gaps in the research.

The scheme numbers **direct ancestors only** — the father and mother of number
*k* are *2k* and *2k+1*, and there is no slot for a sibling, an uncle or a
cousin. That is inherent to the scheme, and it is why this is a function
returning the whole table: asking person by person re-walks the pedigree every
time, and cannot express the one genuinely interesting answer. Under pedigree
collapse a single ancestor holds **several** numbers, and the table shows all
of them — folding them into one would hide the intermarriage that produced them.

Numbers with nobody recorded are simply absent, so a missing mother leaves 3
unused without shifting 4 and 5. Straight to a spreadsheet:

```python
import csv

with open("ahnentafel.csv", "w", newline="", encoding="utf-8") as handle:
    writer = csv.writer(handle)
    writer.writerow(["number", "xref", "name"])
    for number, ancestor in ahnentafel(person).items():
        writer.writerow([number, ancestor.xref_id, ancestor.name.value if ancestor.name else ""])
```

### Reading files other tools produced

Exporters get GEDCOM wrong in ways the spec has no answer for. `parse_file` is
strict by default — a damaged file fails loudly rather than being quietly
patched — but two defects seen in real MyHeritage exports can be repaired on
request:

```python
doc = parse_file("myheritage.ged", lenient=True)

for repair in doc.repairs:
    print(repair.line_number, repair.kind, repair.detail)
    # 12202 split_character 'ą'
    # 989 folded_line 'Data urodzenia: 30 kwi 1310'
```

The first is a multi-byte character cut in half because the exporter split a
long value at a byte count instead of a character boundary; the second is a
newline inside a value written literally rather than as a `CONT` line. Every
change is listed on `doc.repairs` with its line number in the original file, so
none of it happens behind your back — and damage of any other kind still raises.
Parsing leniently and calling `save()` gives you a file that parses strictly.

### Round-trip writing

```python
doc.save("out.ged")
```

Record order and structure are preserved, and long or multi-line values are
re-split into `CONC`/`CONT` lines within the spec's length limits — including
the 255-character cap on the whole physical line, not just its value. A split
never lands between the two halves of an escaped `@@`.

### Editing

```python
jan = doc.add_individual()                       # @I165@, after the last INDI
jan.set_name(given="Jan", surname="Mieszkowic")  # NAME Jan /Mieszkowic/ + GIVN + SURN
jan.set_sex("M")
jan.set_birth_date("ABT 1850")                   # adds BIRT if there is none
jan.set_birth_place("Szczecinek")

family = doc.add_family(husband=jan, wife=anna, children=[piotr])
family.add_child(ola, pedigree="adopted")
family.set_marriage_date("12 FEB 1875")
doc.save("out.ged")
```

A setter changes the line its getter reads — the first one, if the file has
several — and `None` removes it. Family links are written on both sides
(`CHIL` on the family *and* `FAMC` on the child), so the file never ends up
with a link only one side knows about. Editing one field changes one line of
the saved file: nothing is reordered, and a new line joins the lines of its
own kind. `set_name` takes the parts rather than a `"Jan /Mieszkowic/"` string
because GEDCOM 5.5.5 requires the `NAME` line and its `GIVN`/`SURN` pieces to
agree, and writing both from the same arguments is the only way to guarantee
it. Setters cover the fields people actually edit; anything rarer is still
readable through `raw_node`, but not writable — on purpose.

### Cutting a tree down to size

`piast.analysis` answers the questions that come up once a file is too big to
hand over whole: *just my direct ancestors*, *me plus everyone above and below
me*, *this branch as its own file*, *the same file with living relatives
hidden*.

Selections are ordered sets, so they compose:

```python
from piast.analysis.subset import direct_ancestors, hourglass
from piast.analysis.extract import extract

pedigree = direct_ancestors(me, generations=6, pedigree={"birth"})
extract(doc, pedigree).save("ancestors.ged")

extract(doc, hourglass(me) - direct_ancestors(my_cousin)).save("mine-only.ged")
```

`extract` keeps the selected people, every family still linking two of them,
and the notes, sources, repositories and objects those records reach — then
removes the pointers to everything left behind, so the result is a standalone
file with no new dangling references. The original document is untouched.

Cutting a person or a single family tie and asking what falls apart is the same
workflow with one more step:

```python
from piast.analysis.components import connected_components

for i, branch in enumerate(connected_components(doc, exclude_individuals=[grandfather])):
    extract(doc, branch).save(f"branch-{i}.ged")
```

Called without any `exclude_`, it answers the plainer question of how many
disconnected islands a file actually contains — usually more than its owner
expects.

### Drawing it

`piast.export` turns a document into a picture. The selection is made the same
way as above, so the thing you draw and the thing you would have saved are the
same document:

```python
from piast.analysis.extract import extract
from piast.analysis.subset import hourglass
from piast.export import render, to_dot

render(to_dot(extract(doc, hourglass(me, ancestor_generations=4))), "tree.svg")
```

`to_dot` is pure text and needs nothing installed. `render` pipes that text
through the **Graphviz program** — `apt install graphviz`, `brew install
graphviz` — which is a separate program, not a Python package: piast still has
no runtime dependencies, and the Python `graphviz` distribution would only be a
wrapper around the same call. If it is missing you get a `GraphvizNotFound`
telling you so, and the DOT text is still yours to render elsewhere.

Marriages are drawn as small nodes of their own rather than as edges from
parent straight to child. That is what lets a drawing say which of two
marriages a child belongs to, that two people are half-siblings and not full
ones, and that a `FAM` with nothing but `CHIL` lines — the usual shape of a
parish record whose parents are unknown — still ties those children together.
Box, ellipse and octagon stand for male, female and unrecorded; shape rather
than colour, so it survives greyscale.

Passing `highlight=` picks out a relationship path, matched by xref so it
survives `extract` returning copies:

```python
steps = FamilyGraph(doc).shortest_path(me, cousin)
people = [me, *(step.person for step in steps)]
render(
    to_dot(extract(doc, people), highlight=[*people, *(s.family for s in steps)]),
    "how-we-are-related.svg",
)
```

The same calls draw a pedigree or an hourglass; only the set of people given to
`extract` changes.

### How two people are related

`FamilyGraph` builds the person-family graph once (7 ms for a 3 700-person file)
and answers connection questions on it. Paths come back as typed steps rather
than a bare list of people, because it is the step types that let you say
"second cousin" instead of "four records away":

```python
from piast.analysis.graph import FamilyGraph

graph = FamilyGraph(doc)
for step in graph.shortest_path(kazimierz, boleslaw):
    print(step.relation, step.person.name.value)   # parent Władysław I Łokietek
                                                   # parent Kazimierz I
                                                   # parent Konrad I
                                                   # ...
graph.degrees_of_separation(kazimierz, boleslaw)   # 5
```

Pass `blood_only=True` for consanguinity rather than any connection. Note that
this is *not* the same as refusing spouse steps, which is the tempting
implementation and a wrong one — a man still reaches his wife by stepping down
to their child and back up. Blood relatives are people who share an ancestor, so
the path has to go up, then down, and never up again; half-siblings stay
reachable, spouses and step-siblings do not.

Where two lines actually meet, and what holds a tree together:

```python
from piast.analysis.kinship import common_ancestors, most_recent_common_ancestors
from piast.analysis.cuts import bridges, cut_individuals, cut_families

most_recent_common_ancestors(alice, bob)   # usually a couple, not one person
cut_individuals(doc)                       # people whose removal splits the file
bridges(doc)                               # (individual, family) ties that do
```

Both `common_ancestors` and `most_recent_common_ancestors` return sets, because
under pedigree collapse the answer genuinely is one: a married couple are equally
recent common ancestors of everyone below them. `bridges` returns exactly the
`(individual, family)` pairs `connected_components(exclude_links=...)` takes, so
finding a single point of failure and cutting the file there compose directly.

### Naming the relationship, and measuring it

```python
from piast.naming import describe

describe(me, someone)                      # 'third cousin four times removed'
describe(me, someone, language="pl")       # 'kuzyn 3. stopnia, o 4 pokolenia dalej'
describe(me, my_uncle, language="pl")      # 'stryj' — his brother, not hers
```

Naming is two layers on purpose. `piast.analysis.relationship` reduces a pair of
people to `Relationship(kind, up, down)` — generations up to the ancestor they
share, generations back down — which is the same in every language and sortable
by closeness. `piast.naming` turns that into a word. Polish needs two facts
English never asks for: which side a relative comes from (`stryj` is a father's
brother, `wuj` a mother's) and the sex of the sibling a nephew comes through
(`bratanek` vs `siostrzeniec`). Where the file doesn't say, it answers
descriptively rather than picking one.

How *much* two people are related is a different computation, and one that must
count every path rather than the shortest:

```python
from piast.analysis.kinship import relationship_coefficient, inbreeding_coefficient

relationship_coefficient(me, my_son)     # 0.5
relationship_coefficient(alice, bob)     # 0.25 for double first cousins, not 0.125
inbreeding_coefficient(child_of_cousins) # 0.0625
```

These follow **birth links only** by default — adoption transfers no alleles, so
counting an adoptive parent would not be a different convention but a wrong
number. Pass `pedigree=None` to walk every link anyway.

Finally, two ways to ask about multiple connections:

```python
graph.k_shortest_paths(alice, bob, 5)   # five different routes, which may overlap
graph.edge_disjoint_paths(alice, bob)   # how many are genuinely independent
```

The second is the one that matters for judging a link: a hundred routes through
a single marriage are still one connection, and by Menger's theorem the count
equals the number of ties that would have to be cut to separate the two.

Before publishing anything, scrub the people who may still be alive:

```python
from piast.analysis.privacy import anonymize_living

public = extract(doc, hourglass(me))
anonymize_living(public, born_after=1930)   # in place, on the copy
public.save("public.ged")
```

Anonymizing keeps the shape of the tree — links, `SEX`, and `PEDI` survive;
names, dates, places, notes, sources and unrecognized tags do not. Someone
with no recorded death and no usable birth year counts as living by default,
since the privacy-safe reading of missing evidence is "maybe". For the same
reason the latest possible year decides: a birth `BET 1900 AND 1960` counts as
1960, and `ABT 1925` as 1935.

### Spec validation

```python
from piast.validation.validator import validate

for issue in validate(doc):
    print(issue.severity, issue.xref_id, issue.message)
    # error @F1@ HUSB points at @I99@, which does not exist
```

Covers the required header/trailer structure, xref uniqueness, dangling and
wrongly-typed pointers, cardinality, closed value sets (`SEX`, `PEDI`,
`CHAR`), and a lone `@` in text where the spec demands `@@` — read as the
literal character, but reported, since a strict 5.5.5 reader must refuse it. It is a spec-conformance check, not a plausibility check — "mother
born after her child" is the next section's job.

### How complete is it, and how far does it fold?

```python
from piast.analysis.completeness import pedigree_completeness, pedigree_collapse

for row in pedigree_completeness(person):
    print(row.generation, row.known, "of", row.possible, f"{row.ratio:.1%}")
    # 5 32 of 32 100.0%
    # 6 58 of 64  90.6%
    # 7 59 of 128 46.1%

collapse = pedigree_collapse(person)
print(collapse.index)      # 0.0 — nobody appears twice
for ancestor, numbers in collapse.repeated:
    print(ancestor.name.value, "holds", numbers)   # ... holds [4, 6]
```

Two measures that look alike and answer opposite questions, kept apart by their
denominators. **Completeness** divides by 2ⁿ — what the generation *could* hold —
and says how far the research has got. **Collapse** (implex) divides by the slots
actually filled, and says how intermarried the family is. Sharing a denominator
would score a half-researched tree like a tree in which half the ancestors are
the same few people, though nothing about them is alike.

Completeness counts *slots*, not people: an ancestor standing in two positions
accounts for two, and the `distinct` field on the same row is where the folding
shows. Generations with nobody in them are not reported — the table ends where
the research does.

### Checking a tree against reality

A file can obey GEDCOM 5.5.5 perfectly and still be wrong about the family.
`check_plausibility` asks the other question:

```python
from piast.validation.plausibility import check_plausibility, source_coverage

for issue in check_plausibility(doc):
    print(issue.kind, issue.xref_id, issue.message)
    # mother_too_old @I2107@ @I2098@ was over 55 when @I2115@ was born
    # siblings_born_too_close @I1312@ @I1311@ and @I1312@ were born 34 days apart
```

It finds impossible and reversed dates, a death before its own birth, children
born before a parent or to one too young, mothers past childbearing age or
already dead, fathers dead more than nine months before, siblings born closer
together than a pregnancy allows, marriages outside a spouse's lifetime, a sex
contradicting a `HUSB`/`WIFE` role, anyone recorded as their own ancestor, and
people linked to nobody.

**Every check is conservative about partial dates, because most genealogical
dates are partial.** Each date becomes the *range* of days it could mean, and a
contradiction is reported only when even the most forgiving reading of both
ranges gives one. Two events recorded as `1935` might fall in either order, so
nothing is said; the same two recorded to the day are settled, so it is. The
same care runs through the age limits — a parent born `1900` with a child born
`1912` could have been eleven or thirteen, and is left alone. `BEF 1300` and
`AFT 1300` are open on one side, and `ABT`, `CAL` and `EST` reach ten years
either way. A report full of false alarms is one nobody reads.

Adoption is respected: the biological limits only look at `PEDI birth` links, so
an adoptive mother is never measured against childbearing age.

Source coverage is a separate function, because an unsourced birth is not wrong,
merely unevidenced:

```python
coverage = source_coverage(doc)
print(coverage.sourced, "of", coverage.total, "events cited")
print(coverage.unsourced[:3])   # [('@I1@', 'BIRT'), ('@I1@', 'DEAT'), ...]
```

### Comparing two versions of a file

```python
from piast.analysis.diff import diff_documents

changes = diff_documents(parse_file("last-year.ged"), parse_file("today.ged"))
for record in changes.modified:
    for change in record.changes:
        print(record.xref_id, change.path, change.old, "->", change.new)
        # @I1@ BIRT.DATE 1 JAN 1900 -> 2 JAN 1900
print(len(changes.added), "added,", len(changes.removed), "removed")
```

Records are paired by cross-reference id — the only identifier a GEDCOM file
has — and their contents compared as a multiset, so reordering is not a change.
Exporters shuffle records and repeated tags freely, and a diff that reported
that would bury the real edits. A value recorded *twice* still differs from the
same value recorded once, which is how accidental duplication becomes visible.

### GEDCOM date parsing

The date grammar is a small language of its own, and it is parsed as one:
modifiers (`ABT`/`CAL`/`EST`), ranges (`BEF`/`AFT`/`BET…AND`), periods
(`FROM…TO`), free-text phrases, `INT`, calendar escapes
(`@#DJULIAN@`, `@#DHEBREW@`, `@#DFRENCH R@`), and dual-style years (`1750/51`).

```python
from piast.util.dates import format_date, parse_date_value

d = parse_date_value("ABT 1970")
d.kind, d.modifier, d.date.year     # ('approximated', 'ABT', 1970)

format_date(parse_date_value("15 MAR 1900").date)                       # '1900-03-15'
format_date(parse_date_value("15 MAR 1900").date, "{day:02d}.{month:02d}.{year:04d}")  # '15.03.1900'
```

It never raises. An unparseable fragment yields `None` rather than an
exception, and `raw` always holds the original string — real exports contain
plenty of dates no grammar accepts. `format_date` is the way back to text for
callers who want something other than the raw GEDCOM string kept on
`Event.date`; it stays just as strict, returning `None` rather than guessing
whenever day, month and year aren't all known (a bare year, an approximate or
ranged date, a Hebrew/French Republican month that was never translated to a
number).

### Fuzzy name matching

`piast.matching` handles the fact that the same person is spelled several ways
across parish records, with each layer separate so you can combine them as your
data requires:

```python
from piast.matching.tokens import is_name_subset
from piast.matching.phonetic import daitch_mokotoff
from piast.matching.similarity import jaro_winkler

is_name_subset("Judyta Salicka", "Judyta Maria /Salicka/")  # True — middle name skipped
daitch_mokotoff("Salicka") & daitch_mokotoff("Salitzka")    # {'484500'} — same sound
jaro_winkler("Salicka", "Salitzka")                         # 0.9214
```

To search a whole document rather than compare two strings, use
`piast.analysis.search`, which joins the two layers:

```python
from piast.analysis.search import find_by_name

find_by_name(doc, "Judyta Salicka")     # matches "Judyta Maria /Salicka/"
find_by_name(doc, "Władysław Łokietek") # matches "Władysław I Łokietek"
```

It returns a set, not a person: a name identifies nobody. In the Piast
genealogy, `"Mieszko I"` matches both Mieszko I and Mieszko I
Plątonogi, and `"Bolesław"` matches thirteen people; a parish register does the
same thing with three men called Jan. A function returning "the" match would be
a bug in every caller.

Married surnames recorded in the non-standard `_MARNM` tag (MyHeritage and
others write it) are searched alongside the `NAME` line, since a woman filed
under her maiden name is otherwise unfindable.

Phonetics use **Daitch–Mokotoff Soundex** rather than the classic Soundex,
which is tuned for English and performs poorly on Central and Eastern European
surnames. Normalization for Polish diacritics, feminine adjectival surnames
(`Śląska` → `Śląski`), and Latin baptismal given names (`Ioannes` → `Jan`)
lives in `piast.matching.normalize`.

## Known limitations

Known and not yet fixed in this release:

- **`check_plausibility` compares Gregorian dates only.** Dates marked as
  Julian, Hebrew or French Republican, and those before our era, are checked
  for days that do not exist but take no part in "this came before that".
- **A long value split into `CONC` lines may separate a letter from its
  combining accent.** Splitting counts code points, not user-perceived
  characters, so text stored decomposed (NFD: `e` + U+0301 rather than `é`)
  can be cut between the two. Text in the usual composed form is unaffected.
- **Editing does not cover everything yet.** Records cannot be deleted, and
  `add_individual`/`add_family` work on a parsed file — building a document
  from nothing (header, submitter, trailer) is not supported.

## Design decisions

A few choices worth knowing before building on this:

- **Mutation goes through methods, never through `raw_node`.** `raw_node` is
  for reading rare fields. Keeping writes behind methods leaves room to add
  caching later without changing your code.
- **`ancestors()`/`descendants()` are the single choke point** for graph
  traversal, rather than the logic being spread across the codebase.
- **Built for files up to roughly 20 000 people** — everything is held in
  memory, with no streaming, but nothing is accidentally O(n²).
- **Standard library only** at runtime. Jaro-Winkler and Daitch–Mokotoff are
  about fifty lines each; that is a better trade than a dependency.

## Testing

Tests are written before the code they cover, and are meant to be able to fail:
edge cases, malformed input, pedigree collapse, cycles, `CONC`/`CONT`
boundaries, and encoding variants — not one happy path per function.

```bash
pytest
```

The suite needs no files beyond the repository. Tests that draw pictures skip
themselves when Graphviz is not installed.

## The name

**PIasT** — *PI* as in π. Piast the Wheelwright is the legendary founder of
Poland's first royal dynasty, so the word already means "progenitor". A wheel's
hub — *piasta* in Polish — is where every spoke meets: the proband at the
centre, lineages radiating outward.

## License

GNU General Public License, version 3 or (at your option) any later version
(`GPL-3.0-or-later`). The full text ships with the package as `LICENSE`.
