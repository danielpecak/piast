"""Tests for piast.geo.geocode — filling a gazetteer from an online service.

No test here touches the network: ``fetch`` is injected, which is also
the reason it is a parameter at all.
"""

from __future__ import annotations

import json
from urllib.parse import parse_qs, urlsplit

import pytest

from piast.geo.gazetteer import Gazetteer, Place
from piast.geo.geocode import NOMINATIM_ENDPOINT, geocode


class FakeService:
    """A stand-in for Nominatim that records what it was asked.

    Answers are keyed by the *decoded* query, so a test can name a place
    the way a GEDCOM does rather than the way a URL does.
    """

    def __init__(self, answers: dict[str, object] | None = None) -> None:
        self.answers = answers or {}
        self.urls: list[str] = []
        self.queries: list[str] = []
        self.user_agents: list[str] = []

    def __call__(self, url: str, user_agent: str) -> str:
        self.urls.append(url)
        self.user_agents.append(user_agent)
        query = parse_qs(urlsplit(url).query).get("q", [""])[0]
        self.queries.append(query)
        answer = self.answers.get(query)
        if answer is None:
            return "[]"
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, str):
            return answer
        return json.dumps(answer)


def hit(latitude: float, longitude: float, display_name: str = "somewhere") -> list[dict[str, str]]:
    """One result in Nominatim's shape."""
    return [{"lat": str(latitude), "lon": str(longitude), "display_name": display_name}]


class Clock:
    """Records the pauses that a real run would have slept through."""

    def __init__(self) -> None:
        self.pauses: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.pauses.append(seconds)


class TestPolicy:
    """The service's published rules, enforced rather than documented."""

    def test_a_blank_user_agent_is_refused(self) -> None:
        # Nominatim's usage policy requires an identifying User-Agent, and
        # a library hardcoding their endpoint should not help break it.
        with pytest.raises(ValueError, match="user_agent"):
            geocode(["Kalisz"], Gazetteer(), user_agent="  ", fetch=FakeService())

    def test_the_user_agent_reaches_the_service(self) -> None:
        service = FakeService()
        geocode(
            ["Kalisz"],
            Gazetteer(),
            user_agent="piast-tests/1.0",
            fetch=service,
            sleep=Clock(),
        )
        assert service.user_agents == ["piast-tests/1.0"]

    def test_the_public_endpoint_refuses_a_delay_under_one_second(self) -> None:
        with pytest.raises(ValueError, match="delay"):
            geocode(
                ["Kalisz"],
                Gazetteer(),
                user_agent="piast-tests/1.0",
                fetch=FakeService(),
                delay=0.1,
            )

    def test_a_private_endpoint_may_use_any_delay(self) -> None:
        # The one-request-per-second rule belongs to the public service,
        # not to a Nominatim someone runs themselves.
        service = FakeService({"Kalisz": hit(51.76, 18.09)})
        result = geocode(
            ["Kalisz"],
            Gazetteer(),
            user_agent="piast-tests/1.0",
            fetch=service,
            sleep=Clock(),
            delay=0.0,
            endpoint="http://localhost:8080/search",
        )
        assert len(result.added) == 1

    def test_pauses_between_requests_but_not_before_the_first(self) -> None:
        clock = Clock()
        service = FakeService({"A": hit(1.0, 1.0), "B": hit(2.0, 2.0), "C": hit(3.0, 3.0)})
        geocode(
            ["A", "B", "C"],
            Gazetteer(),
            user_agent="piast-tests/1.0",
            fetch=service,
            sleep=clock,
        )
        assert clock.pauses == [1.0, 1.0]

    def test_the_default_endpoint_is_the_public_one(self) -> None:
        service = FakeService()
        geocode(["Kalisz"], Gazetteer(), user_agent="u/1", fetch=service, sleep=Clock())
        assert service.urls[0].startswith(NOMINATIM_ENDPOINT)


class TestSuccess:
    """What a found place does to the gazetteer."""

    def test_adds_the_coordinate(self) -> None:
        gazetteer = Gazetteer()
        service = FakeService({"Kalisz": hit(51.7611, 18.0910)})
        geocode(["Kalisz"], gazetteer, user_agent="u/1", fetch=service, sleep=Clock())
        found = gazetteer.lookup("Kalisz")
        assert found is not None
        assert (found.latitude, found.longitude) == (51.7611, 18.0910)

    def test_records_the_service_as_the_source(self) -> None:
        # So that a later reader can tell a machine's answer from a
        # checked one -- "katedra poznańska" is exactly the kind of entry
        # that needs revisiting.
        gazetteer = Gazetteer()
        geocode(
            ["Kalisz"],
            gazetteer,
            user_agent="u/1",
            fetch=FakeService({"Kalisz": hit(51.76, 18.09)}),
            sleep=Clock(),
        )
        found = gazetteer.lookup("Kalisz")
        assert found is not None
        assert found.source == "nominatim"

    def test_the_gazetteer_is_mutated_in_place(self) -> None:
        gazetteer = Gazetteer([Place("Poznań", 52.4064, 16.9252)])
        geocode(
            ["Kalisz"],
            gazetteer,
            user_agent="u/1",
            fetch=FakeService({"Kalisz": hit(51.76, 18.09)}),
            sleep=Clock(),
        )
        assert len(gazetteer) == 2

    def test_the_query_is_url_encoded(self) -> None:
        service = FakeService()
        geocode(
            ["Kolegiata św. Pawła, Kalisz"],
            Gazetteer(),
            user_agent="u/1",
            fetch=service,
            sleep=Clock(),
        )
        assert " " not in service.urls[0]
        assert "Kalisz" in service.urls[0]

    def test_only_the_first_result_is_used(self) -> None:
        answers = hit(51.76, 18.09) + hit(0.0, 0.0)
        gazetteer = Gazetteer()
        geocode(
            ["Kalisz"],
            gazetteer,
            user_agent="u/1",
            fetch=FakeService({"Kalisz": answers}),
            sleep=Clock(),
        )
        found = gazetteer.lookup("Kalisz")
        assert found is not None
        assert found.latitude == 51.76


class TestWorklist:
    """Which names get asked about, and in what order."""

    def test_a_name_already_in_the_gazetteer_is_not_requested(self) -> None:
        service = FakeService()
        gazetteer = Gazetteer([Place("Poznań", 52.4064, 16.9252)])
        geocode(["Poznań"], gazetteer, user_agent="u/1", fetch=service, sleep=Clock())
        assert service.urls == []

    def test_a_variant_spelling_of_a_known_place_is_not_requested(self) -> None:
        service = FakeService()
        gazetteer = Gazetteer([Place("Poznań", 52.4064, 16.9252)])
        geocode(
            ["poznan", "Poznań, Polska"],
            gazetteer,
            user_agent="u/1",
            fetch=service,
            sleep=Clock(),
        )
        assert service.urls == []

    def test_repeated_names_cost_one_request(self) -> None:
        service = FakeService({"Kalisz": hit(51.76, 18.09)})
        geocode(
            ["Kalisz"] * 40,
            Gazetteer(),
            user_agent="u/1",
            fetch=service,
            sleep=Clock(),
        )
        assert len(service.urls) == 1

    def test_the_most_common_place_is_asked_about_first(self) -> None:
        # Matters because `limit` exists: cutting a 1295-place run short
        # should leave the rarest places undone, not an arbitrary set.
        service = FakeService()
        geocode(
            ["Rzadkie", "Częste", "Częste", "Częste"],
            Gazetteer(),
            user_agent="u/1",
            fetch=service,
            sleep=Clock(),
        )
        assert service.queries[0] == "Częste"

    def test_limit_caps_the_number_of_requests(self) -> None:
        service = FakeService()
        result = geocode(
            ["A", "A", "B", "C"],
            Gazetteer(),
            user_agent="u/1",
            fetch=service,
            sleep=Clock(),
            limit=1,
        )
        assert len(service.urls) == 1
        assert sorted(result.not_requested) == ["B", "C"]

    def test_nothing_left_over_is_reported_when_the_limit_is_not_reached(self) -> None:
        result = geocode(
            ["A"],
            Gazetteer(),
            user_agent="u/1",
            fetch=FakeService({"A": hit(1.0, 1.0)}),
            sleep=Clock(),
            limit=10,
        )
        assert result.not_requested == []

    def test_blank_names_are_ignored(self) -> None:
        service = FakeService()
        geocode(["", "   "], Gazetteer(), user_agent="u/1", fetch=service, sleep=Clock())
        assert service.urls == []

    def test_no_names_makes_no_requests(self) -> None:
        service = FakeService()
        result = geocode([], Gazetteer(), user_agent="u/1", fetch=service, sleep=Clock())
        assert service.urls == []
        assert (result.added, result.not_found, result.errors) == ([], [], [])


class TestFailure:
    """Everything the service can do other than answer."""

    def test_an_empty_answer_is_reported_as_not_found(self) -> None:
        gazetteer = Gazetteer()
        result = geocode(
            ["Atlantyda"],
            gazetteer,
            user_agent="u/1",
            fetch=FakeService(),
            sleep=Clock(),
        )
        assert result.not_found == ["Atlantyda"]
        assert len(gazetteer) == 0

    def test_a_network_error_is_reported_not_raised(self) -> None:
        result = geocode(
            ["Kalisz"],
            Gazetteer(),
            user_agent="u/1",
            fetch=FakeService({"Kalisz": OSError("connection reset")}),
            sleep=Clock(),
        )
        assert len(result.errors) == 1
        assert result.errors[0][0] == "Kalisz"
        assert "connection reset" in result.errors[0][1]

    def test_one_failure_does_not_stop_the_run(self) -> None:
        # A run over hundreds of places must not lose the ones it already
        # resolved because the last one timed out.
        gazetteer = Gazetteer()
        service = FakeService(
            {"Kalisz": OSError("timed out"), "Płock": hit(52.5463, 19.7065)}
        )
        result = geocode(
            ["Kalisz", "Płock"],
            gazetteer,
            user_agent="u/1",
            fetch=service,
            sleep=Clock(),
        )
        assert len(result.added) == 1
        assert len(result.errors) == 1
        assert gazetteer.lookup("Płock") is not None

    def test_unparsable_json_is_an_error(self) -> None:
        result = geocode(
            ["Kalisz"],
            Gazetteer(),
            user_agent="u/1",
            fetch=FakeService({"Kalisz": "<html>rate limited</html>"}),
            sleep=Clock(),
        )
        assert len(result.errors) == 1

    def test_a_result_missing_coordinates_is_an_error(self) -> None:
        result = geocode(
            ["Kalisz"],
            Gazetteer(),
            user_agent="u/1",
            fetch=FakeService({"Kalisz": [{"display_name": "Kalisz"}]}),
            sleep=Clock(),
        )
        assert len(result.errors) == 1

    def test_a_non_numeric_coordinate_is_an_error(self) -> None:
        result = geocode(
            ["Kalisz"],
            Gazetteer(),
            user_agent="u/1",
            fetch=FakeService({"Kalisz": [{"lat": "north", "lon": "18.0"}]}),
            sleep=Clock(),
        )
        assert len(result.errors) == 1

    def test_an_out_of_range_coordinate_is_an_error(self) -> None:
        gazetteer = Gazetteer()
        result = geocode(
            ["Kalisz"],
            gazetteer,
            user_agent="u/1",
            fetch=FakeService({"Kalisz": hit(151.76, 18.09)}),
            sleep=Clock(),
        )
        assert len(result.errors) == 1
        assert len(gazetteer) == 0

    def test_an_answer_that_is_not_a_list_is_an_error(self) -> None:
        result = geocode(
            ["Kalisz"],
            Gazetteer(),
            user_agent="u/1",
            fetch=FakeService({"Kalisz": {"error": "unauthorized"}}),
            sleep=Clock(),
        )
        assert len(result.errors) == 1
