"""Tests for piast.analysis.places — pulling places out of a document."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from piast.analysis.places import (
    DEFAULT_EVENT_TAGS,
    event_places,
    group_by_place,
    group_migrations,
    migrations,
    parse_coordinate,
)
from piast.geo.gazetteer import Gazetteer, Place
from piast.model.document import GedcomDocument

BuildDocument = Callable[[list[str]], GedcomDocument]

PLACES_TREE = """\
0 HEAD
1 GEDC
2 VERS 5.5.5
0 @I1@ INDI
1 NAME Jan /Odonic/
1 BIRT
2 DATE 12 MAY 1901
2 PLAC Szczecinek, Województwo zachodniopomorskie, Polska
1 DEAT
2 DATE 1975
2 PLAC Kraków
1 FAMS @F1@
0 @I2@ INDI
1 NAME Anna /Odonic/
1 BIRT
2 DATE ABT 1905
2 PLAC Szczecinek
1 DEAT
2 PLAC Kraków
1 FAMS @F1@
0 @I3@ INDI
1 NAME Ewa /Odonic/
1 BIRT
2 DATE 1930
2 PLAC Kraków
1 RESI
2 DATE 1950
2 PLAC Warszawa
1 FAMC @F1@
0 @I4@ INDI
1 NAME Anonim /Nieznany/
1 BIRT
2 DATE 1800
0 @F1@ FAM
1 HUSB @I1@
1 WIFE @I2@
1 CHIL @I3@
1 MARR
2 DATE 1928
2 PLAC Poznań
0 TRLR
""".splitlines()
"""Two parents born in Szczecinek who die in Kraków, married in Poznań.

Their daughter is born in Kraków and lives in Warszawa (``RESI``, so a
place that only a tag-less sweep picks up). ``@I4@`` has a birth with a
date and no place at all — the record that must not become a dot.
"""


@pytest.fixture
def tree(build_document: BuildDocument) -> GedcomDocument:
    return build_document(PLACES_TREE)


class TestParseCoordinate:
    """GEDCOM's hemisphere-letter coordinate format."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("N52.4064", 52.4064),
            ("S33.8688", -33.8688),
            ("E16.9252", 16.9252),
            ("W73.9352", -73.9352),
            ("n52.4064", 52.4064),
            ("  N52.4064  ", 52.4064),
            ("52.4064", 52.4064),
            ("-33.8688", -33.8688),
            ("+16.9252", 16.9252),
            ("0", 0.0),
        ],
    )
    def test_reads_the_forms_writers_produce(self, raw: str, expected: float) -> None:
        assert parse_coordinate(raw) == pytest.approx(expected)

    @pytest.mark.parametrize("raw", ["", "   ", "north", "N", "N52,4064", "NS52.4", "52.4N"])
    def test_unreadable_values_are_none_not_errors(self, raw: str) -> None:
        # Same stance as piast.util.dates: an unrecognized value yields
        # nothing rather than an exception or a guess.
        assert parse_coordinate(raw) is None


class TestEventPlaces:
    """Which places a document offers, and what is known about each."""

    def test_collects_the_three_default_events(self, tree: GedcomDocument) -> None:
        assert DEFAULT_EVENT_TAGS == ("BIRT", "MARR", "DEAT")
        tags = sorted({occurrence.tag for occurrence in event_places(tree)})
        assert tags == ["BIRT", "DEAT", "MARR"]

    def test_keeps_the_place_exactly_as_written(self, tree: GedcomDocument) -> None:
        places = {occurrence.place for occurrence in event_places(tree)}
        assert "Szczecinek, Województwo zachodniopomorskie, Polska" in places
        assert "Szczecinek" in places

    def test_an_individual_event_carries_its_person(self, tree: GedcomDocument) -> None:
        births = [o for o in event_places(tree) if o.tag == "BIRT" and o.place == "Szczecinek"]
        assert len(births) == 1
        assert births[0].person is not None
        assert births[0].person.xref_id == "@I2@"
        assert births[0].family is None

    def test_a_family_event_carries_its_family(self, tree: GedcomDocument) -> None:
        marriages = [o for o in event_places(tree) if o.tag == "MARR"]
        assert len(marriages) == 1
        assert marriages[0].person is None
        assert marriages[0].family is not None
        assert marriages[0].family.xref_id == "@F1@"

    def test_an_event_without_a_place_is_absent(self, tree: GedcomDocument) -> None:
        assert all(o.person is None or o.person.xref_id != "@I4@" for o in event_places(tree))

    def test_a_place_line_with_no_value_is_absent(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 BIRT", "2 DATE 1900", "2 PLAC"])
        assert event_places(doc) == []

    def test_a_blank_place_value_is_absent(self, build_document: BuildDocument) -> None:
        doc = build_document(["0 @I1@ INDI", "1 BIRT", "2 PLAC    "])
        assert event_places(doc) == []

    def test_the_tag_selection_is_honoured(self, tree: GedcomDocument) -> None:
        assert {o.tag for o in event_places(tree, tags=("DEAT",))} == {"DEAT"}

    def test_no_tags_selects_nothing(self, tree: GedcomDocument) -> None:
        assert event_places(tree, tags=()) == []

    def test_tags_none_sweeps_every_event_with_a_place(self, tree: GedcomDocument) -> None:
        # RESI is not in the default three, and a residence is exactly the
        # kind of thing someone maps.
        swept = event_places(tree, tags=None)
        assert "RESI" in {o.tag for o in swept}
        assert len(swept) > len(event_places(tree))

    def test_tags_none_finds_a_vendor_event_tag(self, build_document: BuildDocument) -> None:
        # Exporters invent event tags; recognizing an event by its shape
        # rather than by a fixed list is what source_coverage already does.
        doc = build_document(["0 @I1@ INDI", "1 _MILT", "2 PLAC Verdun"])
        assert [o.tag for o in event_places(doc, tags=None)] == ["_MILT"]

    def test_tags_none_does_not_mistake_a_name_for_an_event(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "1 NAME Jan /Odonic/", "1 BIRT", "2 PLAC Kalisz"])
        assert [o.tag for o in event_places(doc, tags=None)] == ["BIRT"]

    def test_several_records_of_one_event_are_all_kept(
        self, build_document: BuildDocument
    ) -> None:
        # Two BIRT lines are two conflicting assertions; a map that keeps
        # one silently hides the disagreement.
        doc = build_document(
            ["0 @I1@ INDI", "1 BIRT", "2 PLAC Kalisz", "1 BIRT", "2 PLAC Kraków"]
        )
        assert [o.place for o in event_places(doc)] == ["Kalisz", "Kraków"]

    def test_document_order_is_preserved(self, tree: GedcomDocument) -> None:
        first = event_places(tree)[0]
        assert first.person is not None
        assert first.person.xref_id == "@I1@"
        assert first.tag == "BIRT"


class TestYear:
    """The year a place-bearing event happened, where the file says."""

    def test_reads_a_full_date(self, tree: GedcomDocument) -> None:
        births = [o for o in event_places(tree) if o.place.startswith("Szczecinek,")]
        assert births[0].year == 1901

    def test_reads_an_approximate_date(self, tree: GedcomDocument) -> None:
        births = [o for o in event_places(tree) if o.place == "Szczecinek"]
        assert births[0].year == 1905

    def test_a_missing_date_leaves_the_year_unknown(self, tree: GedcomDocument) -> None:
        deaths = [o for o in event_places(tree) if o.tag == "DEAT" and o.person is not None]
        by_person = {o.person.xref_id: o.year for o in deaths if o.person is not None}
        assert by_person["@I2@"] is None

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("BET 1900 AND 1905", 1900),
            ("AFT 1912", 1912),
            ("FROM 1880 TO 1890", 1880),
            ("(sometime after the war)", None),
            ("nonsense", None),
        ],
    )
    def test_reads_the_first_year_a_value_offers(
        self, build_document: BuildDocument, value: str, expected: int | None
    ) -> None:
        doc = build_document(["0 @I1@ INDI", "1 BIRT", f"2 DATE {value}", "2 PLAC Kalisz"])
        assert event_places(doc)[0].year == expected


class TestCoordinatesFromFile:
    """PLAC.MAP, when an exporter bothered to write it."""

    def test_reads_lati_and_long(self, build_document: BuildDocument) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 BIRT",
                "2 PLAC Poznań",
                "3 MAP",
                "4 LATI N52.4064",
                "4 LONG E16.9252",
            ]
        )
        assert event_places(doc)[0].coordinates == pytest.approx((52.4064, 16.9252))

    def test_absent_map_leaves_coordinates_unknown(self, tree: GedcomDocument) -> None:
        assert all(occurrence.coordinates is None for occurrence in event_places(tree))

    def test_half_a_map_is_no_map(self, build_document: BuildDocument) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 BIRT", "2 PLAC Poznań", "3 MAP", "4 LATI N52.4064"]
        )
        assert event_places(doc)[0].coordinates is None

    def test_an_unreadable_coordinate_is_no_coordinate(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 BIRT",
                "2 PLAC Poznań",
                "3 MAP",
                "4 LATI north",
                "4 LONG E16.9252",
            ]
        )
        assert event_places(doc)[0].coordinates is None

    def test_an_out_of_range_coordinate_is_rejected(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 BIRT",
                "2 PLAC Nowhere",
                "3 MAP",
                "4 LATI N152.4",
                "4 LONG E16.9",
            ]
        )
        assert event_places(doc)[0].coordinates is None


class TestPeopleFilter:
    """Restricting a map to a chosen group."""

    def test_keeps_only_the_chosen_people(self, tree: GedcomDocument) -> None:
        chosen = [tree.individuals[0]]
        selected = event_places(tree, people=chosen, tags=("BIRT",))
        assert [o.person.xref_id for o in selected if o.person] == ["@I1@"]

    def test_a_family_event_counts_if_either_spouse_is_chosen(
        self, tree: GedcomDocument
    ) -> None:
        # A marriage is an event of its two spouses; being a child of the
        # family does not make it yours.
        wife = [i for i in tree.individuals if i.xref_id == "@I2@"]
        assert [o.tag for o in event_places(tree, people=wife, tags=("MARR",))] == ["MARR"]

    def test_a_family_event_is_dropped_when_no_spouse_is_chosen(
        self, tree: GedcomDocument
    ) -> None:
        child = [i for i in tree.individuals if i.xref_id == "@I3@"]
        assert event_places(tree, people=child, tags=("MARR",)) == []

    def test_an_empty_selection_yields_nothing(self, tree: GedcomDocument) -> None:
        assert event_places(tree, people=[]) == []

    def test_no_selection_means_everyone(self, tree: GedcomDocument) -> None:
        assert len(event_places(tree, people=None)) == len(event_places(tree))


class TestMigrations:
    """Where someone was born against where they died."""

    def test_finds_a_move(self, tree: GedcomDocument) -> None:
        moves = {m.person.xref_id: (m.origin, m.destination) for m in migrations(tree)}
        assert moves["@I1@"] == ("Szczecinek, Województwo zachodniopomorskie, Polska", "Kraków")

    def test_carries_the_years(self, tree: GedcomDocument) -> None:
        move = next(m for m in migrations(tree) if m.person.xref_id == "@I1@")
        assert (move.birth_year, move.death_year) == (1901, 1975)

    def test_a_missing_year_is_not_a_missing_move(self, tree: GedcomDocument) -> None:
        move = next(m for m in migrations(tree) if m.person.xref_id == "@I2@")
        assert move.death_year is None

    def test_someone_who_stayed_put_is_not_a_migration(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            ["0 @I1@ INDI", "1 BIRT", "2 PLAC Kalisz", "1 DEAT", "2 PLAC Kalisz"]
        )
        assert migrations(doc) == []

    def test_a_respelling_is_not_a_move(self, build_document: BuildDocument) -> None:
        # "Szczecinek" and "Szczecinek, Polska" are one town; an arrow between
        # them would be an artefact of transcription, not a life event.
        doc = build_document(
            ["0 @I1@ INDI", "1 BIRT", "2 PLAC Szczecinek", "1 DEAT", "2 PLAC Szczecinek, Polska"]
        )
        assert migrations(doc) == []

    def test_a_missing_death_place_yields_nothing(self, tree: GedcomDocument) -> None:
        assert all(m.person.xref_id != "@I3@" for m in migrations(tree))

    def test_the_people_filter_applies(self, tree: GedcomDocument) -> None:
        chosen = [i for i in tree.individuals if i.xref_id == "@I1@"]
        assert [m.person.xref_id for m in migrations(tree, people=chosen)] == ["@I1@"]


class TestGroupByPlace:
    """Turning occurrences into the dots a map actually draws."""

    @pytest.fixture
    def gazetteer(self) -> Gazetteer:
        return Gazetteer(
            [
                Place("Szczecinek", 53.7089, 16.6947),
                Place("Kraków", 50.0647, 19.9450),
                Place("Poznań", 52.4064, 16.9252),
            ]
        )

    def test_counts_events_at_one_place(self, tree: GedcomDocument, gazetteer: Gazetteer) -> None:
        groups = group_by_place(event_places(tree), gazetteer)
        deaths = [g for g in groups if g.tag == "DEAT"]
        assert len(deaths) == 1
        assert deaths[0].count == 2

    def test_variant_spellings_land_on_one_dot(
        self, tree: GedcomDocument, gazetteer: Gazetteer
    ) -> None:
        # The reason the gazetteer normalizes at all: "Szczecinek" and
        # "Szczecinek, Województwo zachodniopomorskie, Polska" are one town, and
        # two half-sized circles would understate it.
        births = [
            g for g in group_by_place(event_places(tree), gazetteer) if g.tag == "BIRT"
        ]
        szczecinek = [g for g in births if g.latitude == pytest.approx(53.7089)]
        assert len(szczecinek) == 1
        assert szczecinek[0].count == 2

    def test_different_events_at_one_place_stay_apart(
        self, tree: GedcomDocument, gazetteer: Gazetteer
    ) -> None:
        # Kraków holds two deaths and one birth; merging them would erase
        # the distinction the colours exist to show.
        krakow = [
            g
            for g in group_by_place(event_places(tree), gazetteer)
            if g.latitude == pytest.approx(50.0647)
        ]
        assert sorted((g.tag, g.count) for g in krakow) == [("BIRT", 1), ("DEAT", 2)]

    def test_an_unlocated_place_is_dropped(self, tree: GedcomDocument) -> None:
        # Silently, and on purpose -- Gazetteer.missing is the function
        # that reports them, and inventing a coordinate is the one thing
        # this package must never do.
        assert group_by_place(event_places(tree), Gazetteer()) == []

    def test_a_file_coordinate_needs_no_gazetteer(
        self, build_document: BuildDocument
    ) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 BIRT",
                "2 PLAC Poznań",
                "3 MAP",
                "4 LATI N52.4064",
                "4 LONG E16.9252",
            ]
        )
        groups = group_by_place(event_places(doc), Gazetteer())
        assert len(groups) == 1
        assert groups[0].latitude == pytest.approx(52.4064)

    def test_a_file_coordinate_wins_over_the_gazetteer(
        self, build_document: BuildDocument, gazetteer: Gazetteer
    ) -> None:
        # The file is describing this record's place; the gazetteer is a
        # lookup by name, which is the weaker claim of the two.
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 BIRT",
                "2 PLAC Kraków",
                "3 MAP",
                "4 LATI N50.0",
                "4 LONG E20.0",
            ]
        )
        assert group_by_place(event_places(doc), gazetteer)[0].latitude == pytest.approx(50.0)

    def test_the_group_keeps_its_events(
        self, tree: GedcomDocument, gazetteer: Gazetteer
    ) -> None:
        deaths = [g for g in group_by_place(event_places(tree), gazetteer) if g.tag == "DEAT"]
        assert {o.person.xref_id for o in deaths[0].events if o.person} == {"@I1@", "@I2@"}

    def test_the_label_is_the_gazetteer_spelling(
        self, tree: GedcomDocument, gazetteer: Gazetteer
    ) -> None:
        births = [
            g
            for g in group_by_place(event_places(tree), gazetteer)
            if g.latitude == pytest.approx(53.7089)
        ]
        assert births[0].place == "Szczecinek"

    def test_groups_come_back_largest_first(
        self, tree: GedcomDocument, gazetteer: Gazetteer
    ) -> None:
        # So a renderer drawing in order puts small circles on top of big
        # ones instead of hiding them underneath.
        counts = [g.count for g in group_by_place(event_places(tree), gazetteer)]
        assert counts == sorted(counts, reverse=True)

    def test_no_events_gives_no_groups(self, gazetteer: Gazetteer) -> None:
        assert group_by_place([], gazetteer) == []


class TestGroupMigrations:
    """Turning individual moves into the arrows a map draws."""

    @pytest.fixture
    def gazetteer(self) -> Gazetteer:
        return Gazetteer(
            [
                Place("Szczecinek", 53.7089, 16.6947),
                Place("Kraków", 50.0647, 19.9450),
                Place("Poznań", 52.4064, 16.9252),
            ]
        )

    def test_one_move_becomes_one_route(
        self, tree: GedcomDocument, gazetteer: Gazetteer
    ) -> None:
        routes = group_migrations(migrations(tree), gazetteer)
        assert len(routes) == 1
        assert (routes[0].origin, routes[0].destination) == ("Szczecinek", "Kraków")

    def test_people_taking_the_same_road_share_an_arrow(
        self, tree: GedcomDocument, gazetteer: Gazetteer
    ) -> None:
        # Both parents were born in Szczecinek -- one spelling each -- and both
        # died in Kraków. That is one arrow of weight two, not two arrows.
        routes = group_migrations(migrations(tree), gazetteer)
        assert routes[0].count == 2
        assert len(routes[0].migrations) == 2

    def test_endpoints_carry_their_coordinates(
        self, tree: GedcomDocument, gazetteer: Gazetteer
    ) -> None:
        route = group_migrations(migrations(tree), gazetteer)[0]
        assert (route.origin_latitude, route.origin_longitude) == pytest.approx(
            (53.7089, 16.6947)
        )
        assert (route.destination_latitude, route.destination_longitude) == pytest.approx(
            (50.0647, 19.9450)
        )

    def test_direction_matters(self, build_document: BuildDocument, gazetteer: Gazetteer) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 BIRT",
                "2 PLAC Szczecinek",
                "1 DEAT",
                "2 PLAC Kraków",
                "0 @I2@ INDI",
                "1 BIRT",
                "2 PLAC Kraków",
                "1 DEAT",
                "2 PLAC Szczecinek",
            ]
        )
        routes = group_migrations(migrations(doc), gazetteer)
        assert len(routes) == 2

    def test_an_unlocatable_endpoint_drops_the_route(
        self, tree: GedcomDocument
    ) -> None:
        half = Gazetteer([Place("Szczecinek", 53.7089, 16.6947)])
        assert group_migrations(migrations(tree), half) == []

    def test_two_names_for_one_point_are_not_a_move(
        self, build_document: BuildDocument
    ) -> None:
        # The gazetteer is entitled to say two names mean one spot; an
        # arrow from a place to itself would be drawing its own rounding.
        gazetteer = Gazetteer(
            [Place("Szczecinek", 53.7089, 16.6947), Place("Neustettin", 53.7089, 16.6947)]
        )
        doc = build_document(
            ["0 @I1@ INDI", "1 BIRT", "2 PLAC Szczecinek", "1 DEAT", "2 PLAC Neustettin"]
        )
        assert group_migrations(migrations(doc), gazetteer) == []

    def test_routes_come_back_heaviest_first(
        self, build_document: BuildDocument, gazetteer: Gazetteer
    ) -> None:
        doc = build_document(
            [
                "0 @I1@ INDI",
                "1 BIRT",
                "2 PLAC Szczecinek",
                "1 DEAT",
                "2 PLAC Kraków",
                "0 @I2@ INDI",
                "1 BIRT",
                "2 PLAC Szczecinek",
                "1 DEAT",
                "2 PLAC Kraków",
                "0 @I3@ INDI",
                "1 BIRT",
                "2 PLAC Poznań",
                "1 DEAT",
                "2 PLAC Kraków",
            ]
        )
        routes = group_migrations(migrations(doc), gazetteer)
        assert [route.count for route in routes] == [2, 1]

    def test_no_moves_gives_no_routes(self, gazetteer: Gazetteer) -> None:
        assert group_migrations([], gazetteer) == []
