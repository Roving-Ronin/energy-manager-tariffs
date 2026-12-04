#!/usr/bin/env python3
"""Build the Energy Manager catalogue and its plan browser from the ETA library.

Converts every residential, no-controlled-load ETA plan with eta_to_em.convert, then writes:

  <out>/tariffs/<file>.json      EM plan files (energy_manager_custom_tariff v1)
  <out>/tariffs/index.json       EM catalogue (energy_manager_tariff_index v1)
  <out>/site/                    plan browser: the static page in site/, plus
    data/library.json            states, counts, build time
    data/<STATE>.json            each converted plan: EM file + conversion notes
    data/postcodes.json          postcode -> EM networks (from ETA's postcode table)
    data/unsupported.json        plans that could not be converted, and why

    python3 scripts/build_em_catalogue.py --eta-repo ../energy-tariff-assistant --out _build
    python3 scripts/build_em_catalogue.py --eta-repo ../energy-tariff-assistant --out _build --month 6
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent      # scripts/ (eta_to_em.py lives here too)
SITE_SRC = HERE.parent / "site"             # the plan browser's static page
ETA_REPO_URL = "https://github.com/Roving-Ronin/energy-tariff-assistant/blob/main/"

# Issues that don't change what EM does with the plan (see CLAUDE.md, Decisions)
MINOR = ("flat import", "demand charges dropped", "feed-in capped at")


def c(rate) -> str:
    return f"{float(rate) * 100:.2f}c"


def friendly(issue: str) -> str:
    """The converter's note in words for the plan browser."""
    if m := re.match(r"seasonal windows: season '(.*)' used", issue):
        return f"Times change by season; the {m[1].replace('_', '-')} season's times are used all year."
    if issue.startswith("weekends differ"):
        return "Weekend times differ; Energy Manager uses the weekday times every day."
    if m := re.match(r"import block tiers on (.*): first-tier rate used", issue):
        return f"{m[1]} has block rates; the first block's rate is used."
    if m := re.match(r"free window capped at ([\d.]+) kWh; .*\(([\d.]+|None)\)", issue):
        after = f", then {c(m[2])}" if m[2] != "None" else ""
        return f"Free import is capped at {m[1]} kWh a day{after}; Energy Manager can't hold the rate after the cap."
    if m := re.match(r"stepped feed-in \(([\d.]+) for ([\d.]+) kWh, then ([\d.]+)\)", issue):
        return f"Feed-in pays {c(m[1])} for the first {m[2]} kWh a day, then {c(m[3])}; Energy Manager uses {c(m[1])}."
    if issue.startswith("one capped feed-in period split"):
        return "The feed-in cap applies to each of the two feed-in windows separately."
    if issue.startswith("flat import"):
        return "Single rate: entered as all-day shoulder"
    if issue.startswith("demand charges"):
        return "demand charges aren't included"
    if m := re.match(r"feed-in capped at ([\d.]+) kWh/day", issue):
        return f"feed-in isn't paid after {m[1]} kWh a day, so Energy Manager stops exporting there"
    return issue


def dump(path: Path, data, pretty=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2 if pretty else None, separators=None if pretty else (",", ":"),
                  ensure_ascii=False)
        fh.write("\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--eta-repo", required=True)
    ap.add_argument("--out", default="_build")
    ap.add_argument("--month", type=int, default=datetime.now().month)
    a = ap.parse_args()

    eta = Path(a.eta_repo).resolve()
    sys.path.insert(0, str(eta / "custom_components" / "energy_tariff_assistant"))
    sys.path.insert(0, str(HERE))
    import eta_to_em as conv

    out = Path(a.out)
    for sub in ("tariffs", "site"):
        shutil.rmtree(out / sub, ignore_errors=True)

    by_state: dict[str, list] = {}
    unsupported, index_plans = [], []
    skipped = Counter()
    for path in sorted((eta / "plans" / "AU").glob("*/*/*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        if raw.get("customer_type") != "residential":
            skipped["not residential"] += 1
            continue
        if raw.get("controlled_load"):
            skipped["controlled load"] += 1
            continue
        rel = path.relative_to(eta).as_posix()
        try:
            doc, issues = conv.convert(raw, a.month)
        except conv.Unsupported as ex:
            unsupported.append({"retailer": raw.get("retailer"), "plan": raw.get("plan"),
                                "state": raw.get("region"), "dnsp": raw.get("dnsp"),
                                "eta_file": rel, "reason": str(ex)})
            continue
        losses = [i for i in issues if not i.startswith(MINOR)]
        notes = [i for i in issues if i.startswith(MINOR)]
        file = path.name
        dump(out / "tariffs" / file, doc, pretty=True)
        index_plans.append({k: doc[k] for k in ("provider", "plan", "state", "dnsp",
                                                "effective_from", "source_checked")}
                           | {"label": doc["name"], "file": file})
        by_state.setdefault(doc["state"], []).append({
            "file": file,
            "label": doc["name"],
            "status": "loss" if losses else "faithful",
            "losses": [friendly(i) for i in losses],
            "notes": [friendly(i) for i in notes],
            "plan_id": raw.get("plan_id"),
            # Energy Made Easy: not sold at these postcodes, though their network is (the Postcode box hides it)
            "excluded_postcodes": raw.get("excluded_postcodes") or [],
            "eta_file": rel,
            "eta_url": ETA_REPO_URL + rel,
            "source_url": (raw.get("source") or {}).get("url"),
            "doc": doc,
        })

    # EM catalogue: labels and file names must be unique or EM rejects the whole index
    labels = Counter(p["label"] for p in index_plans)
    files = Counter(p["file"] for p in index_plans)
    dupes = [k for k, v in (labels + files).items() if v > 1]
    if dupes:
        sys.exit(f"duplicate labels or files in the catalogue: {dupes[:5]}")
    keys = ("label", "file", "provider", "plan", "state", "dnsp", "effective_from", "source_checked")
    built = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    dump(out / "tariffs" / "index.json", {
        "format": "energy_manager_tariff_index", "version": 1, "updated_at": built,
        "plans": [{k: p[k] for k in keys} for p in sorted(index_plans, key=lambda p: p["label"])],
    }, pretty=True)

    # Plan browser
    site = out / "site"
    shutil.copytree(SITE_SRC, site)
    for state, plans in by_state.items():
        plans.sort(key=lambda p: p["label"])
        dump(site / "data" / f"{state}.json", {"state": state, "plans": plans})
    dump(site / "data" / "unsupported.json", {"plans": unsupported})

    # Postcode -> EM network names (and Energy Made Easy plan counts), from ETA's postcode table
    table = json.loads((eta / "plans" / "AU" / "postcodes.json").read_text(encoding="utf-8"))
    postcodes = {}
    # (facts from the AER's CDR data; distributors EM doesn't have, i.e. WA, are dropped)
    for code, found in (table.get("postcodes") or {}).items():
        mapped = {conv.EM_DNSP[d]: n for d, n in found.items() if d in conv.EM_DNSP}
        if mapped:
            postcodes[code] = mapped
    dump(site / "data" / "postcodes.json", {"updated_at": table.get("updated_at"), "source": table.get("source"),
                                            "postcodes": postcodes})
    networks: dict[str, set] = {}
    for state, plans in by_state.items():
        for p in plans:
            networks.setdefault(p["doc"]["dnsp"], set()).add(state)

    dump(site / "data" / "library.json", {
        "format": "em_tariff_site", "version": 1, "built_at": built, "month": a.month,
        "states": {s: len(p) for s, p in sorted(by_state.items())},
        "networks": {n: sorted(s) for n, s in sorted(networks.items())},
        "counts": {
            "faithful": sum(p["status"] == "faithful" for ps in by_state.values() for p in ps),
            "loss": sum(p["status"] == "loss" for ps in by_state.values() for p in ps),
            "unsupported": len(unsupported),
            "skipped_controlled_load": skipped["controlled load"],
            "skipped_not_residential": skipped["not residential"],
        },
    })
    print(f"{len(index_plans)} plans, {len(unsupported)} unsupported, skipped {dict(skipped)} -> {out}")


if __name__ == "__main__":
    main()
