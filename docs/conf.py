"""Sphinx configuration. Build with ``sphinx-build docs docs/_build/html``."""

from __future__ import annotations

import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent
sys.path.insert(0, str(DOCS.parent))  # document the checkout, installed or not

project = "piast"
author = "Daniel Pęcak"
copyright = "2026, Daniel Pęcak"  # noqa: A001 -- the name Sphinx expects
version = release = "0.1.0"

extensions = ["sphinx.ext.autodoc", "sphinx.ext.napoleon", "sphinx.ext.doctest"]
exclude_patterns = ["_build"]

autodoc_member_order = "bysource"
toc_object_entries = False  # the sidebar lists modules, not every method
autodoc_typehints = "description"
autodoc_default_options = {"members": True}
napoleon_google_docstring = True
napoleon_numpy_docstring = False

# Every ``>>>`` block in the guide is executed by ``sphinx-build -b doctest``,
# each page in its own copy of docs/sample, with the sample file already read.
doctest_global_setup = f"""
import os, shutil, tempfile
from piast import parse_file
_back, _work = os.getcwd(), tempfile.mkdtemp()
shutil.copytree({str(DOCS / "sample")!r}, _work, dirs_exist_ok=True)
os.chdir(_work)
doc = parse_file("piast-family.ged")
"""
doctest_global_cleanup = """
os.chdir(_back)
shutil.rmtree(_work)
"""

html_theme = "alabaster"
html_title = "piast"
html_favicon = "../logo/piast-icon.svg"
html_static_path = ["_static", "../logo/piast-logo-pi.svg"]
html_show_sourcelink = False
html_sidebars = {"**": ["about.html", "searchbox.html", "navigation.html"]}
html_theme_options = {
    "logo": "piast-logo-pi.svg",
    "description": "GEDCOM 5.5.5 genealogy files in Python",
    "fixed_sidebar": True,
    "page_width": "1080px",
    "sidebar_width": "240px",
    "link": "#B01030",
    "link_hover": "#DC143C",
}
