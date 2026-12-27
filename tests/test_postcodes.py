"""postcodes.json: the postcode table the import copies from the plan library, and its check."""
import json

import pytest
from conftest import REPO, read, write

import check_catalogue as cc
from uta_to_em import em_postcodes


def problems(path):
    return [m for _, m in cc.check_postcodes(path, cc.Report()).errors]


def test_real_table_passes():
    assert problems(REPO / "postcodes.json") == []


def test_missing_table_is_fine(tmp_path):
    assert problems(tmp_path / "postcodes.json") == []


@pytest.fixture
def table(tmp_path):
    path = tmp_path / "postcodes.json"
    write(path, read(REPO / "postcodes.json"))
    return path


@pytest.mark.parametrize("change, expect", [
    (lambda d: d.update(format="uta_postcodes"), "energy_manager_postcodes"),
    (lambda d: d.pop("source"), "credited"),
    (lambda d: d["postcodes"].update({"262": {"Evoenergy": 1}}), "4-digit"),
    (lambda d: d["postcodes"].update({"2620": {"Endeavour Energy": 5}}), "isn't an Energy Manager distributor"),
    (lambda d: d["postcodes"].update({"2620": {"Evoenergy": 0}}), "above 0"),
    (lambda d: d["postcodes"].update({"2620": {}}), "at least one network"),
])
def test_mistakes_are_caught(table, change, expect):
    doc = read(table)
    change(doc)
    write(table, doc)
    assert any(expect in m for m in problems(table)), problems(table)


def test_bad_json(table):
    table.write_text("{")
    assert any("valid JSON" in m for m in problems(table))


def test_library_table_is_renamed_for_energy_manager():
    library = {"format": "uta_postcodes", "version": 1, "updated_at": "2026-12-20T00:00:00Z", "source": "AER",
               "postcodes": {"2750": {"Endeavour Energy": 10}, "3995": {"AusNet Services": 4},
                             "6000": {"Western Power": 7}, "2620": {"Evoenergy": 2, "Essential Energy": 3}}}
    doc = em_postcodes(library)
    assert doc["format"] == "energy_manager_postcodes" and doc["updated_at"] == "2026-12-20T00:00:00Z"
    # Energy Manager's names; WA (no Energy Manager network) dropped; boundary postcodes keep both networks
    assert doc["postcodes"] == {"2620": {"Essential Energy": 3, "Evoenergy": 2}, "2750": {"Endeavour": 10},
                                "3995": {"Ausnet": 4}}
    assert doc["source"].startswith("AER")
    json.dumps(doc)  # plain JSON


def test_import_tidies_excluded_postcodes():
    from import_uta import excluded_postcodes
    assert excluded_postcodes({"excluded_postcodes": ["2581", "2580", "2581", "x", "25800"]}) == ["2580", "2581"]
    assert excluded_postcodes({}) == []


def test_real_index_lists_match_the_check():
    index = read(REPO / "tariffs" / "index.json")
    lists = [e["excluded_postcodes"] for e in index["plans"] if "excluded_postcodes" in e]
    assert lists and all(x == sorted(set(x)) and all(len(c) == 4 for c in x) for x in lists)
