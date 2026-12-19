"""Tests for piast.matching.normalize: diacritics, gendered surnames, Latin given names."""

from __future__ import annotations

from piast.matching.normalize import (
    normalize_latin_given_name,
    normalize_surname_gender,
    strip_polish_diacritics,
)


class TestStripPolishDiacritics:
    def test_all_lowercase_diacritics(self) -> None:
        assert strip_polish_diacritics("ąćęłńóśźż") == "acelnoszz"

    def test_all_uppercase_diacritics(self) -> None:
        assert strip_polish_diacritics("ĄĆĘŁŃÓŚŹŻ") == "ACELNOSZZ"

    def test_word_with_diacritics(self) -> None:
        assert strip_polish_diacritics("Łukasz Wąż") == "Lukasz Waz"

    def test_ascii_text_is_unchanged(self) -> None:
        assert strip_polish_diacritics("Sandomierski") == "Sandomierski"

    def test_non_polish_diacritics_are_left_alone(self) -> None:
        # Scope is Polish diacritics only; French/German accents are out of
        # scope and pass through untouched.
        assert strip_polish_diacritics("café") == "café"

    def test_punctuation_and_digits_preserved(self) -> None:
        assert strip_polish_diacritics("ul. Świętokrzyska 5") == "ul. Swietokrzyska 5"

    def test_empty_string(self) -> None:
        assert strip_polish_diacritics("") == ""


class TestNormalizeSurnameGenderAdjectival:
    def test_ski_ska(self) -> None:
        assert normalize_surname_gender("Śląska") == "Śląski"

    def test_cki_cka(self) -> None:
        assert normalize_surname_gender("Salicka") == "Salicki"

    def test_dzki_dzka(self) -> None:
        assert normalize_surname_gender("Grudzka") == "Grudzki"

    def test_already_masculine_is_unchanged(self) -> None:
        assert normalize_surname_gender("Sandomierski") == "Sandomierski"

    def test_compound_stem_ending_in_ow_ska(self) -> None:
        assert normalize_surname_gender("Lewandowska") == "Lewandowski"


class TestNormalizeSurnameGenderLeavesRootSuffixFormsAlone:
    """The archaic wife/daughter forms (-owa/-ówna) are deliberately out of scope.

    Stripping them is not safely decidable without a lexicon: the same
    ending occurs in ordinary, gender-invariant surnames (Głowa, Podkowa,
    Krowa), where stripping produces garbage stems that collide with
    unrelated names. Losing the rare "Łokietkowa" -> "Łokietek" normalization
    is the cheaper error for a matching library than mangling common
    surnames.
    """

    def test_wife_form_is_left_unchanged(self) -> None:
        assert normalize_surname_gender("Łokietkowa") == "Łokietkowa"

    def test_daughter_form_is_left_unchanged(self) -> None:
        assert normalize_surname_gender("Łokietkówna") == "Łokietkówna"

    def test_ordinary_surnames_ending_in_owa_are_not_mangled(self) -> None:
        # Regression: these are common Polish surnames, not gendered
        # forms — an earlier rule turned them into "Gl"/"Podk".
        for surname in ("Głowa", "Podkowa", "Mowa", "Krowa"):
            assert normalize_surname_gender(surname) == surname


class TestNormalizeSurnameGenderInvariant:
    def test_invariant_surname_is_unchanged(self) -> None:
        # "Babenberg" (a foreign surname) is the same for a woman and a man.
        assert normalize_surname_gender("Babenberg") == "Babenberg"

    def test_it_does_not_unify_different_lexical_stems(self) -> None:
        # "Sandomierski" (adjectival) and "Sandomierz" (the town it comes
        # from) are related but distinct names; this function normalizes
        # gender marking, not lexical family.
        assert normalize_surname_gender("Sandomierski") != normalize_surname_gender("Sandomierz")


class TestNormalizeSurnameGenderComposesWithDiacriticStripping:
    def test_adjectival_rule_still_applies_after_diacritics_are_stripped(self) -> None:
        # The two normalizers are documented as composable, so the
        # adjectival suffixes must not depend on Polish-specific letters.
        assert normalize_surname_gender(strip_polish_diacritics("Łęczycka")) == "Leczycki"
        assert normalize_surname_gender(strip_polish_diacritics("Wyszogrodzka")) == "Wyszogrodzki"


class TestNormalizeLatinGivenName:
    def test_known_latin_form(self) -> None:
        assert normalize_latin_given_name("Ioannes") == "Jan"

    def test_case_insensitive_lookup(self) -> None:
        assert normalize_latin_given_name("IOANNES") == "Jan"
        assert normalize_latin_given_name("ioannes") == "Jan"

    def test_another_known_form(self) -> None:
        assert normalize_latin_given_name("Josephus") == "Józef"

    def test_historical_equivalence(self) -> None:
        # Adalbertus is the standard Latin baptismal-record equivalent of
        # Wojciech, not a literal transliteration.
        assert normalize_latin_given_name("Adalbertus") == "Wojciech"

    def test_unknown_name_passes_through_unchanged(self) -> None:
        assert normalize_latin_given_name("Xerxes") == "Xerxes"

    def test_already_polish_name_passes_through_unchanged(self) -> None:
        assert normalize_latin_given_name("Jan") == "Jan"

    def test_empty_string(self) -> None:
        assert normalize_latin_given_name("") == ""
