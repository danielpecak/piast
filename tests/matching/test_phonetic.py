"""Tests for piast.matching.phonetic: Daitch-Mokotoff Soundex.

Reference codes below are cross-checked against the published JewishGen
worked examples and the Apache Commons Codec reference rule table (the
de facto industry-standard implementation), not invented by hand — this
algorithm's coding chart is easy to get subtly wrong, so every non-trivial
case here pins a verified expected value rather than just checking
"doesn't crash".
"""

from __future__ import annotations

from piast.matching.phonetic import daitch_mokotoff


class TestDaitchMokotoffKnownExamples:
    def test_golden(self) -> None:
        assert daitch_mokotoff("Golden") == {"583600"}

    def test_haber(self) -> None:
        assert daitch_mokotoff("Haber") == {"579000"}

    def test_manheim(self) -> None:
        # Exercises: H before a vowel (code 5), and the "EI" diphthong
        # being silent (no code) since it isn't followed by another vowel.
        assert daitch_mokotoff("Manheim") == {"665600"}

    def test_lewinsky(self) -> None:
        assert daitch_mokotoff("Lewinsky") == {"876450"}

    def test_szlamawicz(self) -> None:
        # Exercises the fixed (non-branching) "sz" and "cz" digraphs.
        assert daitch_mokotoff("Szlamawicz") == {"486740"}


class TestDaitchMokotoffBranching:
    def test_peters_branches_on_ambiguous_rs(self) -> None:
        # "rs" is ambiguous: it can code as "4" (one sound) or "94" (two
        # separate sounds), producing two valid results.
        assert daitch_mokotoff("Peters") == {"739400", "734000"}

    def test_auerbach_branches_on_ambiguous_ch(self) -> None:
        # "ch" is ambiguous between code 4 and code 5.
        assert daitch_mokotoff("Auerbach") == {"097500", "097400"}


class TestDaitchMokotoffCollapsing:
    def test_adjacent_same_code_letters_collapse(self) -> None:
        # TOPF: P and F are adjacent letters that both code to 7; they
        # collapse into a single "7" rather than "77".
        assert daitch_mokotoff("Topf") == {"370000"}

    def test_mn_is_exempt_from_collapsing(self) -> None:
        # M and N both code to 6, but the spec explicitly carves out "mn"
        # (and "nm") as always coding to "66", never collapsing to "6".
        assert daitch_mokotoff("Amnon") == {"066600"}

    def test_collapsing_does_not_cross_a_coded_vowel(self) -> None:
        # In "Manheim" the M...N are separated by "a" (uncoded, but still
        # a letter in between) so they must NOT collapse into one "6".
        assert daitch_mokotoff("Manheim") == {"665600"}


class TestDaitchMokotoffPositionalRules:
    def test_h_is_silent_at_the_end_of_a_word(self) -> None:
        # H only codes at word-start or before a vowel; trailing H (not
        # part of "ch") contributes nothing.
        assert daitch_mokotoff("Sarah") == {"490000"}


class TestDaitchMokotoffNormalization:
    def test_case_insensitive(self) -> None:
        assert daitch_mokotoff("PETERS") == daitch_mokotoff("peters")

    def test_polish_diacritics_fold_to_their_base_letter(self) -> None:
        assert daitch_mokotoff("Łukasz") == daitch_mokotoff("Lukasz")

    def test_multi_word_name_is_treated_as_one_word(self) -> None:
        assert daitch_mokotoff("Ben Aron") == daitch_mokotoff("Benaron")


class TestDaitchMokotoffEdgeCases:
    def test_empty_string_codes_to_all_zeros(self) -> None:
        assert daitch_mokotoff("") == {"000000"}

    def test_result_codes_are_always_six_digits(self) -> None:
        for code in daitch_mokotoff("Auerbach"):
            assert len(code) == 6
            assert code.isdigit()
