"""Tests for piast.util.encoding.detect_encoding."""

from __future__ import annotations

from piast.util.encoding import detect_encoding


class TestDetectEncoding:
    def test_utf8_without_bom_defaults_to_utf8(self) -> None:
        assert detect_encoding(b"0 HEAD\n") == "utf-8"

    def test_utf8_bom_is_detected(self) -> None:
        assert detect_encoding(b"\xef\xbb\xbf0 HEAD\n") == "utf-8-sig"

    def test_utf16_le_bom_is_detected(self) -> None:
        assert detect_encoding(b"\xff\xfe0\x00 \x00") == "utf-16"

    def test_utf16_be_bom_is_detected(self) -> None:
        assert detect_encoding(b"\xfe\xff") == "utf-16"

    def test_empty_bytes_defaults_to_utf8(self) -> None:
        assert detect_encoding(b"") == "utf-8"

    def test_single_byte_shorter_than_any_bom_does_not_crash(self) -> None:
        # A truncated/corrupt file with just one byte must not raise —
        # bytes.startswith handles this, but the contract is worth pinning.
        assert detect_encoding(b"\xff") == "utf-8"


class TestDetectEncodingRoundTrips:
    def test_utf8_sig_decode_strips_bom(self) -> None:
        # The returned codec name must be directly usable with .decode() and
        # must not leave a leading U+FEFF that would corrupt the first
        # GEDCOM line's level digit.
        raw = "0 HEAD\n".encode("utf-8-sig")
        encoding = detect_encoding(raw)
        assert raw.decode(encoding) == "0 HEAD\n"

    def test_utf16_decode_strips_bom_and_resolves_endianness(self) -> None:
        raw = "0 HEAD\n".encode("utf-16")  # writes a BOM (LE on all platforms)
        encoding = detect_encoding(raw)
        assert raw.decode(encoding) == "0 HEAD\n"

    def test_plain_utf8_decode_round_trips(self) -> None:
        raw = b"0 HEAD\n"  # plain ASCII/UTF-8, no BOM
        encoding = detect_encoding(raw)
        assert raw.decode(encoding) == "0 HEAD\n"
