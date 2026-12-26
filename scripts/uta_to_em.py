#!/usr/bin/env python3
"""Prototype: convert Utility Tariff Assistant plans (ha_tariff_plan v1) to
Energy Manager custom tariff files (energy_manager_custom_tariff v1).

Usage:
  uta_to_em.py --uta-repo PATH [--month 12] [--out DIR] [--report report.csv] PLAN.json ...
  uta_to_em.py --uta-repo PATH --library [--state NSW] ...

EM's model (from em_helpers.yaml and the Node-RED "Check" validator):
  * one rate each for peak / shoulder / offpeak (up to 3 windows each),
    additional (1 window), free (1 window, rate 0, optional daily kWh cap)
  * export: up to 3 windows, each with its own rate, optional daily kWh cap
  * no weekday/weekend, no seasons, no demand, no controlled load, no import tiers
  * import windows and export windows must each tile 24h with no overlap
  * start == end means all day; end before start wraps midnight

So the converter flattens one representative weekday in one season into EM's
slots, then fills in EM's control settings by rule (see CONTROL RULES).
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import re
import sys
from pathlib import Path
from dataclasses import dataclass, field

DAY = 1440
REPRESENTATIVE_WEEKDAY = 2  # Wednesday
SATURDAY = 5

# EM's input_select.electricity_distributor options; the catalogue filter is
# a case-insensitive equality test, so index "dnsp" must match exactly.
EM_DNSP = {
    "Ausgrid": "Ausgrid", "AusNet Services": "Ausnet", "CitiPower": "CitiPower",
    "Endeavour Energy": "Endeavour", "Energex": "Energex", "Ergon Energy": "Ergon Energy",
    "Essential Energy": "Essential Energy", "Evoenergy": "Evoenergy", "Jemena": "Jemena",
    "Powercor": "Powercor", "SA Power Networks": "SA Power Networks",
    "TasNetworks": "TasNetworks", "United Energy": "United Energy",
}

POSTCODES_FORMAT = "energy_manager_postcodes"


def em_postcodes(table: dict) -> dict:
    """The catalogue's postcode table (postcodes.json) from the plan library's (UTA plans/AU/postcodes.json):
    postcode -> {Energy Manager network: plans Energy Made Easy lists there}. Networks Energy Manager doesn't have
    (WA) are dropped, and so are postcodes left with none. updated_at is the library table's, so the file only
    changes when the data does."""
    postcodes = {}
    for code, found in sorted((table.get("postcodes") or {}).items()):
        mapped = {EM_DNSP[d]: n for d, n in sorted(found.items()) if d in EM_DNSP}
        if mapped:
            postcodes[code] = mapped
    return {"format": POSTCODES_FORMAT, "version": 1, "updated_at": table.get("updated_at"),
            "source": f"{table.get('source') or 'AER Energy Product Reference Data'}; "
                      f"via the {SOURCE['name']} plan library, networks named as in Energy Manager",
            "postcodes": postcodes}


# Words a plan name repeats from the rest of the label (state, network), by UTA network name. Short forms as
# retailers write them in Energy Made Easy plan names.
STATE_WORDS = {
    "NSW": ["New South Wales", "NSW"], "ACT": ["Australian Capital Territory", "ACT"], "VIC": ["Victoria", "VIC"],
    "QLD": ["Queensland", "QLD"], "SA": ["South Australia", "SA"], "TAS": ["Tasmania", "TAS"],
}
NETWORK_WORDS = {
    "Ausgrid": ["Ausgrid"], "AusNet Services": ["AusNet Services", "AusNet"], "CitiPower": ["CitiPower"],
    "Endeavour Energy": ["Endeavour Energy", "Endeavour"], "Energex": ["Energex"],
    "Ergon Energy": ["Ergon Energy", "Ergon"], "Essential Energy": ["Essential Energy", "Essential"],
    "Evoenergy": ["Evoenergy", "Evo Energy", "ActewAGL"], "Jemena": ["Jemena"], "Powercor": ["Powercor"],
    "SA Power Networks": ["SA Power Networks", "SAPN"], "TasNetworks": ["TasNetworks", "Tas Networks"],
    "United Energy": ["United Energy"],
}


# ---------------- CONTROL RULES: from em_rules.json, so they can be changed without editing code ----
def engine_root(repo) -> str:
    """The folder holding the library's `engine` package: custom_components/<integration>/, whatever the
    integration is called (energy_tariff_assistant, or utility_tariff_assistant after the rename)."""
    found = sorted(Path(repo).glob("custom_components/*/engine/__init__.py"))
    if not found:
        raise SystemExit(f"no custom_components/*/engine in {repo}: is it a checkout of the plan library?")
    return str(found[0].parent.parent)


SOURCE = json.loads((Path(__file__).resolve().parent / "source_library.json").read_text(encoding="utf-8"))

_RULES = json.loads((Path(__file__).resolve().parent / "em_rules.json").read_text(encoding="utf-8"))
GRID_CHARGE_MIN_SPREAD = _RULES["grid_charging"]["min_spread"]          # peak minus cheapest rate before grid charging
BATTERY_EXPORT_MIN_RATE = _RULES["battery_export"]["min_rate"]          # feed-in rate before battery export (Justin: 0.30, 0.20 from 2026-12-24)
ROUND_TRIP = _RULES["battery_export"]["round_trip_efficiency"]
WEAR_COST = _RULES["battery_export"]["wear_cost"]
# What a stored kWh is taken to have cost (Justin, 2026-12-24): "grid" = the cheapest import rate; "solar" = the
# feed-in given up by storing solar instead of exporting it (the plan's lowest feed-in rate);
# "solar_when_no_grid_charging" = solar's, unless the plan grid-charges (then the battery may hold grid energy, and
# selling it for less than it cost would lose money). A free window makes it 0 in every case.
CHARGE_COST_FROM = _RULES["battery_export"].get("charge_cost_from", "grid")
if CHARGE_COST_FROM not in ("grid", "solar", "solar_when_no_grid_charging"):
    raise SystemExit(f"em_rules.json: battery_export.charge_cost_from {CHARGE_COST_FROM!r} isn't "
                     '"grid", "solar" or "solar_when_no_grid_charging"')
# export_N_battery_limit is the SoC floor EM won't export the battery below (EM dev, 2026-12-04)
BATTERY_EXPORT_SOC_LIMIT = _RULES["battery_export"]["floor_when_on"]
NO_BATTERY_EXPORT_SOC_LIMIT = _RULES["battery_export"]["floor_when_off"]
FREE_RESTRICT_UNDER = _RULES["free_window"]["battery_restrict_under"]
# The plan-file version this branch writes (catalogue_filters.json: main-v2 writes 2, main-v3 writes 3)
PLAN_FILE_VERSION = json.loads((Path(__file__).resolve().parent / "catalogue_filters.json")
                               .read_text(encoding="utf-8")).get("plan_file_version", 2)


@dataclass
class Slot:
    bucket: str          # peak / shoulder / offpeak / additional / free / export
    rate: float
    windows: list = field(default_factory=list)  # [(start_min, end_min)] end may be < start (wrap)
    cap_kwh: float = 0.0
    after_cap_rate: float | None = None


class Unsupported(Exception):
    pass


def hhmmss(m: int) -> str:
    m %= DAY
    return f"{m // 60:02d}:{m % 60:02d}:00"


def timeline(stream, weekday, season):
    """Period object for each minute of a day (same matching as engine.resolver)."""
    out = []
    default = stream.default_period
    for minute in range(DAY):
        hit = default
        for p in stream.periods:
            if not p.default and any(w.covers(weekday, minute, season) for w in p.windows):
                hit = p
                break
        out.append(hit)
    return out


def runs(mask):
    """Contiguous True runs as (start, end)
    a run touching both midnight ends is merged (wrap)."""
    res, start = [], None
    for i, v in enumerate(mask + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            res.append([start, i])
            start = None
    if len(res) > 1 and res[0][0] == 0 and res[-1][1] == DAY:
        res[-1][1] = res[0][1]
        res.pop(0)
    if res == [[0, DAY]]:
        return [(0, 0)]  # EM: start == end means all day
    return [(s, e % DAY) for s, e in res]


def base_rate(period):
    if period.tiered:
        return period.tiers[0].rate if period.tiers[0].rate is not None else None
    return period.rate


def after_rate(period, stream):
    if not period.tiered or len(period.tiers) < 2:
        return None
    t = period.tiers[1]
    return t.rate if t.rate is not None else base_rate(stream.period(t.use_period))


def build_import(stream, line, issues):
    ids = {p.id: p for p in line}
    free, priced = [], {}
    for pid, p in ids.items():
        r = base_rate(p)
        if r is None:
            raise Unsupported(f"import period {pid} has no first-tier rate")
        if p.tiered and r != 0:
            issues.append(f"import block tiers on {p.name}: first-tier rate used")
        if r == 0:
            free.append(p)
        else:
            priced.setdefault(round(r, 5), []).append(pid)
    rates = sorted(priced, reverse=True)
    names = {1: ["shoulder"], 2: ["peak", "offpeak"], 3: ["peak", "shoulder", "offpeak"],
             4: ["peak", "shoulder", "offpeak", "additional"]}.get(len(rates))
    if names is None:
        raise Unsupported(f"{len(rates)} distinct import rates (EM holds at most 4)")
    if len(rates) == 1:
        issues.append("flat import: mapped to an all-day shoulder period")
    if free and len(rates) == 2:
        names = ["peak", "shoulder"]  # hand-made free-window plans call the non-peak rate shoulder
    slots = []
    for bucket, r in zip(names, rates, strict=True):
        mask = [p.id in priced[r] for p in line]
        slots.append(Slot(bucket, r, runs(mask)))
    if len(free) > 1:
        raise Unsupported("more than one free import period")
    if free:
        p = free[0]
        s = Slot("free", 0.0, runs([q.id == p.id for q in line]))
        if p.tiered:
            s.cap_kwh = daily_cap(p)
            s.after_cap_rate = after_rate(p, stream)
            if s.after_cap_rate is None:
                issues.append(f"free window capped at {s.cap_kwh:g} kWh with no rate after the cap")
        slots.append(s)
    # 'additional' must be a single window: if the lowest rate has more, swap with offpeak
    for s in slots:
        limit = 1 if s.bucket in ("additional", "free") else 3
        if len(s.windows) > limit:
            raise Unsupported(f"{s.bucket} needs {len(s.windows)} windows (EM allows {limit})")
    return slots


MAX_DAILY_KWH = 100  # Energy Manager's limit for other_free_kwh and other_export_N_kwh (em_helpers.yaml)


def daily_cap(period) -> float:
    """A period's first-tier kWh cap, per day. EM holds 0 to 100 kWh; a bigger 'daily' cap is a data error
    (e.g. a yearly figure stored as daily: 10950 = 30 x 365), so the plan isn't converted until it's fixed."""
    cap = period.tiers[0].up_to_kwh or 0.0
    if period.tier_reset != "day":
        raise Unsupported(f"{period.name}'s kWh cap resets per {period.tier_reset}; EM's caps are per day")
    if cap > MAX_DAILY_KWH:
        hint = f" (looks like {cap / 365:g} kWh/day stored per year)" if cap % 365 == 0 else ""
        raise Unsupported(f"{period.name}'s cap of {cap:g} kWh/day is over EM's {MAX_DAILY_KWH}{hint}: fix it in UTA")
    return cap


def build_export(stream, line, issues):
    ids = []
    for p in line:
        if p.id not in ids:
            ids.append(p.id)
    slots = []
    for pid in ids:
        p = stream.period(pid)
        for win in runs([q.id == pid for q in line]):
            s = Slot("export", base_rate(p) or 0.0, [win])
            if p.tiered:
                s.cap_kwh = daily_cap(p)
                s.after_cap_rate = after_rate(p, stream)
            slots.append(s)
    if len(slots) > 3:
        raise Unsupported(f"export needs {len(slots)} windows (EM holds 3)")
    if any(s.cap_kwh for s in slots) and sum(1 for s in slots if s.cap_kwh) > 1:
        issues.append("one capped feed-in period split over 2 EM slots: each slot gets the full cap")
    for s in slots:
        if not s.cap_kwh:
            continue
        note = f"tiered feed-in: {s.rate} for {s.cap_kwh:g} kWh a day, then {s.after_cap_rate or 0}"
        if note not in issues:
            issues.append(note)
    # highest-paying first, so export_1 is the premium window (matches hand-made plans)
    slots.sort(key=lambda s: -s.rate)
    return slots


def em_entities(plan, imp, exp):
    e = {}
    def n(k, v):
        e[f"input_number.other_{k}"] = v

    def t(k, v):
        e[f"input_datetime.other_{k}"] = v

    def b(k, v):
        e[f"input_boolean.other_{k}"] = v


    by = {s.bucket: s for s in imp}
    for k in ("peak", "offpeak", "shoulder", "additional"):
        n(f"{k}_tariff", round(by[k].rate, 5) if k in by else 0)
    for k, count in (("peak", 3), ("offpeak", 3), ("shoulder", 3), ("additional", 1), ("free", 1)):
        wins = by[k].windows if k in by else []
        for i in range(1, count + 1):
            on = i <= len(wins)
            s, en = wins[i - 1] if on else (0, 0)
            t(f"{k}_{i}_start", hhmmss(s))
            t(f"{k}_{i}_end", hhmmss(en))
            b(f"{k}_{i}", on)

    # ---- control rules -------------------------------------------------
    priced = [s for s in imp if s.bucket != "free"]
    top = max(s.rate for s in priced)  # flat plans: one shoulder slot, so no grid charging
    cheapest = min(priced, key=lambda s: s.rate)
    free = by.get("free")
    charge_bucket = None
    if free is None and len(priced) > 1 and top - cheapest.rate >= GRID_CHARGE_MIN_SPREAD:
        charge_bucket = cheapest.bucket
    for k, count in (("offpeak", 3), ("shoulder", 3)):
        for i in range(1, count + 1):
            on = charge_bucket == k and k in by and i <= len(by[k].windows)
            b(f"{k}_bat_{i}", on)
            b(f"{k}_{i}_restrict", False)
            n(f"{k}_{i}_battery_restrict_under", 0)
    b("additional_bat_1", charge_bucket == "additional")
    b("free_bat_1", bool(free))
    b("free_1_restrict", bool(free))
    b("free_force_import", bool(free))
    b("free_import_limit", bool(free and free.cap_kwh))
    n("free_kwh", free.cap_kwh if free else 0)
    # v2: the import rate once the free allowance is used (0 when uncapped, as CONTRIBUTING says)
    n("free_excess_tariff", (free.after_cap_rate or 0) if free and free.cap_kwh else 0)
    n("free_1_battery_restrict_under", FREE_RESTRICT_UNDER if free else 0)

    solar_cost = min((s.rate for s in exp), default=0.0)  # the feed-in a stored solar kWh gave up
    if free:
        charge_cost = 0.0
    elif CHARGE_COST_FROM == "solar" or (CHARGE_COST_FROM == "solar_when_no_grid_charging" and charge_bucket is None):
        charge_cost = solar_cost
    else:
        charge_cost = cheapest.rate
    for i in range(1, 4):
        if i <= len(exp):
            s = exp[i - 1]
            st, en = s.windows[0]
            # Battery export only where the slot pays at least BATTERY_EXPORT_MIN_RATE and more than charging
            # costs after round-trip losses and wear (em_rules.json); otherwise the slot exports solar only.
            batt = s.rate >= max(BATTERY_EXPORT_MIN_RATE, charge_cost / ROUND_TRIP + WEAR_COST)
            # v2: every capped slot is tiered: the rate changes to export_N_excess_tariff after export_N_kwh and
            # exports go on, 0 when nothing is paid after it (a retailer stops paying, it doesn't stop exports;
            # Justin, 2026-12-23, as the EM developer suggested). fixed (EM stops exporting) isn't used.
            after = s.after_cap_rate or 0
            kind = "tiered" if s.cap_kwh else "none"
            n(f"export_{i}_tariff", round(s.rate, 5))
            n(f"export_{i}_kwh", s.cap_kwh if kind != "none" else 0)
            b(f"export_{i}_limit", kind == "fixed")
            e[f"input_select.other_export_{i}_limit_type"] = kind
            n(f"export_{i}_excess_tariff", round(after, 5) if kind == "tiered" else 0)
            e[f"input_select.other_export_{i}_limit_reset"] = "local_day"
            b(f"export_{i}", True)
            b(f"export_{i}_export", batt)
            n(f"export_{i}_battery_limit", BATTERY_EXPORT_SOC_LIMIT if batt else NO_BATTERY_EXPORT_SOC_LIMIT)
            t(f"export_{i}_start", hhmmss(st))
            t(f"export_{i}_end", hhmmss(en))
        else:
            n(f"export_{i}_tariff", 0)
            n(f"export_{i}_kwh", 0)
            n(f"export_{i}_battery_limit", NO_BATTERY_EXPORT_SOC_LIMIT)
            b(f"export_{i}", False)
            b(f"export_{i}_export", False)
            b(f"export_{i}_limit", False)
            e[f"input_select.other_export_{i}_limit_type"] = "none"
            n(f"export_{i}_excess_tariff", 0)
            e[f"input_select.other_export_{i}_limit_reset"] = "local_day"
            t(f"export_{i}_start", "00:00:00")
            t(f"export_{i}_end", "00:00:00")
    e["input_number.electricity_provider_daily_charge"] = round(plan.supply_charge, 5)
    return e


def aer_brand(retailer: str, brands) -> str:
    """The AER CDR brand name for an Energy Made Easy retailer name ("Globird Energy" -> "GloBird Energy",
    "Dodo" -> "Dodo Power & Gas"). Raises Unsupported when there's none: every converted plan must use an AER name."""
    if retailer in brands:
        return retailer
    low = {b.lower(): b for b in brands}
    if retailer.lower() in low:
        return low[retailer.lower()]
    key = "".join(retailer.lower().split())
    for b in sorted(brands):  # a brand that starts the name, or that the name starts ("Lumo Energy (SA)")
        bk = "".join(b.lower().split())
        if key.startswith(bk) or bk.startswith(key):
            return b
    raise Unsupported(f"retailer {retailer} isn't on the AER's CDR brand list")


def convert(raw, month, brands=None):
    """`brands`: the AER CDR brand names; when given, the plan's retailer becomes its AER name."""
    if raw.get("controlled_load"):  # EM has nowhere to put it: converting the rest would hide the controlled load
        raise Unsupported("controlled load: Energy Manager has no controlled-load setting")
    from engine.model import load_plan
    plan = load_plan(raw)
    issues = []
    dnsp = EM_DNSP.get(plan.dnsp or "")
    if not dnsp:
        raise Unsupported(f"DNSP {plan.dnsp} is not in Energy Manager's distributor list")
    retailer = aer_brand(plan.retailer, brands) if brands else plan.retailer
    season = plan.season_for_month(month)
    wk_imp = timeline(plan.import_, REPRESENTATIVE_WEEKDAY, season)
    wk_exp = timeline(plan.export, REPRESENTATIVE_WEEKDAY, season)
    if [p.id for p in wk_imp] != [p.id for p in timeline(plan.import_, SATURDAY, season)] or \
       [p.id for p in wk_exp] != [p.id for p in timeline(plan.export, SATURDAY, season)]:
        issues.append("weekends differ: weekday schedule used")
    if plan.seasons and any(w.seasons for s in (plan.import_, plan.export) for p in s.periods for w in p.windows):
        issues.append(f"seasonal windows: season '{season}' used")
    if plan.demand:
        issues.append("demand charges dropped (EM has none)")
    imp = build_import(plan.import_, wk_imp, issues)
    exp = build_export(plan.export, wk_exp, issues)
    eff = plan.effective_from.isoformat()
    variant = raw.get("plan_id") or ""
    if raw.get("feed_in_option"):
        variant += f" FiT {raw['feed_in_option']}"
    # The plan ID goes in the plan part, so retailers' same-name offers stay distinct plans
    # (upstream's validator: one entry per retailer, plan, state, network and start date; Justin, 2026-12-23)
    plan_name = tidy_plan(plan.plan, retailer, plan.retailer, plan.region, plan.dnsp) + (f" ({variant})" if variant else "")
    name = f"{retailer} - {plan_name} - {plan.region} - {dnsp} - {eff}"
    doc = {
        "format": "energy_manager_custom_tariff", "version": 2, "name": name,
        "provider": retailer, "plan": plan_name, "state": plan.region, "dnsp": dnsp,
        "effective_from": eff, "source_checked": raw.get("source", {}).get("checked"),
        "entities": em_entities(plan, imp, exp),
    }
    return doc, issues


# ---- plan file v3: periods with days and months ---------------------------------------------------------------
# The format agreed with the EM developer (proposal "weekday/weekend and seasonal rates", 2026-12-24): the file
# carries import_periods and export_periods, each with an optional `days` (mon..sun) and `months` (1-12); a missing
# list means every day / every month. Every window here stays within one calendar day (split at midnight), so it
# means the same whichever day a wrapping window is taken to belong to.

DAY_NAMES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
TYPE_ORDER = ["peak", "shoulder", "offpeak", "additional", "free"]


def day_runs(mask):
    """Contiguous True runs as [start, end) within one day, end in 1..DAY; never wrapped across midnight."""
    res, start = [], None
    for i, v in enumerate([*mask, False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            res.append((start, i))
            start = None
    return res


def window_v3(start: int, end: int) -> dict:
    """{start, end} as HH:MM:SS. A whole day is 00:00:00-00:00:00; a run to midnight ends 00:00:00 (end before start
    wraps, with nothing past midnight)."""
    return {"start": hhmmss(start), "end": hhmmss(end)}


def schedules(plan):
    """[(weekdays, season, months)]: the day types and season groups whose times can differ. Weekdays group by
    which windows list them (usually Monday-Friday and Saturday-Sunday); months by the season they fall in, and
    all twelve together when no window is seasonal."""
    wins = [w for st in (plan.import_, plan.export) for p in st.periods for w in p.windows]
    days: dict = {}
    for d in range(7):
        days.setdefault(tuple(d in w.days for w in wins), []).append(d)
    seasonal = bool(plan.seasons) and any(w.seasons for w in wins)
    months: dict = {}
    for m in range(1, 13):
        months.setdefault(plan.season_for_month(m) if seasonal else None, []).append(m)
    return [(ds, season, ms) for ds in days.values() for season, ms in months.items()]


def type_names(rates: list[float], free: bool) -> dict:
    """Priced rates (any order) -> period type, highest first, as v2 names them; with 5 or more rates the
    middle ones are all shoulder. The type is a label: the rate is what's priced."""
    rates = sorted(set(rates), reverse=True)
    n = len(rates)
    if not n:  # every import period is free
        return {}
    names = {1: ["shoulder"], 2: ["peak", "shoulder" if free else "offpeak"], 3: ["peak", "shoulder", "offpeak"],
             4: ["peak", "shoulder", "offpeak", "additional"]}.get(n) or ["peak", *["shoulder"] * (n - 2), "offpeak"]
    return dict(zip(rates, names, strict=True))


def merge_periods(found: dict, day_classes: list, month_groups: list) -> list[dict]:
    """found: period JSON -> {(day class, month group)}. Each set becomes as few days x months periods as hold it
    exactly: month groups with the same day classes go in one period."""
    out = []
    for key, combos in found.items():
        body = json.loads(key)
        by_month: dict = {}
        for d, m in combos:
            by_month.setdefault(m, set()).add(d)
        rows: dict = {}
        for m, ds in sorted(by_month.items()):
            rows.setdefault(frozenset(ds), set()).add(m)
        for dset, mset in rows.items():
            p = dict(body)
            weekdays = sorted(x for d in dset for x in day_classes[d])
            months = sorted(x for m in mset for x in month_groups[m])
            if len(weekdays) < 7:
                p["days"] = [DAY_NAMES[x] for x in weekdays]
            if len(months) < 12:
                p["months"] = months
            out.append(p)
    return out


def convert_v3(raw, brands=None):
    """A UTA plan as an Energy Manager v3 plan file (import_periods / export_periods with days and months).
    Returns (doc, issues) or raises Unsupported, as convert() does."""
    if raw.get("controlled_load"):
        raise Unsupported("controlled load: Energy Manager has no controlled-load setting")
    from engine.model import load_plan
    plan = load_plan(raw)
    issues: list[str] = []
    dnsp = EM_DNSP.get(plan.dnsp or "")
    if not dnsp:
        raise Unsupported(f"DNSP {plan.dnsp} is not in Energy Manager's distributor list")
    retailer = aer_brand(plan.retailer, brands) if brands else plan.retailer
    if plan.demand:
        issues.append("demand charges dropped (EM has none)")

    sched = schedules(plan)
    # day classes and month groups, numbered, so a period's (day class, month group) pairs can be merged
    day_classes = sorted({tuple(s[0]) for s in sched}, key=lambda d: d[0])
    month_groups = sorted({tuple(s[2]) for s in sched}, key=lambda m: m[0])
    combo = {i: (day_classes.index(tuple(s[0])), month_groups.index(tuple(s[2]))) for i, s in enumerate(sched)}
    lines = [(timeline(plan.import_, s[0][0], s[1]), timeline(plan.export, s[0][0], s[1])) for s in sched]

    # import: rates first (period types are named across the whole plan, as one list of rates)
    priced_all, any_free = [], False
    for imp_line, _ in lines:
        for p in {q.id: q for q in imp_line}.values():
            r = base_rate(p)
            if r is None:
                raise Unsupported(f"import period {p.id} has no first-tier rate")
            if r == 0:
                any_free = True
            else:
                priced_all.append(round(r, 5))
    names = type_names(priced_all, any_free)
    if len(names) == 1 and not any_free:
        issues.append("flat import: mapped to an all-day shoulder period")
    top = max(names, default=0.0)

    imp_found: dict = {}
    exp_raw = []  # (schedule, period, run) for export, after import decides the charging rates
    charge_rates = []
    for i, (imp_line, exp_line) in enumerate(lines):
        ids = list(dict.fromkeys(q.id for q in imp_line))
        sched_rates = [round(base_rate(plan.import_.period(pid)), 5) for pid in ids
                       if base_rate(plan.import_.period(pid))]
        sched_free = any(base_rate(plan.import_.period(pid)) == 0 for pid in ids)
        cheapest = min(sched_rates, default=None)
        # grid charging: in the day's cheapest rate, when it's far enough below the plan's dearest rate, and never on
        # a day with a free window (charge free instead): v2's rule, per day type and season
        charge = cheapest if (cheapest is not None and not sched_free and len(names) > 1
                              and top - cheapest >= GRID_CHARGE_MIN_SPREAD) else None
        if charge is not None:
            charge_rates.append(charge)
        done_rates = set()
        for pid in ids:
            p = plan.import_.period(pid)
            r = round(base_rate(p), 5)
            if r and r in done_rates:
                continue  # laid out with the first period at this rate
            if r:
                # priced periods are laid out by rate, as v2 does: two library periods at one rate are one EM rate
                done_rates.add(r)
                wins = day_runs([round(base_rate(q), 5) == r for q in imp_line])
            else:
                wins = day_runs([q.id == pid for q in imp_line])
            if r == 0:
                body = {"type": "free", "tariff": 0, "allow_battery_charging": True,
                        "restrict_battery_discharge": True, "battery_restrict_under_pct": FREE_RESTRICT_UNDER}
                if p.tiered:
                    cap = daily_cap(p)
                    after = after_rate(p, plan.import_)
                    if after is None:
                        issues.append(f"free window capped at {cap:g} kWh with no rate after the cap")
                    body |= {"import_limit_kwh": cap, "excess_tariff": round(after or 0, 5)}
                    if len(wins) > 1:  # one allowance over several windows in a day: they share one counter
                        body["allowance_group"] = f"free_{pid}"
                else:
                    body |= {"import_limit_kwh": None, "excess_tariff": 0}
            else:
                for q in {x.id: x for x in imp_line if round(base_rate(x), 5) == r and x.tiered}.values():
                    note = f"import block tiers on {q.name}: first-tier rate used"
                    if note not in issues:
                        issues.append(note)
                body = {"type": names[r], "tariff": r, "allow_battery_charging": r == charge,
                        "restrict_battery_discharge": False, "battery_restrict_under_pct": 0}
            for s, e in wins:
                key = json.dumps(window_v3(s, e) | body, sort_keys=True)
                imp_found.setdefault(key, set()).add(combo[i])
        done_rates = set()
        for pid in dict.fromkeys(q.id for q in exp_line):
            p = plan.export.period(pid)
            r = round(base_rate(p) or 0.0, 5)
            if p.tiered:  # a capped period keeps its own windows: the allowance is the period's
                wins = day_runs([q.id == pid for q in exp_line])
            elif r in done_rates:
                continue
            else:  # uncapped periods are laid out by rate
                done_rates.add(r)
                wins = day_runs([not q.tiered and round(base_rate(q) or 0.0, 5) == r for q in exp_line])
            exp_raw.extend((i, p, w, len(wins)) for w in wins)

    # battery export: as v2, with the charge cost from the whole plan
    export_rates = [base_rate(p) or 0.0 for _, p, _, _ in exp_raw]
    if any_free:
        charge_cost = 0.0
    elif CHARGE_COST_FROM == "solar" or (CHARGE_COST_FROM == "solar_when_no_grid_charging" and not charge_rates):
        charge_cost = min(export_rates, default=0.0)
    else:
        charge_cost = min(charge_rates) if charge_rates else min(names, default=0.0)
    exp_found: dict = {}
    for i, p, (s, e), n_runs in exp_raw:
        rate = round(base_rate(p) or 0.0, 5)
        batt = rate >= max(BATTERY_EXPORT_MIN_RATE, charge_cost / ROUND_TRIP + WEAR_COST)
        body = {"tariff": rate, "allow_battery_export": batt,
                "battery_limit_pct": BATTERY_EXPORT_SOC_LIMIT if batt else NO_BATTERY_EXPORT_SOC_LIMIT,
                "limit_type": "none", "limit_kwh": 0, "excess_tariff": 0, "limit_reset": "local_day"}
        if p.tiered:
            cap = daily_cap(p)
            after = round(after_rate(p, plan.export) or 0, 5)
            body |= {"limit_type": "tiered", "limit_kwh": cap, "excess_tariff": after}
            if n_runs > 1:  # one allowance over several windows in a day: they share one counter
                body["allowance_group"] = f"export_{p.id}"
            note = f"tiered feed-in: {rate} for {cap:g} kWh a day, then {after}"
            if note not in issues:
                issues.append(note)
        key = json.dumps(window_v3(s, e) | body, sort_keys=True)
        exp_found.setdefault(key, set()).add(combo[i])

    def order(p):
        return (TYPE_ORDER.index(p["type"]), -p["tariff"], p["start"],
                DAY_NAMES.index(p["days"][0]) if "days" in p else -1, p.get("months", [0])[0])

    imp = sorted(join_midnight(merge_periods(imp_found, day_classes, month_groups)), key=order)
    exp = sorted(join_midnight(merge_periods(exp_found, day_classes, month_groups)),
                 key=lambda p: (-p["tariff"], p["start"], DAY_NAMES.index(p["days"][0]) if "days" in p else -1,
                                p.get("months", [0])[0]))
    counts: dict = {}
    for p in imp:
        counts[p["type"]] = counts.get(p["type"], 0) + 1
        p["id"] = f"{p['type']}_{counts[p['type']]}"
    for n, p in enumerate(exp, 1):
        p["id"] = f"export_{n}"
    imp = [period_fields(p, IMPORT_FIELDS) for p in imp]
    exp = [period_fields(p, EXPORT_FIELDS) for p in exp]

    eff = plan.effective_from.isoformat()
    variant = raw.get("plan_id") or ""
    if raw.get("feed_in_option"):
        variant += f" FiT {raw['feed_in_option']}"
    plan_name = tidy_plan(plan.plan, retailer, plan.retailer, plan.region, plan.dnsp) + (f" ({variant})" if variant else "")
    doc = {
        "format": "energy_manager_custom_tariff", "version": 3,
        "name": f"{retailer} - {plan_name} - {plan.region} - {dnsp} - {eff}",
        "provider": retailer, "plan": plan_name, "state": plan.region, "dnsp": dnsp,
        "effective_from": eff, "source_checked": raw.get("source", {}).get("checked"),
        "supply_charge": round(plan.supply_charge, 5),
        "import_periods": imp, "export_periods": exp,
        "settings": {"free_force_import": any_free},
    }
    return doc, issues


def join_midnight(periods: list[dict]) -> list[dict]:
    """A period that runs to midnight and its twin that starts at midnight become one window that wraps (as v2
    writes them), but only when they apply every day all year and have no allowance: then the part after midnight
    means the same whichever day owns it. Periods with days, months or an allowance stay split at midnight."""
    def plain(p):
        return "days" not in p and "months" not in p and not p.get("import_limit_kwh") and \
            p.get("limit_type", "none") == "none" and "allowance_group" not in p

    def body(p):
        return json.dumps({k: v for k, v in p.items() if k not in ("start", "end")}, sort_keys=True)

    out = list(periods)
    for late in [p for p in periods if plain(p) and p["end"] == "00:00:00" and p["start"] != "00:00:00"]:
        early = next((p for p in out if p is not late and plain(p) and p["start"] == "00:00:00"
                      and p["end"] != "00:00:00" and body(p) == body(late)), None)
        if early is not None and late in out:
            out.remove(early)
            late["end"] = early["end"]
    return out


IMPORT_FIELDS = ["id", "type", "start", "end", "days", "months", "tariff", "allow_battery_charging",
                 "restrict_battery_discharge", "battery_restrict_under_pct", "import_limit_kwh", "excess_tariff",
                 "allowance_group"]
EXPORT_FIELDS = ["id", "start", "end", "days", "months", "tariff", "allow_battery_export", "battery_limit_pct",
                 "limit_type", "limit_kwh", "excess_tariff", "limit_reset", "allowance_group"]


def period_fields(p: dict, fields: list[str]) -> dict:
    """The period's keys in the file's order (stable diffs from one import to the next)."""
    return {k: p[k] for k in fields if k in p}


def convert_any(raw, month, brands=None):
    """convert() or convert_v3(), whichever this branch writes (PLAN_FILE_VERSION)."""
    return convert_v3(raw, brands) if PLAN_FILE_VERSION == 3 else convert(raw, month, brands)


def tidy_plan(name: str, retailer: str, uta_retailer: str, state: str, network: str) -> str:
    """The plan part of a label without what the label already says: the retailer, the state, the network and
    "Residential" (every EM plan is residential; Justin, 2026-12-05). "SolarMax NSW Essential Residential TOU"
    → "SolarMax TOU"; "FOUR4FREE Residential (Flexible Rate)-Essential" → "FOUR4FREE (Flexible Rate)";
    "aurora+ on Time of Use" stays; "NSW_ ENGIE -GreenPower Elec" → "GreenPower Elec"."""
    words = {retailer, uta_retailer, retailer.split()[0], uta_retailer.split()[0], "Residential",
             *STATE_WORDS.get(state, []), *NETWORK_WORDS.get(network, [])}
    out = name
    for w in sorted(words, key=len, reverse=True):  # longest first: "Essential Energy" before "Essential"
        # "+" belongs to the word: "aurora+" is Aurora's product, not a repeat of the retailer
        out = re.sub(rf"(?<![A-Za-z0-9+]){re.escape(w)}(?![A-Za-z0-9+])", " ", out, flags=re.IGNORECASE)
    out = re.sub(r"\s*[-–]\s*\)", ")", re.sub(r"\(\s*[-–]\s*", "(", out))  # "(Two Rate - )"
    out = re.sub(r"\(\s*\)", " ", out)                      # "()" left empty
    out = re.sub(r"\s*[-–]\s*(?=[-–]|$)", "", out)          # dangling or doubled dashes
    out = re.sub(r"^[\s_]*[-–]?[\s_]*", "", out)              # left at the start: "NSW_ ENGIE -GreenPower" → "_ -"
    out = re.sub(r"[\s_]+$", "", out)
    out = re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", out))   # "(Two Rate )"
    out = re.sub(r"\s+", " ", out).strip(" -–")
    return out or name


# What Energy Manager can't hold exactly, as index.json's "limitations" (Justin, 2026-12-23, as the EM developer
# suggested): the plan is still converted, simplified, and flagged so EM can warn or filter. In this order.
LIMITATIONS = {
    "weekend_rates": "weekends differ",                  # EM has one schedule for every day: the weekday's is used
    "seasonal_rates": "seasonal windows",                # one season's times are used all year
    "block_tiers": "import block tiers",                 # the first block's rate is used
    "demand_charge": None,                               # from the plan itself: EM has no demand charge
    "shared_feed_in_cap": "one capped feed-in period split",  # each EM slot gets the whole allowance
    "free_cap_rate_unknown": "free window capped at",    # the plan gives no rate after the free allowance
}


def limitations(raw: dict, issues: list[str]) -> list[str]:
    """The LIMITATIONS keys that apply to a converted plan, from convert()'s notes and the plan's demand charges."""
    return [key for key, note in LIMITATIONS.items()
            if (bool(raw.get("demand")) if note is None else any(i.startswith(note) for i in issues))]


PLAN_ID = re.compile(r" \(([A-Z0-9]*\d[A-Z0-9]*(?: FiT \w+)?)\)$")  # "SolarMax TOU (COV1117612MRE3)"


def split_plan(plan: str) -> tuple[str, str]:
    """A converted plan's name and its plan ID (with feed-in option): ("SolarMax TOU", "COV1117612MRE3").
    Only a trailing group of capitals and digits counts, so "FOUR4FREE (Flexible Rate)" keeps its brackets."""
    m = PLAN_ID.search(plan)
    return (plan[:m.start()], m[1]) if m else (plan, "")


def em_filename(doc) -> str:
    """{AER retailer}-{plan}-{plan ID}-{state}-{EM distributor}-{YYYYMMDD}.json (letters and digits per part),
    as check_catalogue.py expects; the plan ID (and feed-in option) keeps names unique."""
    def clean(s):
        return "".join(ch for ch in s if ch.isalnum())
    base, variant = split_plan(doc["plan"])
    parts = [clean(doc["provider"]), clean(base)] + ([clean(variant)] if variant else [])
    return "-".join([*parts, doc["state"], clean(doc["dnsp"]), doc["effective_from"].replace("-", "")]) + ".json"


def em_path(doc) -> str:
    """The catalogue's relative path: the plan's state folder and em_filename (upstream's layout since 2026-12-23)."""
    return f"{doc['state']}/{em_filename(doc)}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uta-repo", "--eta-repo", required=True)
    ap.add_argument("--month", type=int, default=12)
    ap.add_argument("--library", action="store_true")
    ap.add_argument("--state")
    ap.add_argument("--out")
    ap.add_argument("--report")
    ap.add_argument("plans", nargs="*")
    a = ap.parse_args()
    sys.path.insert(0, engine_root(a.uta_repo))
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from check_catalogue import load_brands
    brands = load_brands(a.uta_repo)  # AER brand names, so converted plans use them
    files = a.plans
    if a.library:
        files = sorted(glob.glob(os.path.join(a.uta_repo, "plans", "AU", "Electricity", a.state or "*", "*", "*.json")))
    rows = []
    for f in files:
        raw = json.load(open(f))
        if raw.get("customer_type") != "residential":  # EM users are residential
            continue
        if raw.get("controlled_load"):  # solar + battery homes heat water without a controlled load
            continue
        try:
            doc, issues = convert(raw, a.month, brands)
            status = "clean" if not issues else "lossy"
        except Unsupported as ex:
            doc, issues, status = None, [str(ex)], "unsupported"
        rows.append({"file": os.path.basename(f), "status": status, "issues": " | ".join(issues)})
        if doc and a.out:
            os.makedirs(os.path.join(a.out, doc["state"]), exist_ok=True)
            json.dump(doc, open(os.path.join(a.out, em_path(doc)), "w"), indent=2)
    if a.report:
        with open(a.report, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["file", "status", "issues"])
            w.writeheader()
            w.writerows(rows)
    from collections import Counter
    print(Counter(r["status"] for r in rows))


if __name__ == "__main__":
    main()
