"""Turning DOT source into a picture by running Graphviz.

Graphviz is a *program*, not a Python package, and this module talks to
it over a pipe with ``subprocess`` from the standard library. That is a
deliberate reading of the project's "runtime dependencies: stdlib only"
rule rather than a way around it: the Python ``graphviz`` distribution is
itself a wrapper that shells out to the same binary, so depending on it
would add an install step without adding a capability.

The consequence to know about is that Graphviz can be missing, which is
normal rather than exceptional — hence ``GraphvizNotFound``, separate
from ``GraphvizError``, since a caller reacts to the two differently:
one is something to install, the other is something to report.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ENGINES = frozenset(
    {"dot", "neato", "fdp", "sfdp", "twopi", "circo", "osage", "patchwork"}
)
"""The Graphviz layout programs that may be run.

A whitelist because the engine name becomes ``argv[0]``. The natural way
to expose this setting is a command-line flag or a form field, and an
unchecked value there is a program of somebody else's choosing running on
the reader's machine.
"""

FORMATS = frozenset(
    {
        "svg",
        "png",
        "pdf",
        "ps",
        "eps",
        "gif",
        "jpg",
        "jpeg",
        "webp",
        "bmp",
        "tif",
        "tiff",
        "json",
        "dot",
        "gv",
        "plain",
        "xdot",
        "cmapx",
        "imap",
    }
)
"""File suffixes recognised well enough to infer an output format from.

Only used for *inference*. An explicit ``format`` is passed through after
a shape check, so the exotic corners of Graphviz's ``-T`` list stay
reachable without this set having to track them.
"""

_FORMAT_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789:_-")


class GraphvizError(RuntimeError):
    """Graphviz ran and refused the input, or failed while rendering."""


class GraphvizNotFound(GraphvizError):
    """The Graphviz binary is not installed, or not on ``PATH``."""


def render(
    dot_source: str,
    path: str | Path,
    *,
    engine: str = "dot",
    format: str | None = None,
) -> Path:
    """Renders DOT source to a file and returns where it was written.

    Args:
        dot_source: DOT text, as produced by ``piast.export.dot.to_dot``.
        path: Where to write the result. Missing parent directories are
            created.
        engine: The Graphviz layout program. ``"dot"`` — hierarchical,
            generations in ranks — is what a family tree wants; the
            others in ``ENGINES`` suit a whole file's shape better than
            its genealogy.
        format: Graphviz output format. Inferred from ``path``'s suffix
            when omitted, which fails rather than guesses if the suffix
            is unfamiliar: a silently mistyped file is worse than an
            error, because it is discovered by whoever opens it.

    Returns:
        ``path`` as a ``Path``.

    Raises:
        ValueError: If ``engine`` is not in ``ENGINES``, if ``format``
            is not a plausible Graphviz format name, or if no format was
            given and none could be inferred.
        GraphvizNotFound: If the engine is not installed.
        GraphvizError: If the engine rejected the source or failed. No
            file is written in that case — a half-written one would look
            like a result.
    """
    if engine not in ENGINES:
        raise ValueError(
            f"unknown Graphviz engine {engine!r}; expected one of {sorted(ENGINES)}"
        )

    target = Path(path)
    chosen = _resolve_format(format, target)

    try:
        result = subprocess.run(
            [engine, f"-T{chosen}"],
            input=dot_source.encode("utf-8"),
            capture_output=True,
            check=False,
        )
    except FileNotFoundError as missing:
        raise GraphvizNotFound(
            f"Graphviz is not installed, or {engine!r} is not on PATH. "
            "It is a separate program, not a Python package: install the "
            "'graphviz' package from your system's package manager "
            "(apt install graphviz, brew install graphviz)."
        ) from missing

    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise GraphvizError(
            f"{engine} failed with exit code {result.returncode}"
            + (f": {detail}" if detail else "")
        )

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(result.stdout)
    return target


def _resolve_format(requested: str | None, target: Path) -> str:
    """The Graphviz ``-T`` format to ask for, explicit or inferred.

    Raises:
        ValueError: If ``requested`` does not look like a format name, or
            if it is absent and ``target``'s suffix is not a familiar one.
    """
    if requested is not None:
        chosen = requested.strip().lower()
        if not chosen or not set(chosen) <= _FORMAT_CHARS:
            raise ValueError(f"not a Graphviz output format: {requested!r}")
        return chosen

    suffix = target.suffix.lstrip(".").lower()
    if suffix in FORMATS:
        return suffix
    raise ValueError(
        f"cannot infer an output format from {target.name!r}; "
        "pass format= explicitly"
    )
