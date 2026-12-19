"""Tests for piast.matching.tokens: order-preserving name-token subset matching."""

from __future__ import annotations

from piast.matching.tokens import is_name_subset


class TestIsNameSubsetBasic:
    def test_classic_middle_name_example(self) -> None:
        # The motivating case: "Jan Odonic" is a subset of
        # "Jan Maria Odonic" with "Maria" skipped in between.
        assert is_name_subset("Jan Odonic", "Jan Maria Odonic") is True

    def test_identical_names(self) -> None:
        assert is_name_subset("Jan Odonic", "Jan Odonic") is True

    def test_superset_is_not_a_subset_of_the_smaller_name(self) -> None:
        assert is_name_subset("Jan Maria Odonic", "Jan Odonic") is False

    def test_missing_token_fails(self) -> None:
        assert is_name_subset("Jan Maria Odonic", "Jan Anna Odonic") is False


class TestIsNameSubsetOrdering:
    def test_wrong_relative_order_fails(self) -> None:
        assert is_name_subset("Odonic Jan", "Jan Maria Odonic") is False

    def test_tokens_must_be_a_subsequence_not_just_a_subset(self) -> None:
        # Both "Jan" and "Odonic" are present in the candidate but out of
        # order relative to each other in the query.
        assert is_name_subset("Odonic Maria Jan", "Jan Maria Odonic") is False


class TestIsNameSubsetNormalizationOfWhitespaceAndCase:
    def test_case_insensitive(self) -> None:
        assert is_name_subset("jan odonic", "Jan Maria Odonic") is True

    def test_repeated_whitespace_is_collapsed(self) -> None:
        assert is_name_subset("Jan   Odonic", "Jan Maria Odonic") is True


class TestIsNameSubsetRepeatedTokens:
    def test_repeated_token_in_query_matched_against_repeated_candidate_tokens(self) -> None:
        assert is_name_subset("Jan Jan", "Jan Maria Jan Odonic") is True

    def test_repeated_token_in_query_fails_without_enough_repeats_in_candidate(self) -> None:
        assert is_name_subset("Jan Jan", "Jan Maria Odonic") is False


class TestIsNameSubsetGedcomNameFormat:
    """A GEDCOM NAME value marks the surname with slashes: ``Jan /Odonic/``.

    This is the form ``Individual.name.value`` actually returns, so the
    slashes must not defeat token matching.
    """

    def test_slashed_surname_matches_unslashed_query(self) -> None:
        assert is_name_subset("Jan Odonic", "Jan Maria /Odonic/") is True

    def test_both_sides_slashed(self) -> None:
        assert is_name_subset("Jan /Odonic/", "Jan Maria /Odonic/") is True

    def test_slashes_do_not_merge_adjacent_tokens(self) -> None:
        # Stripping slashes must not turn "/Maria Odonic/" into one token,
        # nor let a wrong surname through.
        assert is_name_subset("Jan Mieszkowic", "Jan Maria /Odonic/") is False

    def test_surname_only_query(self) -> None:
        assert is_name_subset("Odonic", "Jan Maria /Odonic/") is True


class TestIsNameSubsetDiacriticFolding:
    def test_folds_polish_diacritics_by_default(self) -> None:
        assert is_name_subset("Wladyslaw", "Władysław Łokietek") is True

    def test_folding_applies_to_both_sides(self) -> None:
        assert is_name_subset("Władysław", "Wladyslaw Lokietek") is True

    def test_folding_can_be_disabled(self) -> None:
        assert is_name_subset("Wladyslaw", "Władysław Łokietek", fold_diacritics=False) is False

    def test_folding_does_not_collapse_genuinely_different_names(self) -> None:
        assert is_name_subset("Wladyslaw", "Bolesław Chrobry") is False


class TestIsNameSubsetEmptyInputs:
    def test_empty_query_is_vacuously_a_subset(self) -> None:
        assert is_name_subset("", "Jan Maria Odonic") is True

    def test_empty_candidate_with_nonempty_query_fails(self) -> None:
        assert is_name_subset("Jan", "") is False

    def test_both_empty(self) -> None:
        assert is_name_subset("", "") is True
