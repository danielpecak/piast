"""Name normalization: Polish diacritics, gendered surname forms, Latin given names.

Three independent, narrowly-scoped normalizers — each handles one specific
spelling variation instead of one function trying to guess at all of them.
Callers compose the ones relevant to their data (e.g. run
``strip_polish_diacritics`` before ``piast.matching.phonetic.daitch_mokotoff``
if a source system doesn't preserve Polish letters).
"""

from __future__ import annotations

_DIACRITICS = str.maketrans(
    "ąćęłńóśźżĄĆĘŁŃÓŚŹŻ",
    "acelnoszzACELNOSZZ",
)


def strip_polish_diacritics(text: str) -> str:
    """Replaces Polish diacritic letters with their plain-Latin base letter.

    Scope is intentionally limited to the nine Polish diacritics (``ą ć ę
    ł ń ó ś ź ż`` and their uppercase forms) — accented letters from other
    languages (e.g. French ``café``) are left untouched, since this
    function's purpose is normalizing Polish-language genealogical data,
    not general Unicode transliteration.

    Args:
        text: Text that may contain Polish diacritics.

    Returns:
        ``text`` with any Polish diacritics replaced by their base Latin
        letter; everything else (including non-Polish accents,
        punctuation, digits) is unchanged.
    """
    return text.translate(_DIACRITICS)


_ADJECTIVAL_SUFFIXES = (("dzka", "dzki"), ("ska", "ski"), ("cka", "cki"))


def normalize_surname_gender(surname: str) -> str:
    """Normalizes a feminine adjectival Polish surname to its masculine form.

    Covers the adjectival pattern only — ``-ska``/``-cka``/``-dzka`` ->
    ``-ski``/``-cki``/``-dzki`` (e.g. ``"Śląska"`` -> ``"Śląski"``) —
    because that ending is unambiguously a gender marker.

    The archaic wife/daughter forms (``"Łokietkowa"``/``"Łokietkówna"`` ->
    ``"Łokietek"``) are deliberately **not** handled: ``-owa`` also ends
    plenty of ordinary, gender-invariant surnames (``"Głowa"``,
    ``"Podkowa"``, ``"Krowa"``), and stripping it there yields garbage
    stems that collide with unrelated names. Telling the two apart needs
    a lexicon, not a suffix rule, so for a matching library the safer
    error is to miss the rare inflected form rather than to corrupt
    common surnames.

    This does not unify names across lexical families — ``"Sandomierski"``
    and ``"Sandomierz"`` (a byname and the town it comes from) are related
    but distinct, and both are left as they are.

    Args:
        surname: A surname, in its usual capitalization.

    Returns:
        The masculine form if ``surname`` ends in a feminine adjectival
        suffix; otherwise ``surname`` unchanged.
    """
    for feminine, masculine in _ADJECTIVAL_SUFFIXES:
        if surname.endswith(feminine) and len(surname) > len(feminine):
            return surname[: -len(feminine)] + masculine

    return surname


_LATIN_GIVEN_NAMES = {
    "adalbertus": "Wojciech",
    "agnetis": "Agnieszka",
    "agnes": "Agnieszka",
    "andreas": "Andrzej",
    "antonius": "Antoni",
    "barbara": "Barbara",
    "bartholomaeus": "Bartłomiej",
    "casimirus": "Kazimierz",
    "catharina": "Katarzyna",
    "catherina": "Katarzyna",
    "dominicus": "Dominik",
    "elisabeth": "Elżbieta",
    "elisabetha": "Elżbieta",
    "franciscus": "Franciszek",
    "georgius": "Jerzy",
    "gregorius": "Grzegorz",
    "ignatius": "Ignacy",
    "ioannes": "Jan",
    "joannes": "Jan",
    "jacobus": "Jakub",
    "josephus": "Józef",
    "josepha": "Józefa",
    "laurentius": "Wawrzyniec",
    "marianna": "Marianna",
    "maria": "Maria",
    "martinus": "Marcin",
    "matthaeus": "Mateusz",
    "michael": "Michał",
    "nicolaus": "Mikołaj",
    "paulus": "Paweł",
    "petrus": "Piotr",
    "rochus": "Roch",
    "sebastianus": "Sebastian",
    "simon": "Szymon",
    "sophia": "Zofia",
    "stanislaus": "Stanisław",
    "thomas": "Tomasz",
    "valentinus": "Walenty",
    "vincentius": "Wincenty",
}
"""Latin baptismal-record given names (as found in parish registers) mapped
to their standard modern Polish equivalent. Not a transliteration table —
e.g. ``"Adalbertus"`` -> ``"Wojciech"`` is a historical/cultural
equivalence, not a letter-for-letter rendering. Deliberately a curated
starting set, not exhaustive.
"""


def normalize_latin_given_name(name: str) -> str:
    """Maps a Latin baptismal-record given name to its Polish equivalent.

    Dictionary lookup only — no algorithmic transliteration — since the
    Latin-to-Polish mapping isn't always a spelling variant of the same
    name (e.g. ``"Adalbertus"`` -> ``"Wojciech"``).

    Args:
        name: A given name as it might appear in a Latin-language parish
            record (e.g. ``"Ioannes"``).

    Returns:
        The mapped Polish given name if ``name`` (case-insensitively)
        matches a known Latin form; otherwise ``name`` unchanged —
        including when ``name`` is already a Polish form not present as a
        dictionary key.
    """
    return _LATIN_GIVEN_NAMES.get(name.lower(), name)
