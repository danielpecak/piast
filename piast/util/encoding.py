"""Encoding detection per GEDCOM 5.5.5 HEAD.CHAR (UTF-8 / UTF-16, required BOM)."""

from __future__ import annotations

_UTF8_BOM = b"\xef\xbb\xbf"
_UTF16_LE_BOM = b"\xff\xfe"
_UTF16_BE_BOM = b"\xfe\xff"


def detect_encoding(data: bytes) -> str:
    """Detects the text codec of raw GEDCOM file bytes from its BOM.

    GEDCOM 5.5.5 restricts encodings to UTF-8 and UTF-16 (ANSEL, allowed in
    5.5, was removed). UTF-16 requires a byte-order mark to disambiguate
    endianness; UTF-8 may optionally carry one. Detection here is BOM-based
    only — it does not read or cross-check ``HEAD.CHAR``, so it works
    before the file has been decoded at all.

    Args:
        data: The file's raw bytes (or at least its first few bytes).

    Returns:
        A codec name directly usable with ``bytes.decode``: ``"utf-8-sig"``
        or ``"utf-16"`` (both strip their BOM automatically on decode, and
        ``"utf-16"`` resolves endianness from it), or ``"utf-8"`` if no BOM
        is present.
    """
    if data.startswith(_UTF16_LE_BOM) or data.startswith(_UTF16_BE_BOM):
        return "utf-16"
    if data.startswith(_UTF8_BOM):
        return "utf-8-sig"
    return "utf-8"
