"""Shared fixtures: a copy of the catalogue to break, and a stand-in for the AER brand list."""
import json
import shutil
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

BRANDS = ["CovaU", "GloBird Energy", "OVO Energy", "AGL", "Solstice Energy", "Origin Energy", "Amber",
          "Alinta Energy", "EnergyAustralia", "Nectr", "Diamond Energy", "Powershop"]


@pytest.fixture
def tariffs(tmp_path):
    """A small copy of tariffs/ in a temporary folder: every hand-made plan, and the first few plans imported from
    UTA whose retailers are in BRANDS (the whole catalogue would need the AER's full brand list, and be slow)."""
    dest = tmp_path / "tariffs"
    dest.mkdir()
    index = json.loads((REPO / "tariffs" / "index.json").read_text(encoding="utf-8"))
    hand = [e for e in index["plans"] if e.get("source") != "uta"]
    uta = [e for e in index["plans"] if e.get("source") == "uta" and e["provider"] in BRANDS][:12]
    index["plans"] = hand + uta
    for e in index["plans"]:
        (dest / e["file"]).parent.mkdir(exist_ok=True)  # state folders
        shutil.copy(REPO / "tariffs" / e["file"], dest / e["file"])
    (dest / "index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    return dest


@pytest.fixture
def uta(tmp_path):
    """A minimal Utility Tariff Assistant checkout holding only the AER brand list."""
    root = tmp_path / "uta"
    (root / "scripts").mkdir(parents=True)
    (root / "scripts" / "eme_brands.json").write_text(json.dumps({"brands": [{"name": b} for b in BRANDS]}))
    return root


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, doc):
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
