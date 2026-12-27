#!/usr/bin/env python3
"""Build the plan browser for Energy Manager's catalogue, and optionally convert the UTA library.

Always reads the catalogue EM loads (tariffs/index.json and its plan files) and writes:

  <out>/site/                    plan browser: the static page in site/, plus
    data/library.json            states, networks, counts, build time
    data/<STATE>.json            each plan: EM file + notes
    data/postcodes.json          postcode -> EM networks (this repo's postcodes.json, else UTA's table)
    data/unsupported.json        UTA plans that could not be converted, and why (with --convert)

With --convert it also converts every residential, no-controlled-load UTA plan (uta_to_em.convert) into

  <out>/tariffs/<file>.json      EM plan files (energy_manager_custom_tariff v1)
  <out>/tariffs/index.json       EM catalogue (energy_manager_tariff_index v1)

and lists them in the browser too. Nothing is written to the repo's own tariffs/.

    python3 scripts/build_em_catalogue.py --uta-repo ../Utility-Tariff-Assistant --out _build             # catalogue only
    python3 scripts/build_em_catalogue.py --uta-repo ../Utility-Tariff-Assistant --convert --out _build   # + converted
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent      # scripts/ (uta_to_em.py lives here too)
SITE_SRC = HERE.parent / "site"             # the plan browser's static page
# EM loads its plan list and files from here (hard-coded in its Node-RED flow, EnergyManager-Custom tab)
EM_UPSTREAM_URL = "https://github.com/ha-energymanager/energy-manager-tariffs/blob/main-v2/tariffs/"
MINUTES = 1440

# Issues that don't change what EM does with the plan (see CLAUDE.md, Decisions)
MINOR = ("flat import", "demand charges dropped", "tiered feed-in")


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
    if m := re.match(r"free window capped at ([\d.]+) kWh with no rate after the cap", issue):
        return f"Free import is capped at {m[1]} kWh a day; the plan gives no rate after the cap, so 0 is used."
    if m := re.match(r"tiered feed-in: ([\d.]+) for ([\d.]+) kWh a day, then (-?[\d.]+)", issue):
        after = "nothing (exports go on, unpaid)" if float(m[3]) == 0 else c(m[3])
        return f"Feed-in pays {c(m[1])} for the first {m[2]} kWh a day, then {after} (tiered)."
    if issue.startswith("one capped feed-in period split"):
        return "The feed-in cap applies to each of the two feed-in windows separately."
    if issue.startswith("flat import"):
        return "Single rate: entered as all-day shoulder"
    if issue.startswith("demand charges"):
        return "demand charges aren't included"
    return issue


def coverage_problem(entities: dict, kind: str) -> str | None:
    """EM's own 24-hour check (Node-RED "Check"): enabled windows must cover the day once. None if they do."""
    slots = ([("peak", 3), ("offpeak", 3), ("shoulder", 3), ("additional", 1), ("free", 1)] if kind == "import"
             else [("export", 3)])
    count = [0] * MINUTES
    for name, n in slots:
        for i in range(1, n + 1):
            if not entities.get(f"input_boolean.other_{name}_{i}"):
                continue
            start = entities.get(f"input_datetime.other_{name}_{i}_start", "00:00:00")
            end = entities.get(f"input_datetime.other_{name}_{i}_end", "00:00:00")
            a, b = int(start[:2]) * 60 + int(start[3:5]), int(end[:2]) * 60 + int(end[3:5])
            for lo, hi in [(0, MINUTES)] if a == b else [(a, b)] if b > a else [(a, MINUTES), (0, b)]:
                for m in range(lo, hi):
                    count[m] += 1
    hhmm = lambda m: f"{m // 60:02d}:{m % 60:02d}"  # noqa: E731
    for m, c_ in enumerate(count):
        if c_ != 1:
            end = next((x for x in range(m, MINUTES) if count[x] != c_), MINUTES)
            what = "no" if c_ == 0 else "overlapping"
            return f"{kind.capitalize()} times {hhmm(m)}-{hhmm(end)} have {what} period{'s' if c_ else ''}"
    return None


def hand_made(em_tariffs: Path) -> list[dict]:
    """The plans EM lists today (its catalogue's index.json and files), for the browser."""
    index = json.loads((em_tariffs / "index.json").read_text(encoding="utf-8"))
    plans = []
    for entry in index.get("plans", []):
        path = em_tariffs / entry["file"]
        if not path.exists():
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("version") == 3:
            from check_catalogue import coverage_problem_v3
            problems = [p for p in (coverage_problem_v3(doc[f"{k}_periods"], k) for k in ("import", "export")) if p]
        else:
            problems = [p for p in (coverage_problem(doc["entities"], k) for k in ("import", "export")) if p]
        plans.append({
            "file": entry["file"],
            "label": entry["label"],
            "uta_plan_id": entry.get("plan_id") if entry.get("source") in ("uta", "eta") else None,
            "source": "hand",
            "status": "hand",
            "in_em": True,
            "losses": [],
            "notes": [],
            "problems": problems,
            "plan_id": None,
            # The index's own list (import_uta.py writes it for Energy Manager's postcode filter)
            "excluded_postcodes": entry.get("excluded_postcodes") or [],
            # The library's plan types (import_uta.py): the Plan Type filter. Hand-made plans have none.
            "types": entry.get("plan_types") or [],
            "github_url": EM_UPSTREAM_URL + entry["file"],
            # The index's state and network are what EM filters on (some files spell the network differently)
            "doc": doc | {"state": entry.get("state") or doc.get("state"), "dnsp": entry.get("dnsp") or doc.get("dnsp")},
        })
    return plans


def types_of(raw: dict) -> list[str]:
    """The library's plan types (its engine; import_uta.py writes the same into index.json)."""
    from engine.plan_types import plan_types
    return plan_types(raw)


def library_url(conv) -> str:
    """Base address of a plan file in the plan library (source_library.json)."""
    return f"https://github.com/{conv.SOURCE['repository']}/blob/{conv.SOURCE['branch']}/"


def from_uta(em_plans: list[dict], uta: Path, month: int, conv, unsupported: list | None, skipped: Counter) -> None:
    """Fill in catalogue plans that import_uta.py brought in from UTA (index "source": "uta", "plan_id"), and list
    (in `unsupported`, unless None) UTA's current residential plans that couldn't be converted."""
    wanted = {p["uta_plan_id"]: p for p in em_plans if p.get("uta_plan_id")}
    if not wanted:
        return
    from check_catalogue import load_brands
    brands = load_brands(str(uta))
    today = datetime.now(UTC).date().isoformat()
    for path in sorted((uta / "plans" / "AU" / "Electricity").glob("*/*/*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        if raw.get("customer_type") != "residential":
            skipped["not residential"] += 1
            continue
        if raw.get("controlled_load"):
            skipped["controlled load"] += 1
            continue
        p = wanted.get(raw.get("plan_id"))
        if p and conv.EM_DNSP.get(raw.get("dnsp")) != p["doc"]["dnsp"]:
            p = None
        if not p and (unsupported is None or (raw.get("effective_to") or "9") < today):
            continue
        rel = path.relative_to(uta).as_posix()
        try:
            _, issues = conv.convert_any(raw, month, brands)
        except conv.Unsupported as ex:
            if unsupported is not None:
                unsupported.append({"retailer": raw.get("retailer"), "plan": raw.get("plan"), "state": raw.get("region"),
                                    "dnsp": raw.get("dnsp"), "uta_file": rel, "reason": str(ex)})
            continue
        if not p:
            continue
        losses = [i for i in issues if not i.startswith(MINOR)]
        p.update({
            "source": "converted",
            "status": "loss" if losses else "faithful",
            "losses": [friendly(i) for i in losses],
            "notes": [friendly(i) for i in issues if i.startswith(MINOR)],
            "plan_id": raw.get("plan_id"),
            # The index's list when it has one, so the browser and Energy Manager agree; else the library's
            "excluded_postcodes": p["excluded_postcodes"] or raw.get("excluded_postcodes") or [],
            "uta_file": rel,
            "uta_url": library_url(conv) + rel,
            "source_url": (raw.get("source") or {}).get("url"),
        })


def dump(path: Path, data, pretty=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2 if pretty else None, separators=None if pretty else (",", ":"),
                  ensure_ascii=False)
        fh.write("\n")


def convert_library(uta: Path, month: int, conv, out: Path, by_state: dict, unsupported: list, skipped: Counter):
    """Convert UTA's residential, no-controlled-load plans; write them to <out>/tariffs/ and the browser's list."""
    index_plans = []
    from check_catalogue import SYDNEY, load_brands, plan_max_export_rate
    today = datetime.now(SYDNEY).date().isoformat()
    brands = load_brands(str(uta))  # converted plans use AER retailer names (CLAUDE.md, Decisions)
    if not brands:
        sys.exit("--convert needs the AER brand list from the UTA checkout (scripts/eme_brands.json)")
    for path in sorted((uta / "plans" / "AU" / "Electricity").glob("*/*/*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        if raw.get("customer_type") != "residential":
            skipped["not residential"] += 1
            continue
        if raw.get("controlled_load"):
            skipped["controlled load"] += 1
            continue
        if raw.get("effective_to") and raw["effective_to"] < today:  # as import_uta.py: ended plans stay out
            skipped["ended"] += 1
            continue
        rel = path.relative_to(uta).as_posix()
        try:
            doc, issues = conv.convert_any(raw, month, brands)
        except conv.Unsupported as ex:
            unsupported.append({"retailer": raw.get("retailer"), "plan": raw.get("plan"),
                                "state": raw.get("region"), "dnsp": raw.get("dnsp"),
                                "uta_file": rel, "reason": str(ex)})
            continue
        losses = [i for i in issues if not i.startswith(MINOR)]
        notes = [i for i in issues if i.startswith(MINOR)]
        file = conv.em_path(doc)
        dump(out / "tariffs" / file, doc, pretty=True)
        index_plans.append({k: doc[k] for k in ("provider", "plan", "state", "dnsp",
                                                "effective_from", "source_checked")}
                           | {"label": doc["name"], "file": file, "max_export_rate": plan_max_export_rate(doc)})
        by_state.setdefault(doc["state"], []).append({
            "file": file,
            "label": doc["name"],
            "source": "converted",
            "status": "loss" if losses else "faithful",
            "problems": [],
            "losses": [friendly(i) for i in losses],
            "notes": [friendly(i) for i in notes],
            "plan_id": raw.get("plan_id"),
            # Energy Made Easy: not sold at these postcodes, though their network is (the Postcode box hides it)
            "excluded_postcodes": raw.get("excluded_postcodes") or [],
            "types": types_of(raw),
            "uta_file": rel,
            "uta_url": library_url(conv) + rel,
            "source_url": (raw.get("source") or {}).get("url"),
            "doc": doc,
        })

    # EM catalogue: labels and file names must be unique or EM rejects the whole index
    labels = Counter(p["label"] for p in index_plans)
    files = Counter(p["file"] for p in index_plans)
    dupes = [k for k, v in (labels + files).items() if v > 1]
    if dupes:
        sys.exit(f"duplicate labels or files in the catalogue: {dupes[:5]}")
    keys = ("label", "file", "provider", "plan", "state", "dnsp", "effective_from", "source_checked", "max_export_rate")
    dump(out / "tariffs" / "index.json", {
        "format": "energy_manager_tariff_index", "version": conv.PLAN_FILE_VERSION,
        "updated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "plans": [{k: p[k] for k in keys} | ({"version": conv.PLAN_FILE_VERSION} if conv.PLAN_FILE_VERSION == 3 else {})
                  for p in sorted(index_plans, key=lambda p: p["label"])],
    }, pretty=True)
    return index_plans


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--em-tariffs", default=str(HERE.parent / "tariffs"),
                    help="EM's catalogue folder (index.json + plan files); default this repo's tariffs/")
    ap.add_argument("--postcodes", default=str(HERE.parent / "postcodes.json"),
                    help="the postcode table for the Postcode box; default this repo's postcodes.json")
    ap.add_argument("--uta-repo", "--eta-repo", help="Utility Tariff Assistant checkout: plan details for imported plans, "
                                       "its plans with --convert, and its postcode table if postcodes.json is missing")
    ap.add_argument("--convert", action="store_true",
                    help="also convert UTA's plans (into <out>/tariffs/ and the browser); needs --uta-repo")
    ap.add_argument("--out", default="_build")
    ap.add_argument("--month", type=int, default=datetime.now().month)
    a = ap.parse_args()
    if a.convert and not a.uta_repo:
        ap.error("--convert needs --uta-repo")

    uta = Path(a.uta_repo).resolve() if a.uta_repo else None
    sys.path.insert(0, str(HERE))
    import uta_to_em as conv  # the UTA engine is only imported when converting
    if uta:
        sys.path.insert(0, conv.engine_root(uta))

    out = Path(a.out)
    for sub in ("tariffs", "site"):
        shutil.rmtree(out / sub, ignore_errors=True)

    # The catalogue EM reads (tariffs/index.json and its files), shown as In Energy Manager
    em_plans = hand_made(Path(a.em_tariffs))
    by_state: dict[str, list] = {}
    for p in em_plans:
        by_state.setdefault(p["doc"]["state"], []).append(p)

    # Catalogue plans imported from UTA (import_uta.py): their UTA plan, Energy Made Easy link, postcodes and
    # what was simplified, from UTA's library
    unsupported, index_plans, skipped = [], [], Counter()
    if uta:
        from_uta(em_plans, uta, a.month, conv, None if a.convert else unsupported, skipped)
        if a.convert:
            skipped.clear()

    # Converted UTA plans, only with --convert; marked In Energy Manager when the catalogue has the same label
    if a.convert:
        converted: dict[str, list] = {}
        index_plans = convert_library(uta, a.month, conv, out, converted, unsupported, skipped)
        em_labels = {p["label"] for p in em_plans}
        for state, plans in converted.items():
            state_plans = by_state.setdefault(state, [])
            for p in plans:
                if p["label"] in em_labels:
                    continue  # already listed from the catalogue
                if any(q["file"] == p["file"] for q in state_plans):
                    # Same file name = same retailer, plan, state, network and start date (the naming pattern):
                    # the catalogue's plan is the one EM lists, so it stays and the converted copy is left out
                    skipped["already in the catalogue"] += 1
                    continue
                p["in_em"] = False
                state_plans.append(p)

    built = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    site = out / "site"
    shutil.copytree(SITE_SRC, site)
    # The plan library's name and link (source_library.json), so a rename is one edit
    page = (site / "index.html").read_text(encoding="utf-8")
    page = page.replace("{{SOURCE_NAME}}", html.escape(conv.SOURCE["name"]))
    page = page.replace("{{SOURCE_URL}}", html.escape(f"https://github.com/{conv.SOURCE['repository']}"))
    (site / "index.html").write_text(page, encoding="utf-8")
    for state, plans in by_state.items():
        plans.sort(key=lambda p: p["label"])
        dump(site / "data" / f"{state}.json", {"state": state, "plans": plans})
    dump(site / "data" / "unsupported.json", {"plans": unsupported})

    # Postcode -> EM network names (and Energy Made Easy plan counts): this repo's postcodes.json (the import copies
    # it from the plan library), else the library checkout's own table. Facts from the AER's CDR data.
    own = Path(a.postcodes)
    table_path = uta / "plans" / "AU" / "postcodes.json" if uta else None
    if own.exists():
        table = json.loads(own.read_text(encoding="utf-8"))
    elif table_path and table_path.exists():
        table = conv.em_postcodes(json.loads(table_path.read_text(encoding="utf-8")))
    else:
        table = None
    if table:
        dump(site / "data" / "postcodes.json", {"updated_at": table.get("updated_at"),
                                                "source": table.get("source"), "postcodes": table["postcodes"]})
    networks: dict[str, set] = {}
    for state, plans in by_state.items():
        for p in plans:
            networks.setdefault(p["doc"]["dnsp"], set()).add(state)

    dump(site / "data" / "library.json", {
        "format": "em_tariff_site", "version": 1, "built_at": built, "month": a.month,
        # Converted plans listed (from UTA in the catalogue, or --convert); "extra": converted plans not in EM
        "converted": a.convert or any(p["source"] == "converted" for p in em_plans),
        "extra": a.convert,
        "source": {"name": conv.SOURCE["name"], "url": f"https://github.com/{conv.SOURCE['repository']}",
                   "files": library_url(conv)},
        "postcodes": bool(table),
        # The battery rules the About page states (scripts/em_rules.json), so it never goes stale
        "plan_file_version": conv.PLAN_FILE_VERSION,  # what this branch's converted plans are (About says what EM holds)
        "rules": {"battery_export_min_rate": conv.BATTERY_EXPORT_MIN_RATE,
                  "grid_charge_min_spread": conv._RULES["grid_charging"]["min_spread"],
                  "battery_floor": conv._RULES["battery_export"]["floor_when_on"],
                  "charge_cost_from": conv.CHARGE_COST_FROM},
        "states": {s: len(p) for s, p in sorted(by_state.items())},
        "networks": {n: sorted(s) for n, s in sorted(networks.items())},
        "counts": {
            "hand": sum(p["source"] == "hand" for p in em_plans),
            "catalogue": len(em_plans),
            "hand_problems": sum(bool(p["problems"]) for p in em_plans),
            "in_em": sum(bool(p.get("in_em")) for ps in by_state.values() for p in ps),
            "faithful": sum(p["status"] == "faithful" for ps in by_state.values() for p in ps),
            "loss": sum(p["status"] == "loss" for ps in by_state.values() for p in ps),
            "unsupported": len(unsupported),
            "skipped_controlled_load": skipped["controlled load"],
            "skipped_not_residential": skipped["not residential"],
        },
    })
    print(f"{len(em_plans)} catalogue plans ({sum(bool(p['problems']) for p in em_plans)} fail EM's 24-hour check)"
          + (f", {len(index_plans)} converted, {len(unsupported)} unsupported, skipped {dict(skipped)}"
             if a.convert else ", no conversion") + f" -> {out}")


if __name__ == "__main__":
    main()
