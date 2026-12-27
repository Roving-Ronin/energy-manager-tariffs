#!/usr/bin/env python3
"""Check the v3 converter against the library's own pricing engine, plan by plan.

Converts every current residential plan without a controlled load (what the import would) with
uta_to_em.convert_v3, checks each file with check_catalogue.check_periods, and compares its price at every --step
minutes of every weekday in every month with the engine's. Writes nothing. Exits 1 if any file fails a check or
any price differs. A full run (every 5 minutes) takes about 8 minutes on two cores.

    python3 scripts/verify_v3.py --uta-repo ../Utility-Tariff-Assistant
    python3 scripts/verify_v3.py --uta-repo ../Utility-Tariff-Assistant --state NSW --step 15
"""
import argparse
import collections
import json
import sys
import time
from datetime import date
from pathlib import Path

import check_catalogue as cc
import uta_to_em as u


def price_differences(raw: dict, doc: dict, step: int, load_plan) -> tuple | None:
    """The first (kind, weekday, month, minute, engine rate, file rates) where the file and the engine differ."""
    plan = load_plan(raw)
    for d in range(7):
        for m in range(1, 13):
            season = plan.season_for_month(m) if plan.seasons else None
            for kind, stream, periods in (("import", plan.import_, doc["import_periods"]),
                                          ("export", plan.export, doc["export_periods"])):
                line = u.timeline(stream, d, season)
                today = [p for p in periods if cc.period_applies(p, d, m)]
                spill = [p for p in periods if cc.period_applies(p, (d - 1) % 7, m) and cc.period_minutes(p)[1]]
                for minute in range(0, 1440, step):
                    want = round(u.base_rate(line[minute]) or 0.0, 5)
                    got = [p["tariff"] for p in today if any(lo <= minute < hi for lo, hi in cc.period_minutes(p)[0])] + \
                          [p["tariff"] for p in spill if any(lo <= minute < hi for lo, hi in cc.period_minutes(p)[1])]
                    if got != [want]:
                        return kind, cc.DAY_NAMES[d], m, f"{minute // 60:02d}:{minute % 60:02d}", want, got
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--uta-repo", required=True, help="a Utility Tariff Assistant checkout")
    ap.add_argument("--state", help="one state only (e.g. NSW)")
    ap.add_argument("--step", type=int, default=5, help="minutes between price checks (default 5)")
    args = ap.parse_args()
    sys.path.insert(0, u.engine_root(args.uta_repo))
    from engine.model import load_plan

    brands = cc.load_brands(args.uta_repo)
    today = str(date.today())
    files = sorted(Path(args.uta_repo, "plans", "AU", "Electricity").glob(f"{args.state or '*'}/*/*.json"))
    counts, unsupported, errors, mismatches, periods = collections.Counter(), collections.Counter(), [], [], collections.Counter()
    started = time.time()
    for f in files:
        raw = json.loads(f.read_text(encoding="utf-8"))
        if raw.get("customer_type") != "residential" or raw.get("controlled_load") or \
                (raw.get("effective_to") and raw["effective_to"] < today):
            continue
        try:
            doc, _ = u.convert_v3(raw, brands)
        except u.Unsupported as ex:
            counts["unsupported"] += 1
            unsupported[str(ex).split(":")[0][:70]] += 1
            continue
        counts["converted"] += 1
        periods[(len(doc["import_periods"]), len(doc["export_periods"]))] += 1
        rep = cc.Report()
        cc.check_periods(f.name, doc, rep)
        if rep.errors:
            errors.append((f.name, rep.errors[0][1]))
            continue
        if diff := price_differences(raw, doc, args.step, load_plan):
            mismatches.append((f.name, diff))
    print(f"{counts['converted']} converted, {counts['unsupported']} unsupported, {time.time() - started:.0f} s")
    for why, n in unsupported.most_common():
        print(f"  unsupported: {n} x {why}")
    most = (max((i for i, _ in periods), default=0), max((e for _, e in periods), default=0))
    print(f"most periods in one plan: {most[0]} import, {most[1]} export")
    for name, message in errors[:20]:
        print(f"CHECK FAILED: {name}: {message}")
    for name, diff in mismatches[:20]:
        print(f"PRICE DIFFERS: {name}: {diff}")
    print(f"{len(errors)} failed the v3 checks, {len(mismatches)} priced differently from the engine "
          f"(every {args.step} minutes of every weekday x month)")
    return int(bool(errors or mismatches))


if __name__ == "__main__":
    sys.exit(main())
