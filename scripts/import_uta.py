#!/usr/bin/env python3
"""Bring Utility Tariff Assistant's plans into Energy Manager's catalogue (tariffs/ and tariffs/index.json).

Converts UTA's residential, no-controlled-load plans with uta_to_em.py and rewrites the converted part of the
catalogue; hand-made and submitted plans are left as they are, except as scripts/handmade_plans.json says:

- Plans UTA has ended (effective_to before today) are left out.
- Index entries of converted plans carry "limitations" (what Energy Manager can't hold exactly: uta_to_em.LIMITATIONS),
  "plan_types" (the library's: Single Rate or Time of Use, Demand, EV Plan) and
  "excluded_postcodes" (postcodes on the plan's network where Energy Made
  Easy says it isn't sold), when there are any: for Energy Manager's postcode filter and the browser's Postcode box.
- postcodes.json (repo root): the library's postcode table with Energy Manager's network names, rewritten when its
  data changes, so the browser and Energy Manager can read postcodes from this repo alone.
- scripts/em_overrides.json: Energy Manager choices from hand-made plans, applied to every converted version.
- handmade_plans.json "replace": the hand-made plan goes once a converted plan with its retailer, plan, state and
  network is in; "keep": it stays, and the converted plans it lists in "hide" stay out.
- scripts/catalogue_filters.json: which converted plans this branch leaves out (by plan type, which includes what
  Energy Manager can't hold exactly, by retailer or by plan ID, with plan IDs that are always let in). main-v2 leaves out the plans plan-file v2 can't hold exactly.
- Converted plans are marked in the index with "source": "uta" and their "plan_id" (Energy Manager ignores extra
  index keys), so the next run knows which entries are its own.

Nothing is written unless the whole result passes check_catalogue.py.

    python3 scripts/import_uta.py --uta-repo ../Utility-Tariff-Assistant --report report.md
    python3 scripts/import_uta.py --uta-repo ../Utility-Tariff-Assistant --dry-run
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
from collections import Counter
from datetime import date, datetime, UTC
from pathlib import Path

HERE = Path(__file__).resolve().parent
OWN = {"uta", "eta"}  # index "source" of the import's own entries; "eta" is the marker before the rename
MAX_DROP = 0.2  # most of the UTA plans in the catalogue may not disappear in one run
REPO = HERE.parent


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(path: Path, doc) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)  # plans live in state folders (tariffs/NSW/…)
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def key(retailer: str, plan: str, state: str, dnsp: str) -> tuple[str, str, str, str]:
    return (retailer.lower(), plan.lower(), state, dnsp.lower())


def plan_id_of(doc) -> str:
    """The UTA plan ID from the plan name's trailing "(…)", without a feed-in option."""
    import uta_to_em as conv  # main() puts scripts/ on the path
    return conv.split_plan(doc["plan"])[1].split(" FiT ")[0]


def base_plan(doc) -> str:
    """The plan name without its plan ID: what overrides and handmade_plans.json match on."""
    import uta_to_em as conv
    return conv.split_plan(doc["plan"])[0]


def apply_overrides(doc, overrides) -> list[str]:
    k = key(doc["provider"], base_plan(doc), doc["state"], doc["dnsp"])
    used = []
    for o in overrides:
        if key(o["retailer"], o["plan"], o["state"], o["dnsp"]) == k:
            for entity, value in o["settings"].items():
                if doc.get("version") == 3:
                    override_v3(doc, entity, value)
                    continue
                if entity not in doc["entities"]:
                    raise SystemExit(f"em_overrides.json: {entity} isn't an Energy Manager setting")
                doc["entities"][entity] = value
            used.append(o["why"])
    return used


GRID_CHARGE_SETTING = re.compile(r"input_boolean\.other_(offpeak|shoulder|additional)_bat_\d")


def override_v3(doc: dict, entity: str, value) -> None:
    """An em_overrides.json setting (written as a v2 helper) on a v3 plan file. Only the ones a v3 file can hold the
    same way are taken; any other stops the import, so no override is quietly lost."""
    free = [p for p in doc["import_periods"] if p["type"] == "free"]
    if entity == "input_boolean.other_free_force_import":
        doc["settings"]["free_force_import"] = value
    elif entity in ("input_boolean.other_free_import_limit", "input_number.other_free_kwh",
                    "input_number.other_free_excess_tariff"):
        if not free:
            raise SystemExit(f"em_overrides.json: {entity} for {doc['name']}, which has no free period")
        for p in free:
            if entity.endswith("import_limit") and value is False:
                p["import_limit_kwh"], p["excess_tariff"] = None, 0
            elif entity.endswith("free_kwh"):
                p["import_limit_kwh"] = value
            elif entity.endswith("excess_tariff"):
                p["excess_tariff"] = value
    elif GRID_CHARGE_SETTING.fullmatch(entity) and value is False:
        # v2's "no grid charging in this window": v3 periods don't map to v2's slots, so no grid charging at all
        for p in doc["import_periods"]:
            if p["type"] != "free":
                p["allow_battery_charging"] = False
    else:
        raise SystemExit(f"em_overrides.json: {entity} = {value!r} has no v3 equivalent yet (add one in override_v3)")


def with_rate(entry: dict, rate: float) -> dict:
    """The index entry with "max_export_rate" set, placed after "source_checked" as in converted entries."""
    out = {}
    for k, v in entry.items():
        if k != "max_export_rate":
            out[k] = v
        if k == "source_checked":
            out["max_export_rate"] = rate
    out.setdefault("max_export_rate", rate)
    return out


def with_version(entry: dict, doc: dict, rules: dict) -> dict:
    """On a catalogue that holds more than one plan-file version (main-v3: v2 hand-made plans and v3 converted ones),
    the entry says its file's version, so an Energy Manager that can't read it skips it (proposal §3.3)."""
    if len(rules.get("plan_versions", [])) > 1:
        return entry | {"version": doc["version"]}
    return {k: v for k, v in entry.items() if k != "version"}


def excluded_postcodes(raw: dict) -> list[str]:
    """The library plan's excluded_postcodes as the index holds them: sorted, unique 4-digit postcodes."""
    return sorted({str(p) for p in raw.get("excluded_postcodes") or [] if str(p).isdigit() and len(str(p)) == 4})


def types_of(raw: dict) -> list[str]:
    """The library's plan types for the plan (its engine's plan_types: Single Rate or Time of Use, Demand, EV Plan),
    so the browser's Plan Type filter, and Energy Manager if it wants, match the library's. Controlled Load never
    appears: those plans aren't converted."""
    from engine.plan_types import plan_types  # the library's engine (main() puts it on the path)
    return plan_types(raw)


FILTER_SECTIONS = ("leave_out_plan_types", "leave_out_retailers", "leave_out_plan_ids", "always_include_plan_ids")

# The switches in catalogue_filters.json "leave_out_plan_types": the library's plan types and what Energy Manager can't
# hold exactly (uta_to_em.LIMITATIONS), one name each. "Demand" is both the plan type and the demand_charge limitation:
# the library sets both from the plan's demand charges, so they always pick out the same plans.
PLAN_KINDS = {
    "Single Rate": ("type", "Single Rate"),
    "Time of Use": ("type", "Time of Use"),
    "Demand": ("type", "Demand"),
    "EV Plan": ("type", "EV Plan"),
    "Weekend Rates": ("limitation", "weekend_rates"),
    "Seasonal Rates": ("limitation", "seasonal_rates"),
    "Block Tiers": ("limitation", "block_tiers"),
    "Shared Feed-in Cap": ("limitation", "shared_feed_in_cap"),
    "Free Cap Rate Unknown": ("limitation", "free_cap_rate_unknown"),
    # Decided before conversion, from the library plan itself (Justin, 2026-12-04: residential only, no controlled
    # load). A controlled-load plan let in still isn't converted: uta_to_em.convert refuses it (EM can't hold it).
    "Business": ("plan", "business"),
    "Controlled Load": ("plan", "controlled_load"),
}
SAME_AS = {"demand_charge": "Demand"}  # limitations named by a plan type above


def plan_kinds(raw: dict) -> set[str]:
    """The PLAN_KINDS names known from the library plan before converting it: Business, Controlled Load."""
    return ({"Business"} if raw.get("customer_type") != "residential" else set()) \
        | ({"Controlled Load"} if raw.get("controlled_load") else set())


def kinds_of(types: list[str], limits: list[str], before: set[str] = frozenset()) -> set[str]:
    """The PLAN_KINDS names that describe a plan, from its plan types and limitations (and plan_kinds)."""
    names = {n for n, (what, v) in PLAN_KINDS.items()
             if (what == "type" and v in types) or (what == "limitation" and v in limits)}
    return names | {SAME_AS[lim] for lim in limits if lim in SAME_AS} | set(before)


def load_filters(path: Path, limitations, plan_types) -> dict:
    """catalogue_filters.json, checked: "leave_out_plan_types" has a true/false switch for every plan type and
    limitation (no more, no less), and the lists map plan IDs or retailers to a reason. A mistake stops the import
    rather than letting plans in or out by surprise."""
    covered = {v for what, v in PLAN_KINDS.values() if what != "plan"} | set(SAME_AS)
    missing = [x for x in [*plan_types, *limitations] if x not in covered]
    if missing:  # catalogue_rules.json gained a type or limitation: give it a switch in PLAN_KINDS
        raise SystemExit(f"import_uta.PLAN_KINDS has no switch for {', '.join(missing)}")
    f = load(path)
    problems = []
    if f.get("format") != "em_catalogue_filters" or f.get("version") != 1:
        problems.append('format must be "em_catalogue_filters", version 1')
    for section in FILTER_SECTIONS:
        if not isinstance(f.get(section), dict):
            problems.append(f"{section} is missing")
    switches = {k: v for k, v in (f.get("leave_out_plan_types") or {}).items() if k != "about"}
    for k, v in switches.items():
        if k not in PLAN_KINDS:
            problems.append(f"leave_out_plan_types: {k!r} isn't one of {', '.join(PLAN_KINDS)}")
        elif not isinstance(v, bool):
            problems.append(f"leave_out_plan_types: {k} must be true or false")
    for k in PLAN_KINDS:
        if k not in switches:
            problems.append(f"leave_out_plan_types: {k} is missing (true or false)")
    for section in FILTER_SECTIONS[1:]:
        lst = (f.get(section) or {}).get("list")
        if not isinstance(lst, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in lst.items()):
            problems.append(f'{section}: "list" must map names or plan IDs to a reason')
    if f.get("plan_file_version", 2) not in (2, 3):
        problems.append("plan_file_version must be 2 or 3")
    if problems:
        raise SystemExit(f"{path.name}: " + "; ".join(problems))
    return f


def filtered_out(f: dict, plan_id: str, retailer: str, types: list[str], limits: list[str],
                 before: set[str] = frozenset()) -> str | None:
    """Why the filters leave the plan out, or None."""
    if plan_id in f["always_include_plan_ids"]["list"]:
        return None
    if plan_id in f["leave_out_plan_ids"]["list"]:
        return "plan ID"
    if retailer in f["leave_out_retailers"]["list"]:
        return "retailer"
    kinds = kinds_of(types, limits, before)
    for name in PLAN_KINDS:  # in PLAN_KINDS' order, so the report names the same reason each run
        if name in kinds and f["leave_out_plan_types"].get(name) is True:
            return name
    return None


def convert_all(uta: Path, month: int, conv, brands, today: date, hidden: set[str], overrides, filters):
    """Converted docs (not ended, not hidden, not filtered) and counts of what was left out (and filtered)."""
    docs, left_out, unsupported, filtered, filtered_ids = [], Counter(), Counter(), Counter(), set()
    for path in sorted((uta / "plans" / "AU" / "Electricity").glob("*/*/*.json")):
        raw = load(path)
        # Business and controlled-load plans: the filters decide before converting (most are never convertible)
        why = filtered_out(filters, raw.get("plan_id") or "", "", [], [], plan_kinds(raw))
        if why in ("Business", "Controlled Load"):
            filtered[why] += 1
            continue
        if raw.get("effective_to") and raw["effective_to"] < today.isoformat():
            left_out["ended"] += 1
            continue
        try:
            doc, issues = (conv.convert_v3(raw, brands) if filters.get("plan_file_version", 2) == 3
                           else conv.convert(raw, month, brands))
        except conv.Unsupported as ex:
            unsupported[str(ex).split(":")[0][:60]] += 1
            continue
        if plan_id_of(doc) in hidden:
            left_out["hidden (a hand-made plan disagrees)"] += 1
            continue
        doc["_overrides"] = apply_overrides(doc, overrides)
        # Postcodes on its network where Energy Made Easy says it isn't sold (index field, not in the plan file)
        doc["_excluded"] = excluded_postcodes(raw)
        doc["_types"] = types_of(raw)
        doc["_limits"] = conv.limitations(raw, issues)
        why = filtered_out(filters, plan_id_of(doc), doc["provider"], doc["_types"], doc["_limits"], plan_kinds(raw))
        if why:
            filtered[why] += 1
            filtered_ids.add(plan_id_of(doc))
            continue
        docs.append(doc)
    return docs, left_out, unsupported, filtered, filtered_ids


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--uta-repo", "--eta-repo", required=True, help="Utility Tariff Assistant checkout")
    ap.add_argument("--tariffs", default=str(REPO / "tariffs"))
    ap.add_argument("--postcodes", default=str(REPO / "postcodes.json"),
                    help="the postcode table to write (from the library's plans/AU/postcodes.json)")
    ap.add_argument("--month", type=int, default=12, help="season to convert (default December)")
    ap.add_argument("--today", help="YYYY-MM-DD (default: today in Sydney)")
    ap.add_argument("--dry-run", action="store_true", help="report only; write nothing")
    ap.add_argument("--report", help="write a Markdown report (for the pull request)")
    ap.add_argument("--write-on-error", action="store_true",
                    help="write the result even if its checks fail (still exits 1): for a review branch, never main-v2")
    ap.add_argument("--filters", default=str(HERE / "catalogue_filters.json"),
                    help="which converted plans to leave out (default scripts/catalogue_filters.json)")
    ap.add_argument("--allow-drop", action="store_true",
                    help="write even if UTA gives far fewer plans than the catalogue holds (see MAX_DROP)")
    a = ap.parse_args()

    uta = Path(a.uta_repo).resolve()
    sys.path.insert(0, str(HERE))
    import uta_to_em as conv
    sys.path.insert(0, conv.engine_root(uta))
    import check_catalogue
    from check_catalogue import SYDNEY, check_postcodes, load_brands

    today = date.fromisoformat(a.today) if a.today else datetime.now(SYDNEY).date()
    tariffs = Path(a.tariffs)
    brands = load_brands(str(uta))
    if not brands:
        sys.exit("needs the AER brand list from the UTA checkout (scripts/eme_brands.json)")
    overrides = load(HERE / "em_overrides.json")["overrides"]
    handmade = load(HERE / "handmade_plans.json")
    hidden = {pid for k in handmade["keep"].values() for pid in k.get("hide", [])}
    rules = load(HERE / "catalogue_rules.json")
    filters = load_filters(Path(a.filters), rules["limitations"]["values"], rules["plan_types"]["values"])

    index = load(tariffs / "index.json")
    own = [e for e in index["plans"] if e.get("source") in OWN]
    others = [e for e in index["plans"] if e.get("source") not in OWN]

    docs, left_out, unsupported, filtered, filtered_ids = convert_all(uta, a.month, conv, brands, today, hidden, overrides, filters)
    converted_keys = {key(d["provider"], base_plan(d), d["state"], d["dnsp"]) for d in docs}

    kept, replaced = [], []
    for e in others:
        r = handmade["replace"].get(e["file"])
        if r and key(r["retailer"], r["plan"], e["state"], e["dnsp"]) in converted_keys:
            replaced.append((e, r["why"]))
        else:
            # Hand-made and submitted plans get the index's "max_export_rate" from their own file too
            own_doc = load(tariffs / e["file"])
            rate = check_catalogue.plan_max_export_rate(own_doc)
            kept.append(with_version(with_rate(e, rate), own_doc, rules))

    new_entries, files = [], {}
    taken_labels = {e["label"] for e in kept}
    taken_files = {e["file"] for e in kept}
    for d in sorted(docs, key=lambda d: (d["state"], d["dnsp"], d["provider"], d["plan"], d["effective_from"], d["name"])):
        file = conv.em_path(d)
        if d["name"] in taken_labels or file in taken_files:
            left_out["label or file name already in the catalogue"] += 1
            continue
        taken_labels.add(d["name"])
        taken_files.add(file)
        d.pop("_overrides")
        excluded = d.pop("_excluded")
        types = d.pop("_types")
        limits = d.pop("_limits")
        files[file] = d
        new_entries.append({"label": d["name"], "file": file, "provider": d["provider"], "plan": d["plan"],
                            "state": d["state"], "dnsp": d["dnsp"], "effective_from": d["effective_from"],
                            "source_checked": d["source_checked"],
                            "max_export_rate": check_catalogue.plan_max_export_rate(d),
                            "source": "uta", "plan_id": plan_id_of(d)}
                           | ({"version": d["version"]} if len(rules.get("plan_versions", [])) > 1 else {})
                           | ({"plan_types": types} if types else {})
                           | ({"limitations": limits} if limits else {})
                           | ({"excluded_postcodes": excluded} if excluded else {}))

    old_files = {e["file"] for e in own}
    # A sudden drop means something upstream changed (UTA's folders moved once, which made every plan vanish),
    # not that most plans ended: refuse rather than empty the catalogue.
    # Catalogue plans the filters now leave out count as present here: switching a filter on is a choice, not a
    # sudden drop. (Plans that were never in the catalogue, like business ones, don't count.)
    still_there = len(new_entries) + len(filtered_ids & {e.get("plan_id") for e in own})
    if own and still_there < len(own) * (1 - MAX_DROP) and not a.allow_drop:
        print(f"UTA gave {len(new_entries)} plans; the catalogue has {len(own)} from UTA. Over {MAX_DROP:.0%} fewer, "
              "so nothing was written: check the UTA checkout (or pass --allow-drop).")
        return 1
    added = sorted(set(files) - old_files)
    removed = sorted(old_files - set(files))
    changed = sorted(f for f in set(files) & old_files
                     if load(tariffs / f) != files[f])
    new_index = {"format": index["format"], "version": rules["version"],
                 "updated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 "plans": sorted(kept + new_entries, key=lambda e: (e["state"], e["dnsp"], e["provider"],
                                                                     e["plan"], e["effective_from"], e["label"]))}

    # Check the whole result in a scratch copy before touching tariffs/.
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp) / "tariffs"
        scratch.mkdir()
        for e in kept:
            (scratch / e["file"]).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(tariffs / e["file"], scratch / e["file"])
        for f, d in files.items():
            dump(scratch / f, d)
        dump(scratch / "index.json", new_index)
        rep = check_catalogue.check_catalogue(scratch, brands, today)
        # The postcode table (postcode -> Energy Manager networks), copied so nothing has to read the library
        postcodes_path = Path(a.postcodes)
        library_table = uta / "plans" / "AU" / "postcodes.json"
        postcodes = conv.em_postcodes(load(library_table)) if library_table.exists() else None
        if postcodes is not None:
            dump(Path(tmp) / "postcodes.json", postcodes)
            check_postcodes(Path(tmp) / "postcodes.json", rep)
    old_postcodes = load(postcodes_path) if postcodes_path.exists() else None
    postcodes_changed = postcodes is not None and postcodes != old_postcodes

    per_network = Counter((e["state"], e["dnsp"]) for e in new_index["plans"])
    lines = [
        f"## {conv.SOURCE['name']} → Energy Manager catalogue",
        "",
        f"- **{len(new_index['plans'])}** plans in the catalogue: {len(new_entries)} from UTA, {len(kept)} hand-made",
        f"- Left out by `catalogue_filters.json`: **{sum(filtered.values())}**",
        f"- From UTA: **{len(added)}** added, **{len(changed)}** updated, **{len(removed)}** removed",
        f"- Hand-made plans replaced by their UTA version: **{len(replaced)}**",
        "- Postcode table: " + ("not in the library checkout, left as it was" if postcodes is None else
                                 f"**{len(postcodes['postcodes'])}** postcodes"
                                 + (" (updated)" if postcodes_changed else " (unchanged)")),
        f"- Checks: **{len(rep.errors)}** errors, {len(rep.warnings)} warnings",
        "",
        "### Plans per network", "", "| State | Network | Plans |", "|---|---|---|",
        *[f"| {s} | {n} | {c} |" for (s, n), c in sorted(per_network.items())],
        "", "### Left out by catalogue_filters.json", "",
        *([f"- {why}: {c}" for why, c in filtered.most_common()] or ["- none"]),
        "", "### Left out", "",
        *[f"- {why}: {c}" for why, c in left_out.most_common()],
        *[f"- unsupported, {why}: {c}" for why, c in unsupported.most_common()],
    ]
    if replaced:
        lines += ["", "### Hand-made plans replaced", "", *[f"- `{e['file']}`: {why}" for e, why in replaced]]
    used = [o for o in overrides if key(o["retailer"], o["plan"], o["state"], o["dnsp"]) in converted_keys]
    if used:
        lines += ["", "### Energy Manager choices kept from hand-made plans", "",
                  *[f"- {o['retailer']} {o['plan']} ({o['state']}, {o['dnsp']}): {o['why']}" for o in used]]
    if rep.errors:
        lines += ["", "### Errors (nothing written)", "", *[f"- `{f}`: {m}" for f, m in rep.errors[:50]]]
    report = "\n".join(lines) + "\n"
    print(report)
    if a.report:
        Path(a.report).write_text(report, encoding="utf-8")
    if rep.errors and not a.write_on_error:
        return 1
    if a.dry_run:
        return 0

    for e, _ in replaced:
        (tariffs / e["file"]).unlink(missing_ok=True)
    for f in removed:
        (tariffs / f).unlink(missing_ok=True)
    for folder in tariffs.iterdir():  # a state folder left empty
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    for f in added + changed:
        dump(tariffs / f, files[f])
    dump(tariffs / "index.json", new_index)
    if postcodes_changed:
        dump(postcodes_path, postcodes)
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main())
