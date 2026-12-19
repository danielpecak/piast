"""Tests for piast.matching.similarity: sequence ratio and Jaro/Jaro-Winkler.

The Jaro/Jaro-Winkler reference values are the classic MARTHA/MARHTA and
DIXON/DICKSONX examples published in the algorithm's literature — pinned
here as exact expected values (not just sanity checks) since the formula
has several easy-to-miswire pieces (match window, transposition counting,
prefix cap).
"""

from __future__ import annotations

import pytest

from piast.matching.similarity import jaro_similarity, jaro_winkler, sequence_ratio


class TestSequenceRatio:
    def test_identical_strings(self) -> None:
        assert sequence_ratio("Odonic", "Odonic") == 1.0

    def test_completely_disjoint_strings(self) -> None:
        assert sequence_ratio("abc", "xyz") == 0.0

    def test_both_empty(self) -> None:
        assert sequence_ratio("", "") == 1.0

    def test_one_empty(self) -> None:
        assert sequence_ratio("abc", "") == 0.0

    def test_symmetric(self) -> None:
        assert sequence_ratio("Odonic", "Odonnic") == sequence_ratio("Odonnic", "Odonic")

    def test_matches_stdlib_difflib_directly(self) -> None:
        import difflib

        a, b = "Sandomierski", "Sandomiersky"
        assert sequence_ratio(a, b) == difflib.SequenceMatcher(None, a, b).ratio()


class TestJaroSimilarity:
    def test_identical_strings(self) -> None:
        assert jaro_similarity("MARTHA", "MARTHA") == 1.0

    def test_no_common_characters(self) -> None:
        assert jaro_similarity("ABC", "XYZ") == 0.0

    def test_both_empty(self) -> None:
        assert jaro_similarity("", "") == 1.0

    def test_one_empty(self) -> None:
        assert jaro_similarity("ABC", "") == 0.0

    def test_martha_marhta(self) -> None:
        assert jaro_similarity("MARTHA", "MARHTA") == pytest.approx(0.9444444444, abs=1e-9)

    def test_dixon_dicksonx(self) -> None:
        assert jaro_similarity("DIXON", "DICKSONX") == pytest.approx(0.7666666667, abs=1e-9)

    def test_symmetric(self) -> None:
        assert jaro_similarity("DIXON", "DICKSONX") == jaro_similarity("DICKSONX", "DIXON")


class TestJaroWinkler:
    def test_identical_strings(self) -> None:
        assert jaro_winkler("MARTHA", "MARTHA") == 1.0

    def test_martha_marhta(self) -> None:
        assert jaro_winkler("MARTHA", "MARHTA") == pytest.approx(0.9611111111, abs=1e-9)

    def test_dixon_dicksonx(self) -> None:
        assert jaro_winkler("DIXON", "DICKSONX") == pytest.approx(0.8133333333, abs=1e-9)

    def test_no_common_prefix_equals_plain_jaro(self) -> None:
        assert jaro_winkler("ABCD", "BCDA") == jaro_similarity("ABCD", "BCDA")

    def test_common_prefix_longer_than_four_is_capped(self) -> None:
        # Common prefix here is "ABCDE" (5 chars), but the Winkler boost
        # only credits the first 4.
        a, b = "ABCDEFG", "ABCDEXG"
        base = jaro_similarity(a, b)
        assert jaro_winkler(a, b) == pytest.approx(base + 4 * 0.1 * (1 - base), abs=1e-9)

    def test_zero_prefix_scale_equals_plain_jaro(self) -> None:
        assert jaro_winkler("MARTHA", "MARHTA", prefix_scale=0.0) == jaro_similarity(
            "MARTHA", "MARHTA"
        )


class TestJaroWinklerBounds:
    """The result must stay in [0, 1] for *any* accepted prefix_scale.

    Testing this with identical strings would be vacuous: there
    ``jaro == 1.0``, so the boost term ``p * (1 - jaro)`` is zero by
    construction and no scale could ever push the result over 1. These
    cases all use strings with a long common prefix but ``jaro < 1``,
    which is where an unbounded formula actually overshoots.
    """

    def test_large_prefix_scale_does_not_exceed_one(self) -> None:
        assert jaro_winkler("ABCDX", "ABCDY", prefix_scale=1.0) <= 1.0

    def test_moderately_large_prefix_scale_does_not_exceed_one(self) -> None:
        assert jaro_winkler("MARTHA", "MARHTA", prefix_scale=0.5) <= 1.0

    def test_never_negative(self) -> None:
        assert jaro_winkler("ABC", "XYZ") >= 0.0

    def test_rejects_negative_prefix_scale(self) -> None:
        with pytest.raises(ValueError):
            jaro_winkler("MARTHA", "MARHTA", prefix_scale=-0.1)

    def test_standard_scale_still_matches_the_published_value(self) -> None:
        # The clamp must not perturb ordinary results.
        assert jaro_winkler("MARTHA", "MARHTA") == pytest.approx(0.9611111111, abs=1e-9)
