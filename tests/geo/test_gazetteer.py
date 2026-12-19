"""Tests for piast.geo.gazetteer — place names to coordinates."""

from __future__ import annotations

from pathlib import Path

import pytest

from piast.geo.gazetteer import Gazetteer, Place, locality_key, place_key


class TestPlaceKey:
    """Normalizing a place name into a lookup key."""

    def test_case_and_surrounding_whitespace_are_ignored(self) -> None:
        assert place_key("  KRAKÓW  ") == place_key("kraków")

    def test_repeated_inner_whitespace_collapses(self) -> None:
        # Exports mix doubled and single spaces in the same place name.
        assert place_key("GIedlarowa,  Polska") == place_key("Giedlarowa, Polska")

    def test_spacing_around_the_hierarchy_separator_is_ignored(self) -> None:
        assert place_key("Szczecinek,Polska") == place_key("Szczecinek, Polska")

    def test_polish_diacritics_fold_to_base_letters(self) -> None:
        assert place_key("Łódź") == place_key("Lodz")

    def test_non_polish_accents_fold_too(self) -> None:
        # Unlike surname normalization, a gazetteer is multilingual by
        # nature: the Piast file alone names Brauweiler, Ravenna and Köln.
        assert place_key("Köln") == place_key("Koln")

    def test_empty_and_blank_names_key_to_the_empty_string(self) -> None:
        assert place_key("") == ""
        assert place_key("   ") == ""

    def test_distinct_places_keep_distinct_keys(self) -> None:
        assert place_key("Poznań") != place_key("Poznan Wielkopolski")
        assert place_key("Kraków, Polska") != place_key("Kraków, USA")


class TestLocalityKey:
    """Reducing a hierarchical place name to its smallest unit."""

    def test_takes_the_first_component(self) -> None:
        written = "Szczecinek, Województwo zachodniopomorskie, Polska"
        assert locality_key(written) == place_key("Szczecinek")

    def test_a_name_without_hierarchy_is_its_own_locality(self) -> None:
        assert locality_key("Szczecinek") == place_key("Szczecinek")

    def test_normalizes_like_place_key(self) -> None:
        assert locality_key("GIedlarowa,  Polska") == place_key("giedlarowa")

    def test_leading_separator_does_not_yield_an_empty_key(self) -> None:
        # A stray leading comma must not make the whole name unmatchable.
        assert locality_key(", Kraków, Polska") == place_key("Kraków")

    def test_a_name_that_is_only_separators_keys_to_the_empty_string(self) -> None:
        assert locality_key(",,,") == ""


class TestPlaceValidation:
    """Coordinates that cannot exist must not be storable."""

    @pytest.mark.parametrize("latitude", [90.0, -90.0, 0.0])
    def test_latitude_bounds_are_inclusive(self, latitude: float) -> None:
        assert Place("X", latitude, 0.0).latitude == latitude

    @pytest.mark.parametrize("longitude", [180.0, -180.0, 0.0])
    def test_longitude_bounds_are_inclusive(self, longitude: float) -> None:
        assert Place("X", 0.0, longitude).longitude == longitude

    @pytest.mark.parametrize("latitude", [90.1, -90.1, 1000.0])
    def test_latitude_out_of_range_is_rejected(self, latitude: float) -> None:
        with pytest.raises(ValueError, match="latitude"):
            Place("X", latitude, 0.0)

    @pytest.mark.parametrize("longitude", [180.1, -180.1, 1000.0])
    def test_longitude_out_of_range_is_rejected(self, longitude: float) -> None:
        with pytest.raises(ValueError, match="longitude"):
            Place("X", 0.0, longitude)

    def test_a_swapped_pair_outside_poland_is_caught(self) -> None:
        # Poznań is (52.4, 16.9). Written the other way round it is still
        # a valid pair of numbers, so only latitude 168.9 catches it --
        # which is exactly why the bound is enforced.
        with pytest.raises(ValueError, match="latitude"):
            Place("Poznań", 168.9, 52.4)

    def test_an_unnamed_place_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="name"):
            Place("   ", 52.4, 16.9)


class TestLookup:
    """Finding a place by the many ways its name gets written."""

    @pytest.fixture
    def gazetteer(self) -> Gazetteer:
        return Gazetteer(
            [
                Place("Poznań", 52.4064, 16.9252),
                Place("Szczecinek", 53.7089, 16.6947),
                Place("Kraków, Polska", 50.0647, 19.9450),
            ]
        )

    def test_finds_an_exact_name(self, gazetteer: Gazetteer) -> None:
        found = gazetteer.lookup("Poznań")
        assert found is not None
        assert (found.latitude, found.longitude) == (52.4064, 16.9252)

    def test_finds_a_name_spelled_without_diacritics(self, gazetteer: Gazetteer) -> None:
        assert gazetteer.lookup("poznan") is not None

    def test_falls_back_to_the_locality(self, gazetteer: Gazetteer) -> None:
        # The single most common real-world case: the same place written
        # bare in one record and with its full hierarchy in the next.
        found = gazetteer.lookup("Szczecinek, Województwo zachodniopomorskie, Polska")
        assert found is not None
        assert found.name == "Szczecinek"

    def test_the_locality_fallback_can_be_turned_off(self, gazetteer: Gazetteer) -> None:
        assert (
            gazetteer.lookup(
                "Szczecinek, Województwo zachodniopomorskie, Polska", fallback_to_locality=False
            )
            is None
        )

    def test_a_full_match_wins_over_a_locality_match(self) -> None:
        # Two entries whose localities collide: the more specific one must
        # not be shadowed by the shorter key.
        gazetteer = Gazetteer(
            [
                Place("Kraków, USA", 45.0, -93.0),
                Place("Kraków, Polska", 50.0647, 19.9450),
            ]
        )
        found = gazetteer.lookup("Kraków, Polska")
        assert found is not None
        assert found.name == "Kraków, Polska"

    def test_an_entry_stored_with_hierarchy_is_found_by_its_locality(self) -> None:
        gazetteer = Gazetteer([Place("Kraków, Polska", 50.0647, 19.9450)])
        found = gazetteer.lookup("Kraków")
        assert found is not None
        assert found.name == "Kraków, Polska"

    def test_an_ambiguous_locality_matches_nothing(self) -> None:
        # Two entries share the locality "Kraków". A bare "Kraków" could
        # mean either, so the fallback must decline rather than pick one.
        gazetteer = Gazetteer(
            [
                Place("Kraków, USA", 45.0, -93.0),
                Place("Kraków, Polska", 50.0647, 19.9450),
            ]
        )
        assert gazetteer.lookup("Kraków") is None

    def test_an_exact_entry_is_not_shadowed_by_an_ambiguous_locality(self) -> None:
        # "Szczecinek" is stored bare *and* with a hierarchy; the bare query
        # still has one exact answer and must get it.
        gazetteer = Gazetteer(
            [
                Place("Szczecinek", 53.7089, 16.6947),
                Place("Szczecinek, Pomorze Zachodnie, Polska", 53.7090, 16.6948),
            ]
        )
        found = gazetteer.lookup("Szczecinek")
        assert found is not None
        assert found.name == "Szczecinek"

    def test_siblings_under_one_head_do_not_match_each_other(self) -> None:
        # From the Piast file: three Poor Clares convents whose names all
        # begin "klasztor klarysek". Matching on the first component alone
        # gave the Zawichost one Budapest's coordinates -- a wrong dot on
        # the map, which is worse than a missing one. The rule is that one
        # name has to be a hierarchical *prefix* of the other, and these
        # two diverge at the second component.
        gazetteer = Gazetteer([Place("klasztor klarysek, Budapeszt", 47.54, 19.04)])
        assert gazetteer.lookup("klasztor klarysek, Zawichost") is None

    def test_a_deeper_name_still_matches_a_shorter_one(self) -> None:
        gazetteer = Gazetteer([Place("Szczecinek", 53.7089, 16.6947)])
        written = "Szczecinek, gmina Szczecinek, Pomorze Zachodnie, Polska"
        assert gazetteer.lookup(written) is not None

    def test_divergence_below_a_shared_prefix_is_not_a_match(self) -> None:
        gazetteer = Gazetteer([Place("Nowa Wieś, Kalisz, Polska", 51.7, 18.0)])
        assert gazetteer.lookup("Nowa Wieś, Płock, Polska") is None

    def test_an_unknown_place_is_none_not_an_error(self, gazetteer: Gazetteer) -> None:
        assert gazetteer.lookup("Atlantyda") is None

    def test_an_empty_name_never_matches(self, gazetteer: Gazetteer) -> None:
        # Every place_key() of a blank string is "", and matching those to
        # each other would put unrelated records on one dot.
        assert gazetteer.lookup("") is None
        assert gazetteer.lookup("  ") is None


class TestContainer:
    """Gazetteer as a collection."""

    def test_length_counts_entries(self) -> None:
        assert len(Gazetteer([Place("A", 1.0, 1.0), Place("B", 2.0, 2.0)])) == 2

    def test_empty_by_default(self) -> None:
        assert len(Gazetteer()) == 0

    def test_membership_uses_the_normalized_key(self) -> None:
        gazetteer = Gazetteer([Place("Poznań", 52.4064, 16.9252)])
        assert "poznan" in gazetteer
        assert "Atlantyda" not in gazetteer

    def test_iteration_yields_places_sorted_by_name(self) -> None:
        gazetteer = Gazetteer([Place("Zabrze", 50.3, 18.7), Place("Aleksandrów", 51.9, 19.3)])
        assert [place.name for place in gazetteer] == ["Aleksandrów", "Zabrze"]

    def test_add_creates_an_entry(self) -> None:
        gazetteer = Gazetteer()
        gazetteer.add("Płock", 52.5463, 19.7065)
        assert gazetteer.lookup("Płock") is not None

    def test_add_overwrites_an_equivalent_key(self) -> None:
        # Explicitly re-adding is how a hand-checked coordinate replaces a
        # geocoded guess, so it must win rather than raise.
        gazetteer = Gazetteer([Place("Poznań", 0.0, 0.0, source="nominatim")])
        gazetteer.add("poznan", 52.4064, 16.9252, source="manual")
        found = gazetteer.lookup("Poznań")
        assert found is not None
        assert (found.latitude, found.source) == (52.4064, "manual")
        assert len(gazetteer) == 1

    def test_add_rejects_impossible_coordinates(self) -> None:
        with pytest.raises(ValueError, match="latitude"):
            Gazetteer().add("X", 91.0, 0.0)

    def test_constructing_from_duplicate_keys_is_an_error(self) -> None:
        # Two rows claiming different coordinates for one place is a broken
        # gazetteer; picking one silently would be guessing.
        with pytest.raises(ValueError, match="duplicate"):
            Gazetteer([Place("Poznań", 52.4, 16.9), Place("poznan", 0.0, 0.0)])

    def test_duplicate_keys_with_identical_coordinates_are_still_an_error(self) -> None:
        with pytest.raises(ValueError, match="duplicate"):
            Gazetteer([Place("Poznań", 52.4, 16.9), Place("Poznań", 52.4, 16.9)])


class TestMissing:
    """Which names still need coordinates, most frequent first."""

    @pytest.fixture
    def gazetteer(self) -> Gazetteer:
        return Gazetteer([Place("Poznań", 52.4064, 16.9252)])

    def test_reports_unknown_names_with_counts(self, gazetteer: Gazetteer) -> None:
        names = ["Kalisz", "Poznań", "Kalisz", "Płock"]
        assert gazetteer.missing(names) == [("Kalisz", 2), ("Płock", 1)]

    def test_orders_by_count_then_name(self, gazetteer: Gazetteer) -> None:
        names = ["B", "B", "A", "A", "C"]
        assert gazetteer.missing(names) == [("A", 2), ("B", 2), ("C", 1)]

    def test_variant_spellings_of_one_missing_place_are_one_entry(
        self, gazetteer: Gazetteer
    ) -> None:
        # Otherwise the report would send someone geocoding the same
        # village three times.
        names = ["Giedlarowa", "GIedlarowa,  Polska", "giedlarowa"]
        missing = gazetteer.missing(names)
        assert len(missing) == 1
        assert missing[0][1] == 3

    def test_reports_the_most_frequent_spelling_as_the_label(
        self, gazetteer: Gazetteer
    ) -> None:
        names = ["GIedlarowa,  Polska", "Giedlarowa", "Giedlarowa"]
        assert gazetteer.missing(names)[0][0] == "Giedlarowa"

    def test_siblings_under_one_head_are_counted_separately(
        self, gazetteer: Gazetteer
    ) -> None:
        # The other half of the convent bug: reported as one place, the
        # worklist would say "geocode this once" and leave two of the
        # three silently wrong.
        names = [
            "klasztor klarysek, Budapeszt",
            "klasztor klarysek, Zawichost",
            "klasztor klarysek, Wrocław",
        ]
        assert len(gazetteer.missing(names)) == 3

    def test_a_shorter_name_still_absorbs_its_longer_spelling(
        self, gazetteer: Gazetteer
    ) -> None:
        names = ["Szczecinek", "Szczecinek, Pomorze Zachodnie, Polska", "Szczecinek"]
        assert gazetteer.missing(names) == [("Szczecinek", 3)]

    def test_known_names_are_absent_however_spelled(self, gazetteer: Gazetteer) -> None:
        assert gazetteer.missing(["poznan", "Poznań, Polska"]) == []

    def test_blank_names_are_ignored(self, gazetteer: Gazetteer) -> None:
        assert gazetteer.missing(["", "   ", "Kalisz"]) == [("Kalisz", 1)]

    def test_no_names_gives_no_report(self, gazetteer: Gazetteer) -> None:
        assert gazetteer.missing([]) == []


class TestCsvRoundTrip:
    """Loading and saving the file that gets committed to a repository."""

    def test_round_trip_preserves_entries(self, tmp_path: Path) -> None:
        original = Gazetteer(
            [
                Place("Poznań", 52.4064, 16.9252, source="manual"),
                Place("Kraków, Polska", 50.0647, 19.9450, source="nominatim"),
            ]
        )
        path = tmp_path / "gazetteer.csv"
        original.save(path)
        assert list(Gazetteer.load(path)) == list(original)

    def test_saved_rows_are_sorted_so_diffs_stay_small(self, tmp_path: Path) -> None:
        path = tmp_path / "gazetteer.csv"
        Gazetteer([Place("Zabrze", 50.3, 18.7), Place("Aleksandrów", 51.9, 19.3)]).save(path)
        rows = path.read_text(encoding="utf-8").splitlines()
        assert rows[0] == "name,latitude,longitude,source"
        assert rows[1].startswith("Aleksandrów")
        assert rows[2].startswith("Zabrze")

    def test_saved_file_is_utf8(self, tmp_path: Path) -> None:
        path = tmp_path / "gazetteer.csv"
        Gazetteer([Place("Łódź", 51.7592, 19.4560)]).save(path)
        assert "Łódź" in path.read_text(encoding="utf-8")

    def test_source_defaults_to_manual(self, tmp_path: Path) -> None:
        path = tmp_path / "gazetteer.csv"
        Gazetteer([Place("Poznań", 52.4064, 16.9252)]).save(path)
        assert path.read_text(encoding="utf-8").splitlines()[1].endswith("manual")

    def test_loading_a_header_only_file_gives_an_empty_gazetteer(self, tmp_path: Path) -> None:
        path = tmp_path / "gazetteer.csv"
        path.write_text("name,latitude,longitude,source\n", encoding="utf-8")
        assert len(Gazetteer.load(path)) == 0

    def test_loading_an_empty_file_is_an_error(self, tmp_path: Path) -> None:
        path = tmp_path / "gazetteer.csv"
        path.write_text("", encoding="utf-8")
        with pytest.raises(ValueError, match="header"):
            Gazetteer.load(path)

    def test_a_wrong_header_is_an_error(self, tmp_path: Path) -> None:
        path = tmp_path / "gazetteer.csv"
        path.write_text("place,lat,lon\nPoznań,52.4,16.9\n", encoding="utf-8")
        with pytest.raises(ValueError, match="header"):
            Gazetteer.load(path)

    def test_the_source_column_may_be_omitted(self, tmp_path: Path) -> None:
        # Hand-written gazetteers are the expected case; requiring a
        # provenance column would make the simplest file invalid.
        path = tmp_path / "gazetteer.csv"
        path.write_text("name,latitude,longitude\nPoznań,52.4064,16.9252\n", encoding="utf-8")
        loaded = Gazetteer.load(path)
        found = loaded.lookup("Poznań")
        assert found is not None
        assert found.source == "manual"

    def test_a_non_numeric_coordinate_reports_its_line(self, tmp_path: Path) -> None:
        path = tmp_path / "gazetteer.csv"
        path.write_text(
            "name,latitude,longitude,source\n"
            "Poznań,52.4064,16.9252,manual\nKalisz,north,18.1,manual\n",
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="line 3"):
            Gazetteer.load(path)

    def test_an_out_of_range_coordinate_reports_its_line(self, tmp_path: Path) -> None:
        path = tmp_path / "gazetteer.csv"
        path.write_text(
            "name,latitude,longitude,source\nPoznań,152.4064,16.9252,manual\n",
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="line 2"):
            Gazetteer.load(path)

    def test_a_short_row_reports_its_line(self, tmp_path: Path) -> None:
        path = tmp_path / "gazetteer.csv"
        path.write_text("name,latitude,longitude,source\nPoznań,52.4064\n", encoding="utf-8")
        with pytest.raises(ValueError, match="line 2"):
            Gazetteer.load(path)

    def test_duplicate_rows_report_the_second_line(self, tmp_path: Path) -> None:
        path = tmp_path / "gazetteer.csv"
        path.write_text(
            "name,latitude,longitude,source\nPoznań,52.4,16.9,manual\npoznan,0.0,0.0,manual\n",
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="duplicate"):
            Gazetteer.load(path)

    def test_a_name_containing_a_comma_survives_the_round_trip(self, tmp_path: Path) -> None:
        # Every hierarchical PLAC value has commas in it, so this is the
        # normal case rather than an exotic one.
        path = tmp_path / "gazetteer.csv"
        Gazetteer([Place("Kolegiata św. Pawła Apostoła, Kalisz", 51.76, 18.09)]).save(path)
        assert Gazetteer.load(path).lookup("Kolegiata św. Pawła Apostoła, Kalisz") is not None

    def test_blank_lines_are_skipped(self, tmp_path: Path) -> None:
        path = tmp_path / "gazetteer.csv"
        path.write_text(
            "name,latitude,longitude,source\n\nPoznań,52.4064,16.9252,manual\n\n",
            encoding="utf-8",
        )
        assert len(Gazetteer.load(path)) == 1
