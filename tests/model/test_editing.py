"""Editing a document through the typed layer: setters and record creation.

The rules every test here leans on, decided once:

- a setter overwrites the **first** occurrence of its line, the same one
  the getter reads; further duplicates (malformed) are left alone;
- ``None`` means absent: it removes the line, and reads back as ``None``;
- a family link is always written on **both** sides (``HUSB``/``WIFE``/
  ``CHIL`` on the family, ``FAMS``/``FAMC`` on the person), because a
  one-sided link is exactly what neither validation layer catches;
- text goes into the tree escaped (``@`` as ``@@``), so the getter of
  what a setter stored is the text the caller gave.
"""

from __future__ import annotations

import difflib
from collections.abc import Callable
from pathlib import Path

import pytest

from piast.analysis.diff import diff_documents
from piast.model.document import GedcomDocument, parse_file
from piast.model.family import Family
from piast.model.individual import Individual
from piast.parser.node import GedcomNode
from piast.writer.serializer import serialize

BuildDocument = Callable[[list[str]], GedcomDocument]


def _shape(node: GedcomNode) -> list[tuple[str, str | None]]:
    return [(child.tag, child.value) for child in node.children]


def _subshape(node: GedcomNode | None) -> list[tuple[int, str, str | None]]:
    """Every line under ``node``, depth-first, with its level."""
    if node is None:
        return []
    found: list[tuple[int, str, str | None]] = []
    for child in node.children:
        found.append((child.level, child.tag, child.value))
        found.extend(_subshape(child))
    return found


def _person(doc: GedcomDocument, xref: str) -> Individual:
    record = doc.get(xref)
    assert isinstance(record, Individual)
    return record


def _family(doc: GedcomDocument, xref: str) -> Family:
    record = doc.get(xref)
    assert isinstance(record, Family)
    return record


# --------------------------------------------------------------------------
# GedcomDocument.add_individual / add_family
# --------------------------------------------------------------------------


class TestAddIndividual:
    def test_is_registered_everywhere_a_record_is_found(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 HEAD", "0 @I1@ INDI", "0 TRLR"])
        person = doc.add_individual()
        assert doc.get(person.xref_id) is person
        assert doc.individuals[-1] is person
        assert len(doc.individuals) == 2

    def test_xref_follows_the_highest_existing_number(
        self, build_document: BuildDocument
    ) -> None:
        # Not the lowest free one: reusing @I2@ after it was deleted in an
        # earlier version would make diff_documents pair two strangers.
        doc = build_document(["0 @I1@ INDI", "0 @I7@ INDI"])
        assert doc.add_individual().xref_id == "@I8@"

    def test_first_individual_is_i1(self, build_document: BuildDocument) -> None:
        assert build_document(["0 HEAD", "0 TRLR"]).add_individual().xref_id == "@I1@"

    def test_xref_never_collides_with_a_record_of_another_type(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "0 @I2@ _CUSTOM", "0 @I3@ NOTE x"])
        assert doc.add_individual().xref_id == "@I4@"

    def test_consecutive_additions_get_distinct_xrefs(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 HEAD"])
        assert [doc.add_individual().xref_id for _ in range(3)] == ["@I1@", "@I2@", "@I3@"]

    def test_record_lands_with_its_kind_and_before_the_trailer(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 HEAD", "0 @I1@ INDI", "0 @F1@ FAM", "0 TRLR"])
        doc.add_individual()
        assert serialize(doc.root).splitlines() == [
            "0 HEAD",
            "0 @I1@ INDI",
            "0 @I2@ INDI",
            "0 @F1@ FAM",
            "0 TRLR",
        ]

    def test_new_record_is_empty(self, build_document: BuildDocument) -> None:
        person = build_document(["0 HEAD"]).add_individual()
        assert person.raw_node.children == []
        assert person.name is None and person.sex is None


class TestAddFamily:
    @pytest.fixture
    def doc(self, build_document: BuildDocument) -> GedcomDocument:
        return build_document(
            ["0 HEAD", "0 @I1@ INDI", "0 @I2@ INDI", "0 @I3@ INDI", "0 @F4@ FAM", "0 TRLR"]
        )

    def test_empty_family(self, doc: GedcomDocument) -> None:
        family = doc.add_family()
        assert family.xref_id == "@F5@"
        assert doc.get(family.xref_id) is family and doc.families[-1] is family
        assert family.raw_node.children == []

    def test_members_are_linked_from_both_sides(self, doc: GedcomDocument) -> None:
        jan, anna, piotr = (_person(doc, x) for x in ("@I1@", "@I2@", "@I3@"))
        family = doc.add_family(husband=jan, wife=anna, children=[piotr])
        assert (family.husband, family.wife, family.children) == (jan, anna, [piotr])
        assert jan.families_as_spouse == [family]
        assert anna.families_as_spouse == [family]
        assert piotr.families_as_child == [family]

    def test_a_person_from_another_document_is_refused_before_anything_changes(
        self, doc: GedcomDocument, build_document: BuildDocument
    ) -> None:
        # Its xref would point at whoever holds that xref *here*.
        stranger = _person(build_document(["0 @I1@ INDI"]), "@I1@")
        before = serialize(doc.root)
        with pytest.raises(ValueError, match="another document"):
            doc.add_family(husband=_person(doc, "@I2@"), children=[stranger])
        assert serialize(doc.root) == before
        assert len(doc.families) == 1

    def test_a_child_listed_twice_is_refused_before_anything_changes(
        self, doc: GedcomDocument
    ) -> None:
        piotr = _person(doc, "@I3@")
        before = serialize(doc.root)
        with pytest.raises(ValueError, match="twice"):
            doc.add_family(children=[piotr, piotr])
        assert serialize(doc.root) == before
        assert len(doc.families) == 1


# --------------------------------------------------------------------------
# Individual
# --------------------------------------------------------------------------


class TestSetName:
    def test_creates_a_name_with_its_pieces(self, build_document: BuildDocument) -> None:
        person = _person(build_document(["0 @I1@ INDI", "1 SEX M"]), "@I1@")
        person.set_name(given="Jan", surname="Odonic")
        assert _subshape(person.raw_node) == [
            (1, "SEX", "M"),
            (1, "NAME", "Jan /Odonic/"),
            (2, "GIVN", "Jan"),
            (2, "SURN", "Odonic"),
        ]

    def test_reads_back_through_the_getters(self, build_document: BuildDocument) -> None:
        person = _person(build_document(["0 @I1@ INDI"]), "@I1@")
        person.set_name(prefix="ks.", given="Jan Maria", surname="Odonic", suffix="Jr.")
        name = person.name
        assert name is not None
        assert (name.value, name.prefix, name.given, name.surname, name.suffix) == (
            "ks. Jan Maria /Odonic/ Jr.",
            "ks.",
            "Jan Maria",
            "Odonic",
            "Jr.",
        )

    def test_pieces_are_written_in_spec_order(self, build_document: BuildDocument) -> None:
        person = _person(build_document(["0 @I1@ INDI"]), "@I1@")
        person.set_name(suffix="Jr.", surname="Odonic", given="Jan", prefix="ks.")
        assert [tag for _, tag, _ in _subshape(person.raw_node)] == [
            "NAME", "NPFX", "GIVN", "SURN", "NSFX"
        ]

    def test_no_surname_means_no_slashes(self, build_document: BuildDocument) -> None:
        # "Mieszko I": the value grammar has no surname part at all.
        person = _person(build_document(["0 @I1@ INDI"]), "@I1@")
        person.set_name(given="Mieszko I")
        assert person.name is not None and person.name.value == "Mieszko I"
        assert person.name.surname is None

    def test_surname_only(self, build_document: BuildDocument) -> None:
        person = _person(build_document(["0 @I1@ INDI"]), "@I1@")
        person.set_name(surname="Odonic")
        assert person.name is not None and person.name.value == "/Odonic/"
        assert person.name.given is None

    def test_overwrites_only_the_first_name(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NAME Jan /Krzywy/", "1 NAME Johann /Schmidt/"])
        person = _person(doc, "@I1@")
        person.set_name(given="Jan", surname="Krzywousty")
        assert [n.value for n in person.names] == ["Jan /Krzywousty/", "Johann /Schmidt/"]

    def test_keeps_what_describes_the_name_as_a_record(
        self, build_document: BuildDocument
    ) -> None:
        # TYPE, citations, notes and _MARNM say what this name *is* and
        # who attests it — correcting the spelling does not change that.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 NAME Jan /Krzywy/",
                "2 TYPE birth",
                "2 GIVN Jan",
                "2 SOUR @S1@",
                "2 SURN Krzywy",
                "2 _MARNM Chrobry",
            ]
        )
        person = _person(doc, "@I1@")
        person.set_name(given="Jan", surname="Krzywousty")
        assert _subshape(person.raw_node) == [
            (1, "NAME", "Jan /Krzywousty/"),
            (2, "TYPE", "birth"),
            (2, "GIVN", "Jan"),
            (2, "SOUR", "@S1@"),
            (2, "SURN", "Krzywousty"),
            (2, "_MARNM", "Chrobry"),
        ]

    def test_pieces_the_new_name_lacks_are_removed(
        self, build_document: BuildDocument
    ) -> None:
        # A 5.5.5 reader must refuse a NAME whose pieces disagree with it;
        # NICK and SPFX have no argument here, so they described the old
        # name and cannot describe the new one.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 NAME dr Jan /van Krzywy/",
                "2 NPFX dr",
                "2 GIVN Jan",
                "2 NICK Kuba",
                "2 SPFX van",
                "2 SURN Krzywy",
            ]
        )
        person = _person(doc, "@I1@")
        person.set_name(given="Jan", surname="Krzywousty")
        assert _subshape(person.raw_node) == [
            (1, "NAME", "Jan /Krzywousty/"),
            (2, "GIVN", "Jan"),
            (2, "SURN", "Krzywousty"),
        ]

    def test_at_signs_are_escaped_in_value_and_pieces(
        self, build_document: BuildDocument
    ) -> None:
        person = _person(build_document(["0 @I1@ INDI"]), "@I1@")
        person.set_name(given="a@b", surname="c@d")
        assert _subshape(person.raw_node) == [
            (1, "NAME", "a@@b /c@@d/"),
            (2, "GIVN", "a@@b"),
            (2, "SURN", "c@@d"),
        ]
        assert person.name is not None
        assert (person.name.given, person.name.surname) == ("a@b", "c@d")

    @pytest.mark.parametrize(
        ("parts", "match"),
        [
            ({}, "at least one"),
            ({"given": ""}, "empty"),
            ({"given": "Jan", "surname": "Ro/kita"}, "/"),
            ({"given": "Jan\nMaria"}, "line break"),
        ],
    )
    def test_refused_names_leave_the_record_untouched(
        self, build_document: BuildDocument, parts: dict[str, str], match: str
    ) -> None:
        person = _person(build_document(["0 @I1@ INDI", "1 NAME Jan /Krzywy/"]), "@I1@")
        with pytest.raises(ValueError, match=match):
            person.set_name(**parts)
        assert _subshape(person.raw_node) == [(1, "NAME", "Jan /Krzywy/")]


class TestNamePieceGetters:
    def test_are_not_guessed_from_the_value(self, build_document: BuildDocument) -> None:
        # GEDCOM 5.5.5: a reader "must split a name as specified by the
        # GEDCOM file, must not split a name any other way".
        person = _person(build_document(["0 @I1@ INDI", "1 NAME Jan /Odonic/"]), "@I1@")
        assert person.name is not None
        assert (person.name.given, person.name.surname) == (None, None)


class TestSetSex:
    @pytest.mark.parametrize("value", ["M", "F", "X", "U"])
    def test_every_spec_value(self, build_document: BuildDocument, value: str) -> None:
        person = _person(build_document(["0 @I1@ INDI"]), "@I1@")
        person.set_sex(value)
        assert person.sex == value

    def test_overwrites_the_first(self, build_document: BuildDocument) -> None:
        person = _person(build_document(["0 @I1@ INDI", "1 SEX M", "1 SEX F"]), "@I1@")
        person.set_sex("U")
        assert _shape(person.raw_node) == [("SEX", "U"), ("SEX", "F")]

    def test_none_removes_it(self, build_document: BuildDocument) -> None:
        person = _person(build_document(["0 @I1@ INDI", "1 SEX M", "1 SEX F"]), "@I1@")
        person.set_sex(None)
        assert person.sex is None

    @pytest.mark.parametrize("value", ["m", "male", "", "K"])
    def test_anything_else_is_refused(self, build_document: BuildDocument, value: str) -> None:
        person = _person(build_document(["0 @I1@ INDI", "1 SEX M"]), "@I1@")
        with pytest.raises(ValueError, match="SEX"):
            person.set_sex(value)
        assert person.sex == "M"


_EVENT_SETTERS = [
    ("BIRT", "set_birth_date", "set_birth_place", "birth"),
    ("DEAT", "set_death_date", "set_death_place", "death"),
]


class TestEventShortcuts:
    @pytest.mark.parametrize(("tag", "set_date", "set_place", "getter"), _EVENT_SETTERS)
    def test_create_the_event_when_absent(
        self, build_document: BuildDocument, tag: str, set_date: str, set_place: str, getter: str
    ) -> None:
        person = _person(build_document(["0 @I1@ INDI", "1 NAME Jan"]), "@I1@")
        getattr(person, set_date)("12 MAR 1850")
        getattr(person, set_place)("Kraków")
        event = getattr(person, getter)
        assert (event.date, event.place) == ("12 MAR 1850", "Kraków")
        assert _subshape(person.raw_node) == [
            (1, "NAME", "Jan"),
            (1, tag, None),
            (2, "DATE", "12 MAR 1850"),
            (2, "PLAC", "Kraków"),
        ]

    @pytest.mark.parametrize(("tag", "set_date", "set_place", "getter"), _EVENT_SETTERS)
    def test_edit_the_first_event_only(
        self, build_document: BuildDocument, tag: str, set_date: str, set_place: str, getter: str
    ) -> None:
        doc = build_document(
            ["0 @I1@ INDI", f"1 {tag}", "2 DATE 1850", f"1 {tag}", "2 DATE 1851"]
        )
        person = _person(doc, "@I1@")
        getattr(person, set_date)("1849")
        assert [n.child_by_tag("DATE").value for n in person.raw_node.children] == [  # type: ignore[union-attr]
            "1849",
            "1851",
        ]

    @pytest.mark.parametrize(("tag", "set_date", "set_place", "getter"), _EVENT_SETTERS)
    def test_none_on_an_absent_event_does_not_create_it(
        self, build_document: BuildDocument, tag: str, set_date: str, set_place: str, getter: str
    ) -> None:
        person = _person(build_document(["0 @I1@ INDI"]), "@I1@")
        getattr(person, set_date)(None)
        getattr(person, set_place)(None)
        assert person.raw_node.children == []

    @pytest.mark.parametrize(("tag", "set_date", "set_place", "getter"), _EVENT_SETTERS)
    def test_none_clears_the_field_but_keeps_the_event(
        self, build_document: BuildDocument, tag: str, set_date: str, set_place: str, getter: str
    ) -> None:
        # "1 BIRT" alone still says a birth happened; removing it would
        # state something nobody asked to change.
        doc = build_document(["0 @I1@ INDI", f"1 {tag}", "2 DATE 1850", "2 PLAC X"])
        person = _person(doc, "@I1@")
        getattr(person, set_date)(None)
        assert getattr(person, getter).date is None
        assert _subshape(person.raw_node) == [(1, tag, None), (2, "PLAC", "X")]


    @pytest.mark.parametrize(("tag", "set_date", "set_place", "getter"), _EVENT_SETTERS)
    def test_empty_string_is_refused_before_the_event_is_created(
        self, build_document: BuildDocument, tag: str, set_date: str, set_place: str, getter: str
    ) -> None:
        person = _person(build_document(["0 @I1@ INDI"]), "@I1@")
        for setter in (set_date, set_place):
            with pytest.raises(ValueError, match="None"):
                getattr(person, setter)("")
        assert person.raw_node.children == []


class TestEventSetters:
    def test_date_is_stored_as_date_syntax(self, build_document: BuildDocument) -> None:
        # The calendar escape is grammar and stays single; a literal "@"
        # in a date phrase is text and is doubled.
        person = _person(build_document(["0 @I1@ INDI", "1 BIRT"]), "@I1@")
        assert person.birth is not None
        person.birth.set_date("@#DJULIAN@ 1700 (per a@b)")
        date_node = person.birth.raw_node.child_by_tag("DATE")
        assert date_node is not None
        assert date_node.value == "@#DJULIAN@ 1700 (per a@@b)"
        assert person.birth.date == "@#DJULIAN@ 1700 (per a@b)"

    def test_place_text_is_escaped(self, build_document: BuildDocument) -> None:
        person = _person(build_document(["0 @I1@ INDI", "1 BIRT"]), "@I1@")
        assert person.birth is not None
        person.birth.set_place("a@b")
        place_node = person.birth.raw_node.child_by_tag("PLAC")
        assert place_node is not None and place_node.value == "a@@b"

    @pytest.mark.parametrize(
        "lines",
        [
            ["2 DATE 12 MAR 1850", "2 PLAC Kraków", "3 MAP", "4 LATI N50.06", "4 LONG E19.94"],
            ["2 DATE @#DJULIAN@ 1700 (a@@b)", "2 PLAC x@@y"],
        ],
    )
    def test_setting_what_the_getter_returned_changes_nothing(
        self, build_document: BuildDocument, lines: list[str]
    ) -> None:
        person = _person(build_document(["0 @I1@ INDI", "1 BIRT", *lines]), "@I1@")
        before = _subshape(person.raw_node)
        birth = person.birth
        assert birth is not None
        birth.set_date(birth.date)
        birth.set_place(birth.place)
        assert _subshape(person.raw_node) == before

    def test_a_new_place_drops_the_old_places_coordinates(
        self, build_document: BuildDocument
    ) -> None:
        person = _person(
            build_document(
                [
                    "0 @I1@ INDI",
                    "1 BIRT",
                    "2 PLAC Kraków",
                    "3 MAP",
                    "4 LATI N50.06",
                    "4 LONG E19.94",
                ]
            ),
            "@I1@",
        )
        assert person.birth is not None
        person.birth.set_place("Poznań")
        assert _subshape(person.birth.raw_node) == [(2, "PLAC", "Poznań")]

    @pytest.mark.parametrize("setter", ["set_date", "set_place"])
    def test_empty_string_is_refused(self, build_document: BuildDocument, setter: str) -> None:
        # It cannot be written: an empty value leaves "2 DATE", which reads
        # back as no value at all. None is the way to say "absent".
        person = _person(build_document(["0 @I1@ INDI", "1 BIRT"]), "@I1@")
        assert person.birth is not None
        with pytest.raises(ValueError, match="None"):
            getattr(person.birth, setter)("")


# --------------------------------------------------------------------------
# Family
# --------------------------------------------------------------------------


@pytest.fixture
def kin(build_document: BuildDocument) -> GedcomDocument:
    """@F1@ = @I1@ + @I2@ with child @I3@; @I4@ and @I5@ unattached."""
    return build_document(
        [
            "0 HEAD",
            "0 @I1@ INDI",
            "1 FAMS @F1@",
            "0 @I2@ INDI",
            "1 FAMS @F1@",
            "0 @I3@ INDI",
            "1 FAMC @F1@",
            "0 @I4@ INDI",
            "1 SEX M",
            "0 @I5@ INDI",
            "0 @F1@ FAM",
            "1 HUSB @I1@",
            "1 WIFE @I2@",
            "1 CHIL @I3@",
            "0 TRLR",
        ]
    )


_SPOUSE_ROLES = [("HUSB", "set_husband", "husband"), ("WIFE", "set_wife", "wife")]


class TestSetSpouse:
    @pytest.mark.parametrize(("tag", "setter", "getter"), _SPOUSE_ROLES)
    def test_replacing_moves_the_link_on_both_sides(
        self, kin: GedcomDocument, tag: str, setter: str, getter: str
    ) -> None:
        family = _family(kin, "@F1@")
        old = getattr(family, getter)
        new = _person(kin, "@I4@")
        getattr(family, setter)(new)
        assert getattr(family, getter) is new
        assert new.families_as_spouse == [family]
        assert old.families_as_spouse == []
        assert [n.value for n in family.raw_node.children_by_tag(tag)] == ["@I4@"]

    @pytest.mark.parametrize(("tag", "setter", "getter"), _SPOUSE_ROLES)
    def test_the_line_keeps_its_place(
        self, kin: GedcomDocument, tag: str, setter: str, getter: str
    ) -> None:
        family = _family(kin, "@F1@")
        getattr(family, setter)(_person(kin, "@I4@"))
        assert [child.tag for child in family.raw_node.children] == ["HUSB", "WIFE", "CHIL"]

    @pytest.mark.parametrize(("tag", "setter", "getter"), _SPOUSE_ROLES)
    def test_into_an_empty_role(
        self, build_document: BuildDocument, tag: str, setter: str, getter: str
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "0 @F1@ FAM"])
        person, family = _person(doc, "@I1@"), _family(doc, "@F1@")
        getattr(family, setter)(person)
        assert _shape(family.raw_node) == [(tag, "@I1@")]
        assert _shape(person.raw_node) == [("FAMS", "@F1@")]

    @pytest.mark.parametrize(("tag", "setter", "getter"), _SPOUSE_ROLES)
    def test_none_unlinks_both_sides(
        self, kin: GedcomDocument, tag: str, setter: str, getter: str
    ) -> None:
        family = _family(kin, "@F1@")
        old = getattr(family, getter)
        getattr(family, setter)(None)
        assert getattr(family, getter) is None
        assert family.raw_node.children_by_tag(tag) == []
        assert old.families_as_spouse == []

    @pytest.mark.parametrize(("tag", "setter", "getter"), _SPOUSE_ROLES)
    def test_same_person_again_changes_nothing(
        self, kin: GedcomDocument, tag: str, setter: str, getter: str
    ) -> None:
        before = serialize(kin.root)
        family = _family(kin, "@F1@")
        getattr(family, setter)(getattr(family, getter))
        assert serialize(kin.root) == before

    def test_none_unlinks_every_duplicate_spouse(self, build_document: BuildDocument) -> None:
        # Malformed: two HUSB lines. None removes both lines, so both men
        # stop being husbands here — and both must lose their FAMS.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMS @F1@",
                "0 @I2@ INDI",
                "1 FAMS @F1@",
                "0 @F1@ FAM",
                "1 HUSB @I1@",
                "1 HUSB @I2@",
            ]
        )
        _family(doc, "@F1@").set_husband(None)
        assert _person(doc, "@I1@").raw_node.children == []
        assert _person(doc, "@I2@").raw_node.children == []

    def test_replacing_touches_only_the_first_of_duplicate_spouses(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMS @F1@",
                "0 @I2@ INDI",
                "1 FAMS @F1@",
                "0 @I3@ INDI",
                "0 @F1@ FAM",
                "1 HUSB @I1@",
                "1 HUSB @I2@",
            ]
        )
        _family(doc, "@F1@").set_husband(_person(doc, "@I3@"))
        assert _shape(_family(doc, "@F1@").raw_node) == [("HUSB", "@I3@"), ("HUSB", "@I2@")]
        assert _person(doc, "@I1@").raw_node.children == []
        assert _shape(_person(doc, "@I2@").raw_node) == [("FAMS", "@F1@")]

    def test_a_one_sided_link_is_completed_not_duplicated(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "1 FAMS @F1@", "0 @F1@ FAM"])
        family = _family(doc, "@F1@")
        family.set_husband(_person(doc, "@I1@"))
        assert _shape(_person(doc, "@I1@").raw_node) == [("FAMS", "@F1@")]

    def test_old_spouse_still_in_the_other_role_keeps_the_link(
        self, build_document: BuildDocument
    ) -> None:
        # Malformed (one person as HUSB and WIFE), but after replacing the
        # husband they are still the wife, so FAMS still tells the truth.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMS @F1@",
                "0 @I2@ INDI",
                "0 @F1@ FAM",
                "1 HUSB @I1@",
                "1 WIFE @I1@",
            ]
        )
        _family(doc, "@F1@").set_husband(_person(doc, "@I2@"))
        assert _shape(_person(doc, "@I1@").raw_node) == [("FAMS", "@F1@")]

    def test_a_person_from_another_document_is_refused(
        self, kin: GedcomDocument, build_document: BuildDocument
    ) -> None:
        stranger = _person(build_document(["0 @I4@ INDI"]), "@I4@")
        before = serialize(kin.root)
        with pytest.raises(ValueError, match="another document"):
            _family(kin, "@F1@").set_husband(stranger)
        assert serialize(kin.root) == before


class TestAddChild:
    def test_links_both_sides_and_joins_the_other_children(self, kin: GedcomDocument) -> None:
        family = _family(kin, "@F1@")
        child = _person(kin, "@I5@")
        family.add_child(child)
        assert family.children == [_person(kin, "@I3@"), child]
        assert child.families_as_child == [family]
        assert child.pedigree(family) == "birth"

    def test_pedigree_is_written_on_the_childs_link(self, kin: GedcomDocument) -> None:
        family = _family(kin, "@F1@")
        child = _person(kin, "@I5@")
        family.add_child(child, pedigree="adopted")
        assert _subshape(child.raw_node) == [(1, "FAMC", "@F1@"), (2, "PEDI", "adopted")]

    def test_new_child_line_joins_the_child_lines(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "0 @I2@ INDI", "0 @F1@ FAM", "1 CHIL @I1@", "1 MARR"]
        )
        _family(doc, "@F1@").add_child(_person(doc, "@I2@"))
        assert _shape(_family(doc, "@F1@").raw_node) == [
            ("CHIL", "@I1@"),
            ("CHIL", "@I2@"),
            ("MARR", None),
        ]

    def test_an_existing_child_is_refused(self, kin: GedcomDocument) -> None:
        before = serialize(kin.root)
        with pytest.raises(ValueError, match="already"):
            _family(kin, "@F1@").add_child(_person(kin, "@I3@"))
        assert serialize(kin.root) == before

    def test_an_unknown_pedigree_is_refused(self, kin: GedcomDocument) -> None:
        before = serialize(kin.root)
        with pytest.raises(ValueError, match="PEDI"):
            _family(kin, "@F1@").add_child(_person(kin, "@I5@"), pedigree="Adopted")
        assert serialize(kin.root) == before

    def test_a_one_sided_link_is_completed_and_its_pedigree_overwritten(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 FAMC @F1@", "2 PEDI birth", "0 @F1@ FAM"]
        )
        family, child = _family(doc, "@F1@"), _person(doc, "@I1@")
        family.add_child(child, pedigree="foster")
        assert _subshape(child.raw_node) == [(1, "FAMC", "@F1@"), (2, "PEDI", "foster")]
        assert _shape(family.raw_node) == [("CHIL", "@I1@")]

    def test_a_link_only_the_family_has_is_completed(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "0 @F1@ FAM", "1 CHIL @I1@"])
        family, child = _family(doc, "@F1@"), _person(doc, "@I1@")
        family.add_child(child)
        assert _shape(family.raw_node) == [("CHIL", "@I1@")]
        assert _shape(child.raw_node) == [("FAMC", "@F1@")]

    def test_a_person_from_another_document_is_refused(
        self, kin: GedcomDocument, build_document: BuildDocument
    ) -> None:
        stranger = _person(build_document(["0 @I5@ INDI"]), "@I5@")
        with pytest.raises(ValueError, match="another document"):
            _family(kin, "@F1@").add_child(stranger)


class TestRemoveChild:
    def test_unlinks_both_sides(self, kin: GedcomDocument) -> None:
        family, child = _family(kin, "@F1@"), _person(kin, "@I3@")
        family.remove_child(child)
        assert family.children == []
        assert child.families_as_child == []

    def test_removes_duplicates_and_keeps_other_families(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 FAMC @F1@",
                "1 FAMC @F2@",
                "1 FAMC @F1@",
                "0 @F1@ FAM",
                "1 CHIL @I1@",
                "1 CHIL @I1@",
                "0 @F2@ FAM",
                "1 CHIL @I1@",
            ]
        )
        _family(doc, "@F1@").remove_child(_person(doc, "@I1@"))
        assert _shape(_person(doc, "@I1@").raw_node) == [("FAMC", "@F2@")]
        assert _shape(_family(doc, "@F1@").raw_node) == []

    def test_a_link_only_the_child_has_is_removed_too(
        self, build_document: BuildDocument
    ) -> None:
        # families_as_child reports this family, so remove_child must be
        # able to undo it even though the family does not list the child.
        doc = build_document(["0 @I1@ INDI", "1 FAMC @F1@", "0 @F1@ FAM"])
        family, child = _family(doc, "@F1@"), _person(doc, "@I1@")
        assert child.families_as_child == [family]
        family.remove_child(child)
        assert child.families_as_child == []

    def test_someone_who_is_not_a_child_is_refused(self, kin: GedcomDocument) -> None:
        before = serialize(kin.root)
        with pytest.raises(ValueError, match="not a child"):
            _family(kin, "@F1@").remove_child(_person(kin, "@I1@"))
        assert serialize(kin.root) == before


class TestMarriage:
    def test_date_and_place_create_the_event(self, kin: GedcomDocument) -> None:
        family = _family(kin, "@F1@")
        family.set_marriage_date("1875")
        family.set_marriage_place("Szczecinek")
        assert family.marriage is not None
        assert (family.marriage.date, family.marriage.place) == ("1875", "Szczecinek")
        assert _subshape(family.raw_node)[-3:] == [
            (1, "MARR", None),
            (2, "DATE", "1875"),
            (2, "PLAC", "Szczecinek"),
        ]

    def test_none_on_an_absent_marriage_does_not_create_it(
        self, kin: GedcomDocument
    ) -> None:
        family = _family(kin, "@F1@")
        family.set_marriage_date(None)
        assert family.marriage is None


# --------------------------------------------------------------------------
# The property the whole design exists for
# --------------------------------------------------------------------------


class TestOneEditIsOneChange:
    """Editing one field must not move anything else in the file.

    The requirement from the design document ("diff po zmianie jednego pola
    nie rusza reszty"), checked with the library's own diff and with a
    plain line diff of the saved files.
    """

    def test_through_save_and_reparse(self, minimal_gedcom_path: Path, tmp_path: Path) -> None:
        before = parse_file(minimal_gedcom_path)
        edited = parse_file(minimal_gedcom_path)
        person = edited.individuals[0]
        assert person.birth is not None and person.birth.date is not None
        person.set_birth_date("1 JAN 1800")
        edited.save(tmp_path / "out.ged")
        after = parse_file(tmp_path / "out.ged")

        diff = diff_documents(before, after)
        assert (diff.added, diff.removed) == ([], [])
        assert len(diff.modified) == 1
        assert diff.modified[0].xref_id == person.xref_id
        assert [(c.path, c.old, c.new) for c in diff.modified[0].changes] == [
            ("BIRT.DATE", "1 JAN 1900", "1 JAN 1800")
        ]

        old_lines = serialize(before.root).splitlines()
        new_lines = serialize(after.root).splitlines()
        changed = [
            line for line in difflib.ndiff(old_lines, new_lines) if line[:1] in "+-"
        ]
        assert len(changed) == 2  # one line out, one line in
