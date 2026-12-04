"""Shared fixtures: a copy of the catalogue to break, and a stand-in for the AER brand list."""
import json
import shutil
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

BRANDS = ["CovaU", "GloBird Energy", "OVO Energy", "AGL", "Solstice Energy", "Origin Energy", "Amber"]


@pytest.fixture
def tariffs(tmp_path):
    """A copy of tariffs/ in a temporary folder."""
    dest = tmp_path / "tariffs"
    shutil.copytree(REPO / "tariffs", dest)
    return dest


@pytest.fixture
def eta(tmp_path):
    """A minimal Energy Tariff Assistant checkout holding only the AER brand list."""
    root = tmp_path / "eta"
    (root / "scripts").mkdir(parents=True)
    (root / "scripts" / "eme_brands.json").write_text(json.dumps({"brands": [{"name": b} for b in BRANDS]}))
    return root


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, doc):
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
