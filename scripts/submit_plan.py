#!/usr/bin/env python3
"""Turn a plan submission (the issue form's answers) into a plan file and its index.json entry, then check them.

The submission is a JSON file of the form's answers:

    {"kind": "New plan" | "Update an existing plan", "retailer": "...", "plan": "...", "state": "NSW",
     "dnsp": "Essential Energy", "effective_from": "2026-07-01", "source": "...", "plan_json": "<pasted export>"}

Energy Manager's export leaves "x" in provider / plan / state / dnsp and "202x-xx-xx" in effective_from, and its
"name" is whatever the plan list showed (e.g. "Refresh tariff catalogue"). Those come from the form instead.

    python3 scripts/submit_plan.py --submission answers.json --result result.json [--uta-repo ../Utility-Tariff-Assistant]

Writes tariffs/<STATE>/<file> and tariffs/index.json only when every check passes; result.json says what happened:
{"ok": bool, "file", "label", "action": "added" | "updated", "errors": [...], "warnings": [...]}.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import OrderedDict
from datetime import datetime, UTC
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_catalogue as cc  # noqa: E402

TARIFFS = HERE.parent / "tariffs"


def parse_pasted(text: str):
    """The pasted export: tolerate ``` fences and leading/trailing chatter."""
    text = (text or "").strip()
    text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object found: paste the whole exported file, from { to }")
    return json.loads(text[start:end + 1], object_pairs_hook=OrderedDict)


def build(sub: dict, today: str):
    """The plan document and its index entry from the answers (raises ValueError with a reason)."""
    doc = parse_pasted(sub.get("plan_json", ""))
    if not isinstance(doc, dict) or not isinstance(doc.get("entities"), dict):
        raise ValueError('the pasted file has no "entities": paste the file Energy Manager exported')
    fields = {k: (sub.get(k) or "").strip() for k in ("retailer", "plan", "state", "dnsp", "effective_from")}
    for k, v in fields.items():
        if not v:
            raise ValueError(f"the form's {k.replace('_', ' ')} is empty")
    if doc.get("version") != cc.ENTITIES_VERSION:
        raise ValueError(f"the export is version {doc.get('version')!r}; plans now need version {cc.ENTITIES_VERSION}, "
                         "from Energy Manager 2.2 or later (its export adds the feed-in limit settings)")
    checked = doc.get("source_checked")
    if not (isinstance(checked, str) and cc.parse_date(checked)):
        checked = today  # the export sets the day it was made; fall back to today
    entities = dict(doc["entities"])
    # An export from before other_free_excess_tariff (added 2026-12-23): without a free allowance it's 0 and
    # ignored, so fill it in; with an allowance the rate after it must come from the plan.
    if "input_number.other_free_excess_tariff" not in entities:
        if entities.get("input_boolean.other_free_import_limit"):
            raise ValueError("the export has a free import allowance but no input_number.other_free_excess_tariff "
                             "(the rate after the allowance): export it again from an up-to-date Energy Manager")
        entities["input_number.other_free_excess_tariff"] = 0
    label = cc.label_for(fields["retailer"], fields["plan"], fields["state"], fields["dnsp"], fields["effective_from"])
    plan = OrderedDict([
        ("format", "energy_manager_custom_tariff"), ("version", cc.ENTITIES_VERSION), ("name", label),
        ("provider", fields["retailer"]), ("plan", fields["plan"]), ("state", fields["state"]),
        ("dnsp", fields["dnsp"]), ("effective_from", fields["effective_from"]), ("source_checked", checked),
        ("entities", entities),
    ])
    date = fields["effective_from"].replace("-", "")
    file = f"{fields['state']}/{cc.clean(fields['retailer'])}-{cc.clean(fields['plan'])}-{fields['state']}-{cc.clean(fields['dnsp'])}-{date}.json"
    entry = OrderedDict([("label", label), ("file", file), ("provider", fields["retailer"]), ("plan", fields["plan"]),
                         ("state", fields["state"]), ("dnsp", fields["dnsp"]),
                         ("effective_from", fields["effective_from"]), ("source_checked", checked),
                         ("max_export_rate", cc.max_export_rate(entities))])
    if len(cc.PLAN_VERSIONS) > 1:  # a catalogue of several plan-file versions: the entry says its file's (main-v3)
        entry["version"] = cc.ENTITIES_VERSION
    return plan, entry


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--submission", required=True)
    ap.add_argument("--result", required=True)
    ap.add_argument("--uta-repo", "--eta-repo")
    ap.add_argument("--tariffs", default=str(TARIFFS))
    a = ap.parse_args()
    tariffs = Path(a.tariffs)
    result = {"ok": False, "errors": [], "warnings": []}

    def finish():
        Path(a.result).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))
        sys.exit(0)  # the workflow reads result.json; a failed submission isn't a failed run

    sub = json.loads(Path(a.submission).read_text(encoding="utf-8"))
    today = datetime.now(cc.SYDNEY).date().isoformat()
    try:
        plan, entry = build(sub, today)
    except ValueError as ex:
        result["errors"].append(str(ex))
        finish()
    file, label = entry["file"], entry["label"]
    result.update(file=file, label=label)

    index_path = tariffs / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"), object_pairs_hook=OrderedDict)
    entries = index["plans"]
    existing = next((i for i, e in enumerate(entries) if e.get("file") == file), None)
    updating = (sub.get("kind") or "").startswith("Update")
    if existing is not None and not updating:
        result["errors"].append(f"{file} is already in the catalogue: choose \"Update an existing plan\" to replace it")
        finish()
    if existing is None and updating:
        result["warnings"].append(f"there's no {file} to update, so it's added as a new plan")
    clash = next((e for e in entries if e.get("label") == label and e.get("file") != file), None)
    if clash:
        result["errors"].append(f"another plan already has the label {label!r} ({clash.get('file')})")
        finish()

    # Check the plan on its own first (clear messages), then the whole catalogue with it in place
    rep = cc.Report()
    brands = cc.load_brands(a.uta_repo)
    cc.check_plan(file, plan, rep, brands, datetime.now(cc.SYDNEY).date(), new=True)
    if brands is None:
        rep.warn(file, "retailer name wasn't checked against the AER brand list")
    result["errors"] += [m for _, m in rep.errors]
    result["warnings"] += [m for _, m in rep.warnings]
    if rep.errors:
        finish()

    plan_text = json.dumps(plan, indent=2, ensure_ascii=False) + "\n"
    old_index_text = index_path.read_text(encoding="utf-8")
    if existing is None:
        entries.append(entry)
    else:
        entries[existing] = entry
    index["updated_at"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    plan_path = tariffs / file
    old_plan_text = plan_path.read_text(encoding="utf-8") if plan_path.exists() else None
    plan_path.parent.mkdir(exist_ok=True)  # the state folder
    plan_path.write_text(plan_text, encoding="utf-8")
    index_path.write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    whole = cc.check_catalogue(tariffs, brands)
    errors = [m for f, m in whole.errors if f in (file, "index.json") or f.startswith("index.json")]
    if whole.errors:
        # Put things back: a submission never leaves the catalogue failing
        index_path.write_text(old_index_text, encoding="utf-8")
        if old_plan_text is None:
            plan_path.unlink()
        else:
            plan_path.write_text(old_plan_text, encoding="utf-8")
        result["errors"] += errors or [f"{f}: {m}" for f, m in whole.errors]
        finish()
    result.update(ok=True, action="updated" if existing is not None else "added")
    finish()


if __name__ == "__main__":
    main()
