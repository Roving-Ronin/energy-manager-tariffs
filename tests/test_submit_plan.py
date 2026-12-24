"""submit_plan.py: an Energy Manager export plus the form's answers becomes a checked plan file and index entry."""
import json
import subprocess
import sys

from conftest import REPO, read

import check_catalogue as cc

SOLSTICE = "TAS/SolsticeEnergy-SolsticeCircle-TAS-TasNetworks-20261003.json"


def export(tariffs):
    """What Energy Manager's Export writes: the plan's settings with template fillers around them."""
    doc = read(tariffs / SOLSTICE)
    doc.update(name="Refresh tariff catalogue", provider="x", plan="x", state="x", dnsp="x",
               effective_from="202x-xx-xx")
    return json.dumps(doc, indent=2)


def answers(tariffs, **over):
    sub = {"kind": "New plan", "retailer": "Solstice Energy", "plan": "Solstice Saver", "state": "TAS",
           "dnsp": "TasNetworks", "effective_from": "2026-11-01", "source": "retailer's fact sheet",
           "plan_json": "```json\n" + export(tariffs) + "\n```"}
    sub.update(over)
    return sub


def submit(tmp_path, tariffs, uta, sub):
    (tmp_path / "sub.json").write_text(json.dumps(sub))
    subprocess.run([sys.executable, str(REPO / "scripts" / "submit_plan.py"), "--submission", str(tmp_path / "sub.json"),
                    "--result", str(tmp_path / "result.json"), "--tariffs", str(tariffs), "--uta-repo", str(uta)],
                   check=True, capture_output=True)
    return read(tmp_path / "result.json")


def test_good_export_is_added(tmp_path, tariffs, uta):
    res = submit(tmp_path, tariffs, uta, answers(tariffs))
    assert res["ok"], res
    assert res["file"] == "TAS/SolsticeEnergy-SolsticeSaver-TAS-TasNetworks-20261101.json"
    plan = read(tariffs / res["file"])
    assert plan["name"] == res["label"] == "Solstice Energy - Solstice Saver - TAS - TasNetworks - 2026-11-01"
    assert plan["provider"] == "Solstice Energy" and plan["effective_from"] == "2026-11-01"
    assert any(e["file"] == res["file"] for e in read(tariffs / "index.json")["plans"])
    assert cc.check_catalogue(tariffs, cc.load_brands(str(uta))).errors == []


def unchanged_after(tmp_path, tariffs, uta, sub):
    before = (tariffs / "index.json").read_bytes()
    res = submit(tmp_path, tariffs, uta, sub)
    assert not res["ok"] and res["errors"], res
    assert (tariffs / "index.json").read_bytes() == before
    return " ".join(res["errors"])


def test_wrong_retailer_spelling(tmp_path, tariffs, uta):
    assert "Solstice Energy" in unchanged_after(tmp_path, tariffs, uta, answers(tariffs, retailer="Solstice"))


def test_wrong_network(tmp_path, tariffs, uta):
    assert "Ausgrid" in unchanged_after(tmp_path, tariffs, uta, answers(tariffs, dnsp="Ausgrid"))


def test_bad_date(tmp_path, tariffs, uta):
    unchanged_after(tmp_path, tariffs, uta, answers(tariffs, effective_from="202x-11-01"))


def test_not_json(tmp_path, tariffs, uta):
    unchanged_after(tmp_path, tariffs, uta, answers(tariffs, plan_json="I attached it"))


def test_existing_plan_needs_update(tmp_path, tariffs, uta):
    sub = answers(tariffs, plan="Solstice Circle", effective_from="2026-10-03")
    assert "Update an existing plan" in unchanged_after(tmp_path, tariffs, uta, sub)
    res = submit(tmp_path, tariffs, uta, {**sub, "kind": "Update an existing plan"})
    assert res["ok"] and res["action"] == "updated", res


def test_version_1_export_is_refused(tmp_path, tariffs, uta):
    sub = answers(tariffs)
    sub["plan_json"] = sub["plan_json"].replace('"version": 2', '"version": 1', 1)
    assert "Energy Manager 2.2" in unchanged_after(tmp_path, tariffs, uta, sub)


def test_export_without_free_excess_is_filled(tmp_path, tariffs, uta):
    """An export from before other_free_excess_tariff: 0 is filled in when there's no free allowance."""
    doc = json.loads(export(tariffs))
    doc["entities"].pop("input_number.other_free_excess_tariff")
    doc["entities"]["input_boolean.other_free_import_limit"] = False
    res = submit(tmp_path, tariffs, uta, answers(tariffs, plan_json=json.dumps(doc)))
    assert res["ok"], res
    assert read(tariffs / res["file"])["entities"]["input_number.other_free_excess_tariff"] == 0
