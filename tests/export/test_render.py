"""Tests for ``piast.export.render``.

Rendering shells out to a program that may or may not be installed, so
the tests split in two: everything that can be decided without Graphviz
is decided with a stubbed ``subprocess.run``, and only the end-to-end
checks are skipped when the binary is missing.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from piast.export.render import GraphvizError, GraphvizNotFound, render

DOT = 'digraph "t" {\n  "a" [label="a"];\n}\n'


class Recorder:
    """Stands in for ``subprocess.run`` and remembers how it was called."""

    def __init__(
        self, *, returncode: int = 0, stdout: bytes = b"<svg/>", stderr: bytes = b""
    ) -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.argv: list[str] = []
        self.input: bytes | None = None

    def __call__(self, argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        self.argv = argv
        self.input = kwargs.get("input")
        return subprocess.CompletedProcess(
            argv, self.returncode, self.stdout, self.stderr
        )


@pytest.fixture
def stub(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    recorder = Recorder()
    monkeypatch.setattr(subprocess, "run", recorder)
    return recorder


class TestFormatSelection:
    """Which ``-T`` flag the engine is asked for."""

    @pytest.mark.parametrize("suffix", ["svg", "png", "pdf"])
    def test_format_is_taken_from_the_suffix(
        self, tmp_path: Path, stub: Recorder, suffix: str
    ) -> None:
        render(DOT, tmp_path / f"out.{suffix}")
        assert f"-T{suffix}" in stub.argv

    def test_uppercase_suffix_is_understood(
        self, tmp_path: Path, stub: Recorder
    ) -> None:
        render(DOT, tmp_path / "out.SVG")
        assert "-Tsvg" in stub.argv

    def test_explicit_format_wins_over_the_suffix(
        self, tmp_path: Path, stub: Recorder
    ) -> None:
        """Writing PNG bytes to a file named .out is the caller's business."""
        render(DOT, tmp_path / "out.svg", format="png")
        assert "-Tpng" in stub.argv

    def test_suffixless_path_without_a_format_is_refused(
        self, tmp_path: Path, stub: Recorder
    ) -> None:
        """Guessing here would silently produce a file of the wrong type."""
        with pytest.raises(ValueError, match="format"):
            render(DOT, tmp_path / "out")

    def test_unknown_suffix_without_a_format_is_refused(
        self, tmp_path: Path, stub: Recorder
    ) -> None:
        with pytest.raises(ValueError, match="format"):
            render(DOT, tmp_path / "out.ged")

    def test_dot_suffix_asks_for_plain_dot_output(
        self, tmp_path: Path, stub: Recorder
    ) -> None:
        render(DOT, tmp_path / "out.dot")
        assert "-Tdot" in stub.argv


class TestEngine:
    """Which Graphviz layout program runs."""

    def test_dot_is_the_default(self, tmp_path: Path, stub: Recorder) -> None:
        render(DOT, tmp_path / "out.svg")
        assert stub.argv[0] == "dot"

    @pytest.mark.parametrize("engine", ["neato", "fdp", "circo", "twopi", "sfdp"])
    def test_other_layouts_are_allowed(
        self, tmp_path: Path, stub: Recorder, engine: str
    ) -> None:
        render(DOT, tmp_path / "out.svg", engine=engine)
        assert stub.argv[0] == engine

    def test_unknown_engine_is_refused(self, tmp_path: Path, stub: Recorder) -> None:
        """The engine name becomes argv[0]; only known layouts may.

        Not a hypothetical: the natural way to expose this is a CLI flag
        or a web form field, and an unchecked value there is a program of
        the caller's choosing running on the reader's machine.
        """
        with pytest.raises(ValueError, match="engine"):
            render(DOT, tmp_path / "out.svg", engine="rm")
        assert stub.argv == []

    def test_engine_path_is_refused(self, tmp_path: Path, stub: Recorder) -> None:
        with pytest.raises(ValueError, match="engine"):
            render(DOT, tmp_path / "out.svg", engine="/usr/bin/dot")


class TestSubprocessContract:
    """What is handed to the engine, and what comes back."""

    def test_source_is_piped_in_as_utf8(self, tmp_path: Path, stub: Recorder) -> None:
        render('digraph "t" { "a" [label="Łokietek"]; }', tmp_path / "out.svg")
        assert stub.input is not None
        assert "Łokietek".encode() in stub.input

    def test_output_path_never_reaches_the_command_line(
        self, tmp_path: Path, stub: Recorder
    ) -> None:
        """The bytes come back over the pipe and this module writes them.

        Keeping the path out of argv means no filename — however odd, and
        genealogy filenames carry surnames — can be read as a flag.
        """
        target = tmp_path / "-Tpng.svg"
        render(DOT, target)
        assert str(target) not in stub.argv

    def test_rendered_bytes_are_written_to_the_path(
        self, tmp_path: Path, stub: Recorder
    ) -> None:
        stub.stdout = b"\x89PNG\r\n"
        target = tmp_path / "out.png"
        render(DOT, target)
        assert target.read_bytes() == b"\x89PNG\r\n"

    def test_the_path_is_returned(self, tmp_path: Path, stub: Recorder) -> None:
        target = tmp_path / "out.svg"
        assert render(DOT, target) == target

    def test_a_string_path_is_accepted(self, tmp_path: Path, stub: Recorder) -> None:
        target = tmp_path / "out.svg"
        assert render(DOT, str(target)) == target

    def test_missing_parent_directory_is_created(
        self, tmp_path: Path, stub: Recorder
    ) -> None:
        target = tmp_path / "deep" / "out.svg"
        render(DOT, target)
        assert target.exists()


class TestFailures:
    """The two ways this can go wrong, told apart."""

    def test_missing_binary_names_the_program(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Graphviz is not a Python dependency, so its absence is normal.

        The message has to say what to install; a bare FileNotFoundError
        pointing at "dot" tells a caller nothing.
        """

        def missing(argv: list[str], **kwargs: Any) -> None:
            raise FileNotFoundError(2, "No such file or directory", argv[0])

        monkeypatch.setattr(subprocess, "run", missing)
        with pytest.raises(GraphvizNotFound, match="Graphviz"):
            render(DOT, tmp_path / "out.svg")

    def test_engine_failure_carries_its_own_message(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            subprocess,
            "run",
            Recorder(returncode=1, stdout=b"", stderr=b"syntax error in line 2"),
        )
        with pytest.raises(GraphvizError, match="syntax error in line 2"):
            render(DOT, tmp_path / "out.svg")

    def test_no_file_is_left_behind_when_the_engine_fails(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A half-written file is worse than none — it looks like a result."""
        monkeypatch.setattr(
            subprocess, "run", Recorder(returncode=1, stdout=b"partial", stderr=b"boom")
        )
        target = tmp_path / "out.svg"
        with pytest.raises(GraphvizError):
            render(DOT, target)
        assert not target.exists()

    def test_undecodable_stderr_does_not_mask_the_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            subprocess, "run", Recorder(returncode=1, stdout=b"", stderr=b"\xff\xfe")
        )
        with pytest.raises(GraphvizError):
            render(DOT, tmp_path / "out.svg")

    def test_not_found_is_distinguishable_from_a_failed_run(self) -> None:
        """Callers act differently on the two: install vs. report a bug."""
        assert issubclass(GraphvizNotFound, GraphvizError)


@pytest.mark.skipif(shutil.which("dot") is None, reason="needs the graphviz binary")
class TestAgainstRealGraphviz:
    """End to end, with the program actually installed."""

    def test_svg_contains_the_label(self, tmp_path: Path) -> None:
        target = render(
            'digraph "t" { "a" [label="Odonic"]; }', tmp_path / "out.svg"
        )
        assert "Odonic" in target.read_text(encoding="utf-8")

    def test_png_is_written_as_binary(self, tmp_path: Path) -> None:
        target = render('digraph "t" { "a"; }', tmp_path / "out.png")
        assert target.read_bytes().startswith(b"\x89PNG")

    def test_broken_source_raises_rather_than_writing_a_file(
        self, tmp_path: Path
    ) -> None:
        target = tmp_path / "out.svg"
        with pytest.raises(GraphvizError):
            render("digraph { this is not dot", target)
        assert not target.exists()
