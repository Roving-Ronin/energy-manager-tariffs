#!/usr/bin/env python3
"""Check Energy Manager's plan catalogue (tariffs/*.json and tariffs/index.json).

Errors are things Energy Manager would reject or get wrong; they fail the check. Warnings are worth a look.

    python3 scripts/check_catalogue.py                                   # the whole catalogue
    python3 scripts/check_catalogue.py --uta-repo ../Utility-Tariff-Assistant   # + retailer names (AER brands)
    python3 scripts/check_catalogue.py --github --summary "$GITHUB_STEP_SUMMARY"   # in a workflow

The rules (and where they come from) are in scripts/catalogue_rules.json and CLAUDE.md, "Checks for plan files".
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
RULES = json.loads((HERE / "catalogue_rules.json").read_text(encoding="utf-8"))
TOP_LEVEL = ("format", "version", "name", "provider", "plan", "state", "dnsp", "effective_from", "source_checked",
             "entities")
# Plan file v3 (main-v3; the "weekday/weekend and seasonal rates" proposal agreed with the EM developer, 2026-12-26)
TOP_LEVEL_V3 = ("format", "version", "name", "provider", "plan", "state", "dnsp", "effective_from", "source_checked",
                "supply_charge", "import_periods", "export_periods", "settings")
PLAN_VERSIONS = RULES.get("plan_versions", [RULES["version"]])  # plan files this branch accepts
ENTITIES_VERSION = 2  # the plan-file version of Energy Manager's helper ("entities") format: its export and hand-made plans
DAY_NAMES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
INDEX_KEYS = ("label", "file", "provider", "plan", "state", "dnsp", "effective_from", "source_checked")
# Energy Manager v2 (main-v2 since 2026-12-23): the plan's state folder, then a safe file name
SAFE_FILE = re.compile(r"^(ACT|NSW|QLD|SA|TAS|VIC)/[A-Za-z0-9][A-Za-z0-9_-]{0,199}\.json$")
TIME = re.compile(r"^(\d{2}):(\d{2}):(\d{2})$")
# Left over from Energy Manager's export or CONTRIBUTING.md's template: "x", "{provider}"; in a date, any x
# ("202x-xx-xx"). Names can legitimately contain x ("Flexx", "2x Rewards"), so only a lone x counts there.
FILLER = re.compile(r"^\s*x\s*$|\{[a-z_ ]+\}", re.IGNORECASE)
DATE_FILLER = re.compile(r"x", re.IGNORECASE)
SYDNEY = ZoneInfo("Australia/Sydney")


def clean(text: str) -> str:
    """The file-name form of a name: letters and digits only (as CONTRIBUTING.md's examples)."""
    return re.sub(r"[^A-Za-z0-9]", "", text or "")


def label_for(provider, plan, state, dnsp, effective_from) -> str:
    return f"{provider} - {plan} - {state} - {dnsp} - {effective_from}"


def mins(t: str) -> int:
    return int(t[:2]) * 60 + int(t[3:5])


def coverage_problem(entities: dict, kind: str) -> str | None:
    """Energy Manager's 24-hour check: enabled windows must cover the day once. None if they do."""
    slots = ([("peak", 3), ("offpeak", 3), ("shoulder", 3), ("additional", 1), ("free", 1)] if kind == "import"
             else [("export", 3)])
    count = [0] * 1440
    for name, n in slots:
        for i in range(1, n + 1):
            if entities.get(f"input_boolean.other_{name}_{i}") is not True:
                continue
            start = entities.get(f"input_datetime.other_{name}_{i}_start", "")
            end = entities.get(f"input_datetime.other_{name}_{i}_end", "")
            if not (TIME.match(str(start)) and TIME.match(str(end))):
                return None  # reported as a bad time instead
            a, b = mins(start), mins(end)
            for lo, hi in [(0, 1440)] if a == b else [(a, b)] if b > a else [(a, 1440), (0, b)]:
                for m in range(lo, hi):
                    count[m] += 1
    hhmm = lambda m: f"{m // 60:02d}:{m % 60:02d}"  # noqa: E731
    for m, c in enumerate(count):
        if c != 1:
            end = next((x for x in range(m, 1440) if count[x] != c), 1440)
            what = "no period" if c == 0 else "overlapping periods"
            return f"{kind} times {hhmm(m)}-{hhmm(end)} have {what}"
    return None


def parse_date(value) -> date | None:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def load_brands(uta_repo: str | None) -> set[str] | None:
    """AER CDR brand names, as kept in Utility Tariff Assistant (scripts/eme_brands.json, plans/AU/retailers.json)."""
    if not uta_repo:
        return None
    uta = Path(uta_repo)
    names = set()
    brands = uta / "scripts" / "eme_brands.json"
    retailers = uta / "plans" / "AU" / "retailers.json"
    if brands.exists():
        names |= {b["name"] for b in json.loads(brands.read_text(encoding="utf-8")).get("brands", [])}
    if retailers.exists():
        names |= {r["name"] for r in json.loads(retailers.read_text(encoding="utf-8")).get("retailers", [])}
    return names or None


def closest_brand(name: str, brands: set[str]) -> str | None:
    low = name.lower().replace(" ", "")
    for b in sorted(brands):
        bl = b.lower().replace(" ", "")
        if bl == low or bl.startswith(low) or low.startswith(bl):
            return b
    return None


@dataclass
class Report:
    errors: list = field(default_factory=list)    # (file, message)
    warnings: list = field(default_factory=list)

    def error(self, file, msg):
        self.errors.append((file, msg))

    def warn(self, file, msg):
        self.warnings.append((file, msg))


def check_plan(file: str, doc, rep: Report, brands: set[str] | None, today: date, new: bool = True):
    """Check one plan file's contents. `new` = the AER retailer-name rule applies."""
    if not isinstance(doc, dict):
        rep.error(file, "isn't a JSON object")
        return
    if doc.get("format") != "energy_manager_custom_tariff":
        rep.error(file, f'"format" must be "energy_manager_custom_tariff" (is {doc.get("format")!r})')
    version = doc.get("version")
    if version not in PLAN_VERSIONS:
        rep.error(file, f'"version" must be {" or ".join(map(str, PLAN_VERSIONS))} (is {version!r})')
    top_level = TOP_LEVEL_V3 if version == 3 else TOP_LEVEL
    for key in top_level:
        if key not in doc:
            rep.error(file, f'"{key}" is missing')
    for key in doc:
        if key not in top_level:
            rep.warn(file, f'"{key}" isn\'t used by Energy Manager (remove it)')

    # Template fillers and empty values in the plan's details
    for key in ("name", "provider", "plan", "state", "dnsp", "effective_from", "source_checked"):
        value = doc.get(key)
        if not isinstance(value, str) or not value.strip():
            rep.error(file, f'"{key}" is empty')
        elif FILLER.search(value) or (key in ("effective_from", "source_checked") and DATE_FILLER.search(value)):
            rep.error(file, f'"{key}" still has a template filler: {value!r}')

    provider, plan, state, dnsp = (doc.get(k) or "" for k in ("provider", "plan", "state", "dnsp"))
    effective = parse_date(doc.get("effective_from"))
    checked = parse_date(doc.get("source_checked"))
    if doc.get("effective_from") and not effective:
        rep.error(file, f'"effective_from" must be a date like 2026-07-01 (is {doc.get("effective_from")!r})')
    elif effective and not (2020 <= effective.year <= today.year + 1):
        rep.error(file, f'"effective_from" {effective} is outside 2020 to {today.year + 1}')
    if doc.get("source_checked") and not checked:
        rep.error(file, f'"source_checked" must be a date like 2026-07-01 (is {doc.get("source_checked")!r})')
    elif checked and checked > today + timedelta(days=1):
        rep.error(file, f'"source_checked" {checked} is in the future')
    elif checked and effective and checked > effective + timedelta(days=400):
        rep.warn(file, f"rates last checked {checked}, over a year after they started ({effective}): still current?")

    if state and state not in RULES["states"]:
        rep.error(file, f'"state" {state!r} isn\'t one of {", ".join(RULES["states"])}')
    networks = {k: v for k, v in RULES["distributors"].items() if not k.startswith("_")}
    if dnsp and dnsp not in networks:
        near = next((n for n in networks if clean(n).lower() == clean(dnsp).lower()), None)
        hint = f' (use "{near}")' if near else f' (Energy Manager\'s are: {", ".join(networks)})'
        rep.error(file, f'"dnsp" {dnsp!r} isn\'t an Energy Manager distributor{hint}')
    elif dnsp and state and state not in networks[dnsp]:
        rep.error(file, f"{dnsp} doesn't supply {state} (it supplies {', '.join(networks[dnsp])})")

    # The name is what Energy Manager's list shows: exactly the label
    expected = label_for(provider, plan, state, dnsp, doc.get("effective_from"))
    name = doc.get("name")
    if name and name != expected:
        rep.error(file, f'"name" must be "{expected}" (is {name!r})')

    # File name: {provider}-{plan}-{state}-{dnsp}-{YYYYMMDD}.json
    if not SAFE_FILE.match(file):
        rep.error(file, "file must be <STATE>/<name>.json, the name using only letters, digits, '_' and '-'")
    if state and "/" in file and file.split("/")[0] != state:
        rep.error(file, f"file must be in the {state} folder (the plan's state)")
    if provider and state and dnsp and effective:
        base = file.rsplit("/", 1)[-1]
        head, tail = f"{clean(provider)}-", f"-{state}-{clean(dnsp)}-{effective:%Y%m%d}.json"
        if not (base.startswith(head) and base.endswith(tail)):
            rep.error(file, f"file name must be {state}/{clean(provider)}-<plan>-{state}-{clean(dnsp)}-{effective:%Y%m%d}.json")

    # Retailer: the AER brand name, for every plan not on the legacy list
    if brands is not None and provider and new and provider not in brands and not FILLER.search(provider):
        near = closest_brand(provider, brands)
        rep.error(file, f'retailer {provider!r} isn\'t an AER brand name' + (f' (use "{near}")' if near else
                                                                               " (check the AER's CDR brand list)"))

    if version == 3:
        check_periods(file, doc, rep)
    else:
        check_entities(file, doc.get("entities"), rep)


IMPORT_TYPES = ["peak", "shoulder", "offpeak", "additional", "free"]
IMPORT_REQUIRED = ["id", "type", "start", "end", "tariff", "allow_battery_charging", "restrict_battery_discharge",
                   "battery_restrict_under_pct"]
EXPORT_REQUIRED = ["id", "start", "end", "tariff", "allow_battery_export", "battery_limit_pct", "limit_type",
                   "limit_kwh", "excess_tariff", "limit_reset"]
PERIOD_OPTIONAL = ["days", "months", "allowance_group"]
FREE_REQUIRED = ["import_limit_kwh", "excess_tariff"]


def _number(value) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


def period_applies(p: dict, weekday: int, month: int) -> bool:
    """A v3 period applies on a day when its days (missing = every day) and months (missing = all year) include it."""
    return ("days" not in p or DAY_NAMES[weekday] in p["days"]) and ("months" not in p or month in p["months"])


def period_minutes(p: dict) -> tuple[list, list]:
    """([start, end) pieces on the period's own day], [pieces past midnight, on the next day]). start = end is all day;
    an end before the start wraps, and the part after midnight belongs to the next day (the day it starts on owns it)."""
    s, e = mins(p["start"]), mins(p["end"])
    if s == e:
        return [(0, 1440)], []
    if e > s:
        return [(s, e)], []
    return [(s, 1440)], ([(0, e)] if e else [])


def where_text(combos: list[tuple[int, int]]) -> str:
    """(weekday, month) pairs in words: "every day", "on sat, sun", "in Jul", "on sun in Jun, Jul, Aug"."""
    days = sorted({d for d, _ in combos})
    months = sorted({m for _, m in combos})
    if len(combos) != len(days) * len(months):
        return "on " + ", ".join(f"{DAY_NAMES[d]} {MONTH_NAMES[m - 1]}" for d, m in combos[:6]) + \
            (" ..." if len(combos) > 6 else "")
    on = "" if len(days) == 7 else "on " + ", ".join(DAY_NAMES[d] for d in days)
    inn = "" if len(months) == 12 else "in " + ", ".join(MONTH_NAMES[m - 1] for m in months)
    return " ".join(x for x in (on, inn) if x) or "every day"


def runs_text(minutes: list[int]) -> str:
    out, start = [], None
    for i, v in enumerate([*minutes, False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            out.append(f"{start // 60:02d}:{start % 60:02d}-{i // 60 % 24:02d}:{i % 60:02d}")
            start = None
    return ", ".join(out[:3]) + (" ..." if len(out) > 3 else "")


def coverage_problem_v3(periods: list[dict], kind: str) -> str | None:
    """The 24-hour check for every weekday x month: the periods that apply (and the part of the day before's that runs
    past midnight) must cover each minute once. Identical days are checked once. None if they all pass."""
    groups: dict = {}
    for d in range(7):
        for m in range(1, 13):
            today = tuple(i for i, p in enumerate(periods) if period_applies(p, d, m))
            spill = tuple(i for i, p in enumerate(periods) if period_applies(p, (d - 1) % 7, m) and period_minutes(p)[1])
            groups.setdefault((today, spill), []).append((d, m))
    for (today, spill), combos in groups.items():
        count = [0] * 1440
        for i in today:
            for lo, hi in period_minutes(periods[i])[0]:
                for x in range(lo, hi):
                    count[x] += 1
        for i in spill:
            for lo, hi in period_minutes(periods[i])[1]:
                for x in range(lo, hi):
                    count[x] += 1
        if gap := runs_text([c == 0 for c in count]):
            return f"no {kind} period {where_text(combos)} at {gap}"
        if over := runs_text([c > 1 for c in count]):
            return f"{kind} periods overlap {where_text(combos)} at {over}"
    return None


def check_periods(file: str, doc: dict, rep: Report):
    """A v3 plan file: supply charge, import and export periods (with days and months), settings."""
    ranges = RULES["number_ranges"]
    if not _number(doc.get("supply_charge")) or not ranges["daily_charge"][0] <= doc["supply_charge"] <= ranges["daily_charge"][1]:
        rep.error(file, f'"supply_charge" must be a number from {ranges["daily_charge"][0]} to {ranges["daily_charge"][1]}')
    elif not doc["supply_charge"]:
        rep.warn(file, "supply charge is 0")
    settings = doc.get("settings")
    if not isinstance(settings, dict) or not isinstance(settings.get("free_force_import"), bool):
        rep.error(file, '"settings" must be an object with "free_force_import": true or false')
    else:
        for key in settings:
            if key != "free_force_import":
                rep.warn(file, f'settings "{key}" isn\'t an Energy Manager setting (remove it)')
    ids, ok = set(), True
    groups: dict = {}
    for kind, required in (("import", IMPORT_REQUIRED), ("export", EXPORT_REQUIRED)):
        periods = doc.get(f"{kind}_periods")
        if not isinstance(periods, list) or not periods or not all(isinstance(p, dict) for p in periods):
            rep.error(file, f'"{kind}_periods" must be a non-empty list of periods')
            ok = False
            continue
        for n, p in enumerate(periods, 1):
            where = f"{kind} period {p.get('id') or n}"
            free = kind == "import" and p.get("type") == "free"
            allowed = required + PERIOD_OPTIONAL + (FREE_REQUIRED if free else [])
            for key in required + (FREE_REQUIRED if free else []):
                if key not in p:
                    rep.error(file, f'{where}: "{key}" is missing')
                    ok = False
            for key in p:
                if key not in allowed:
                    rep.error(file, f'{where}: "{key}" isn\'t a period setting Energy Manager knows')
            pid = p.get("id")
            if not isinstance(pid, str) or not pid:
                rep.error(file, f"{where}: needs an id")
            elif pid in ids:
                rep.error(file, f"{where}: id {pid!r} is used twice")
            ids.add(pid)
            for key in ("start", "end"):
                m = TIME.match(str(p.get(key, "")))
                if not m or int(m[1]) > 23 or int(m[2]) > 59 or int(m[3]) > 59:
                    rep.error(file, f'{where}: "{key}" must be a time like 07:00:00 (is {p.get(key)!r})')
                    ok = False
            if "days" in p:
                d = p["days"]
                if not (isinstance(d, list) and d and all(x in DAY_NAMES for x in d) and len(set(d)) == len(d)):
                    rep.error(file, f'{where}: "days" must list days from {", ".join(DAY_NAMES)}, each once '
                                    "(leave it out for every day)")
                    ok = False
            if "months" in p:
                mo = p["months"]
                if not (isinstance(mo, list) and mo and all(type(x) is int and 1 <= x <= 12 for x in mo)
                        and len(set(mo)) == len(mo)):
                    rep.error(file, f'{where}: "months" must list months 1 to 12, each once (leave it out for all year)')
                    ok = False
            numbers = [("tariff", "tariff")]
            if kind == "import":
                numbers += [("battery_restrict_under_pct", "battery_percent")]
                if p.get("type") not in IMPORT_TYPES:
                    rep.error(file, f'{where}: "type" must be one of {", ".join(IMPORT_TYPES)}')
                if free:
                    numbers += [("excess_tariff", "tariff")]
                    if p.get("tariff") != 0:
                        rep.error(file, f"{where}: a free period's tariff must be 0")
                    limit = p.get("import_limit_kwh")
                    if limit is not None and not (_number(limit) and 0 < limit <= ranges["kwh"][1]):
                        rep.error(file, f'{where}: "import_limit_kwh" must be null (no allowance) or 0 to '
                                        f'{ranges["kwh"][1]} kWh')
                    if limit is None and p.get("excess_tariff"):
                        rep.warn(file, f"{where}: no allowance, but its excess_tariff isn't 0 (left over?)")
                elif "import_limit_kwh" in p or "excess_tariff" in p:
                    rep.error(file, f"{where}: only a free period has an import allowance")
                for key in ("allow_battery_charging", "restrict_battery_discharge"):
                    if not isinstance(p.get(key), bool):
                        rep.error(file, f'{where}: "{key}" must be true or false')
                if p.get("type") != "free" and p.get("tariff") == 0:
                    rep.warn(file, f"{where}: rate is 0 but it isn't a free period")
            else:
                numbers += [("battery_limit_pct", "battery_percent"), ("limit_kwh", "kwh"),
                            ("excess_tariff", "excess_feed_in")]
                if not isinstance(p.get("allow_battery_export"), bool):
                    rep.error(file, f'{where}: "allow_battery_export" must be true or false')
                for key, options in (("limit_type", RULES["select_values"]["limit_type"]),
                                     ("limit_reset", RULES["select_values"]["limit_reset"])):
                    if p.get(key) not in options:
                        rep.error(file, f'{where}: "{key}" must be one of {", ".join(options)}')
                if p.get("limit_type") == "tiered" and not (_number(p.get("limit_kwh")) and p["limit_kwh"] > 0):
                    rep.error(file, f'{where}: tiered needs "limit_kwh" (the allowance, above 0)')
                if p.get("limit_type") == "none" and (p.get("limit_kwh") or p.get("excess_tariff")):
                    rep.warn(file, f"{where}: no limit, but its limit_kwh or excess_tariff isn't 0 (left over?)")
            for key, rng in numbers:
                value = p.get(key)
                lo, hi = ranges[rng]
                if key in p and not (_number(value) and lo <= value <= hi):
                    rep.error(file, f'{where}: "{key}" = {value!r} must be a number from {lo} to {hi}')
            if "allowance_group" in p:
                g = p["allowance_group"]
                if not isinstance(g, str) or not g:
                    rep.error(file, f'{where}: "allowance_group" must be a name')
                else:
                    shared = (p.get("import_limit_kwh"), p.get("excess_tariff")) if kind == "import" else \
                        (p.get("limit_type"), p.get("limit_kwh"), p.get("excess_tariff"), p.get("limit_reset"))
                    if groups.setdefault((kind, g), shared) != shared:
                        rep.error(file, f"{where}: allowance group {g!r} must have one allowance and rate after it")
    if ok:
        for kind in ("import", "export"):
            if problem := coverage_problem_v3(doc[f"{kind}_periods"], kind):
                rep.error(file, f"fails the 24-hour check: {problem}")


def check_entities(file: str, entities, rep: Report):
    if not isinstance(entities, dict):
        rep.error(file, '"entities" must be an object')
        return
    allowed = RULES["allowed_entities"]
    missing = [k for k in allowed if k not in entities]
    extra = [k for k in entities if k not in allowed]
    if missing:
        rep.error(file, f"missing {len(missing)} Energy Manager settings: {', '.join(missing[:6])}"
                        + (" ..." if len(missing) > 6 else ""))
    if extra:
        rep.error(file, f"settings Energy Manager won't import: {', '.join(extra[:6])}" + (" ..." if len(extra) > 6 else ""))
    ranges = RULES["number_ranges"]
    for key, value in entities.items():
        if key not in allowed:
            continue
        kind, name = key.split(".", 1)
        if kind == "input_boolean":
            if not isinstance(value, bool):
                rep.error(file, f"{key} must be true or false (is {value!r})")
        elif kind == "input_number":
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                rep.error(file, f"{key} must be a number (is {value!r})")
                continue
            lo, hi = (ranges["daily_charge"] if name == "electricity_provider_daily_charge" else
                      ranges["excess_feed_in"] if re.fullmatch(r"other_export_\d_excess_tariff", name) else
                      ranges["tariff"] if name.endswith("_tariff") else
                      ranges["kwh"] if name.endswith("_kwh") else ranges["battery_percent"])
            if not lo <= value <= hi:
                rep.error(file, f"{key} = {value} is outside Energy Manager's range {lo} to {hi}")
        elif kind == "input_select":
            options = RULES["select_values"][name.rsplit("_", 2)[-2] + "_" + name.rsplit("_", 2)[-1]]
            if value not in options:
                rep.error(file, f"{key} must be one of {', '.join(options)} (is {value!r})")
        elif kind == "input_datetime":
            m = TIME.match(str(value))
            if not m or int(m[1]) > 23 or int(m[2]) > 59 or int(m[3]) > 59:
                rep.error(file, f"{key} must be a time like 07:00:00 (is {value!r})")
    if missing or extra:
        return
    for kind in ("import", "export"):
        if problem := coverage_problem(entities, kind):
            rep.error(file, f"fails Energy Manager's 24-hour check: {problem}")
    # v2 feed-in limits (CONTRIBUTING.md on main-v2): fixed = the legacy limit switch on and a cap in kWh;
    # tiered = switch off, an allowance in kWh and the rate after it; none = no allowance
    for i in (1, 2, 3):
        if not entities[f"input_boolean.other_export_{i}"]:
            continue
        kind = entities[f"input_select.other_export_{i}_limit_type"]
        on = entities[f"input_boolean.other_export_{i}_limit"]
        kwh = entities[f"input_number.other_export_{i}_kwh"]
        excess = entities[f"input_number.other_export_{i}_excess_tariff"]
        if on != (kind == "fixed"):
            rep.error(file, f"feed-in {i}: input_boolean.other_export_{i}_limit must be "
                            f"{'true' if kind == 'fixed' else 'false'} when its limit type is {kind}")
        if kind == "tiered" and not kwh > 0:
            rep.error(file, f"feed-in {i} is tiered: input_number.other_export_{i}_kwh needs the allowance (above 0)")
        if kind == "none" and (kwh or excess):
            rep.warn(file, f"feed-in {i} has no limit, but its kWh or excess rate isn't 0 (left over?)")
    # Free import allowance (CONTRIBUTING.md on main-v2): the rate after it; 0 and ignored when there's no allowance
    if not entities["input_boolean.other_free_import_limit"] and entities["input_number.other_free_excess_tariff"]:
        rep.warn(file, "free import has no allowance, but input_number.other_free_excess_tariff isn't 0 (left over?)")
    # Things worth a look
    for slot in ("peak", "shoulder", "offpeak", "additional"):
        n = 1 if slot == "additional" else 3
        if any(entities.get(f"input_boolean.other_{slot}_{i}") for i in range(1, n + 1)) \
                and not entities.get(f"input_number.other_{slot}_tariff"):
            rep.warn(file, f"{slot} times are on but its rate is 0")
    if not entities.get("input_number.electricity_provider_daily_charge"):
        rep.warn(file, "supply charge is 0")


def check_catalogue(tariffs: Path, brands: set[str] | None, today: date | None = None,
                    legacy: set[str] | None = None) -> Report:
    rep = Report()
    today = today or datetime.now(SYDNEY).date()
    legacy = set(RULES["legacy_retailer_names"]["files"]) if legacy is None else legacy
    index_path = tariffs / "index.json"
    try:
        index = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex:
        rep.error("index.json", f"can't be read: {ex}")
        return rep
    if index.get("format") != "energy_manager_tariff_index" or index.get("version") != RULES["version"]:
        rep.error("index.json", f'must have "format": "energy_manager_tariff_index" and "version": {RULES["version"]}')
    entries = index.get("plans")
    if not isinstance(entries, list) or not entries:
        rep.error("index.json", '"plans" must be a list of plans')
        return rep

    seen_labels, seen_files, seen_plans = {}, {}, {}
    for i, entry in enumerate(entries):
        where = f"index.json plan {i + 1}"
        if not isinstance(entry, dict):
            rep.error(where, "isn't an object")
            continue
        for key in INDEX_KEYS:
            if not entry.get(key):
                rep.error(where, f'"{key}" is missing or empty')
        label, file = entry.get("label"), entry.get("file")
        # Energy Manager rejects the whole catalogue on a repeated label or file
        if label in seen_labels:
            rep.error(where, f"label {label!r} is also plan {seen_labels[label]}'s (Energy Manager rejects the catalogue)")
        if file in seen_files:
            rep.error(where, f"file {file!r} is also plan {seen_files[file]}'s (Energy Manager rejects the catalogue)")
        seen_labels.setdefault(label, i + 1)
        seen_files.setdefault(file, i + 1)
        # upstream's validate_tariffs.py: one entry per retailer, plan, state, network and start date
        same = tuple(re.sub(r"\s+", "", str(entry.get(k, ""))).casefold()
                     for k in ("provider", "plan", "state", "dnsp", "effective_from"))
        if same in seen_plans:
            rep.error(where, f"same retailer, plan, state, network and start date as plan {seen_plans[same]} "
                             "(upstream's validator rejects it)")
        seen_plans.setdefault(same, i + 1)
        # Optional: postcodes on the plan's network where it isn't sold (for Energy Manager's postcode filter)
        if "excluded_postcodes" in entry:
            codes = entry["excluded_postcodes"]
            if not (isinstance(codes, list) and codes and all(isinstance(c, str) and POSTCODE.match(c) for c in codes)):
                rep.error(where, '"excluded_postcodes" must be a non-empty list of 4-digit postcodes ("2580")')
            elif codes != sorted(set(codes)):
                rep.error(where, '"excluded_postcodes" must be sorted, each postcode once')
        # Optional: what Energy Manager can't hold exactly in this plan (it's converted, simplified, and flagged)
        if "limitations" in entry:
            limits, known = entry["limitations"], RULES["limitations"]["values"]
            if not (isinstance(limits, list) and limits and all(isinstance(x, str) and x in known for x in limits)):
                rep.error(where, f'"limitations" must be a non-empty list of {", ".join(known)}')
            elif limits != sorted(set(limits), key=known.index):
                rep.error(where, f'"limitations" must list each once, in the order {", ".join(known)}')
        # Optional: the plan library's plan types (Single Rate or Time of Use, Demand, EV Plan), for the Plan Type filter
        if "plan_types" in entry:
            types, known = entry["plan_types"], RULES["plan_types"]["values"]
            if not (isinstance(types, list) and types and all(isinstance(t, str) and t in known for t in types)):
                rep.error(where, f'"plan_types" must be a list of {", ".join(known)}')
            elif types != sorted(set(types), key=known.index):
                rep.error(where, f'"plan_types" must list each type once, in the order {", ".join(known)}')
            elif sum(t in RULES["plan_types"]["price_shapes"] for t in types) != 1:
                rep.error(where, '"plan_types" needs exactly one of Single Rate and Time of Use')
        if not file:
            continue
        if not SAFE_FILE.match(file):
            rep.error(where, f"file {file!r} isn't a safe file name (Energy Manager rejects the catalogue)")
            continue
        path = tariffs / file
        if not path.exists():
            rep.error(where, f"file {file!r} doesn't exist")
            continue
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as ex:
            rep.error(file, f"isn't valid JSON: {ex}")
            continue
        check_plan(file, doc, rep, brands, today, new=file not in legacy)
        if isinstance(doc, dict) and len(PLAN_VERSIONS) > 1 and entry.get("version") != doc.get("version"):
            # several plan-file versions in one catalogue: each entry says which, so an older Energy Manager can
            # skip what it can't read instead of rejecting the catalogue (proposal §3.3)
            rep.error(file, f'index entry needs "version": {doc.get("version")!r}, the file\'s version')
        if isinstance(doc, dict):
            if label != doc.get("name"):
                rep.error(file, f'index label {label!r} differs from the file\'s "name" {doc.get("name")!r}')
            for key in ("provider", "plan", "state", "dnsp", "effective_from", "source_checked"):
                if entry.get(key) != doc.get(key):
                    rep.error(file, f'index "{key}" {entry.get(key)!r} differs from the file\'s {doc.get(key)!r}')
            # The best feed-in rate, for Energy Manager to show or sort by without opening every file
            if isinstance(doc.get("entities"), dict) or isinstance(doc.get("export_periods"), list):
                want, got = plan_max_export_rate(doc), entry.get("max_export_rate")
                if "max_export_rate" not in entry:
                    rep.error(file, f'index entry has no "max_export_rate" (the best feed-in rate: {want})')
                elif type(got) not in (int, float) or got != want:
                    rep.error(file, f'index "max_export_rate" {got!r} isn\'t the plan\'s best feed-in rate, {want}')

    listed = {e.get("file") for e in entries if isinstance(e, dict)}
    for path in sorted(tariffs.rglob("*.json")):
        rel = path.relative_to(tariffs).as_posix()
        if rel != "index.json" and rel not in listed:
            rep.error(rel, "isn't in index.json, so Energy Manager won't list it")
    return rep


def max_export_rate(entities: dict) -> float:
    """The best feed-in rate the plan pays, in $/kWh: the highest rate of an enabled export slot (or the rate after a
    tiered allowance, if that's higher), 0 when no enabled slot pays. Every index entry carries it as
    "max_export_rate" (the EM developer, 2026-12-24)."""
    rates = [0.0]
    for n in (1, 2, 3):
        if entities.get(f"input_boolean.other_export_{n}") is True:
            rates.append(entities.get(f"input_number.other_export_{n}_tariff") or 0)
            if entities.get(f"input_select.other_export_{n}_limit_type") == "tiered":
                rates.append(entities.get(f"input_number.other_export_{n}_excess_tariff") or 0)
    return round(max(float(r) for r in rates), 5)


def plan_max_export_rate(doc: dict) -> float:
    """max_export_rate for a plan file of either version: v3 takes its export periods (tariff, and the rate after a
    tiered allowance if higher)."""
    if doc.get("version") != 3:
        return max_export_rate(doc.get("entities") or {})
    rates = [0.0]
    for p in doc.get("export_periods") or []:
        if isinstance(p, dict):
            rates.append(p.get("tariff") or 0)
            if p.get("limit_type") == "tiered":
                rates.append(p.get("excess_tariff") or 0)
    return round(max(float(r) for r in rates), 5)


POSTCODE = re.compile(r"^\d{4}$")


def check_postcodes(path: Path, rep: Report) -> Report:
    """postcodes.json (the import copies it from the plan library): postcode -> {Energy Manager network: plans
    Energy Made Easy lists there}. A missing file isn't an error: the catalogue works without it."""
    name = path.name
    if not path.exists():
        return rep
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as ex:
        rep.error(name, f"isn't valid JSON: {ex}")
        return rep
    if not isinstance(doc, dict) or doc.get("format") != "energy_manager_postcodes" or doc.get("version") != 1:
        rep.error(name, 'must have "format": "energy_manager_postcodes" and "version": 1')
        return rep
    if not (isinstance(doc.get("updated_at"), str) and doc["updated_at"]):
        rep.error(name, '"updated_at" is missing')
    if not (isinstance(doc.get("source"), str) and doc["source"]):
        rep.error(name, '"source" is missing (the data is the AER\'s: it must be credited)')
    table = doc.get("postcodes")
    if not isinstance(table, dict) or not table:
        rep.error(name, '"postcodes" must be a non-empty object')
        return rep
    networks = RULES["distributors"]
    for code, found in table.items():
        if not POSTCODE.match(code):
            rep.error(name, f"{code!r} isn't a 4-digit postcode")
        if not isinstance(found, dict) or not found:
            rep.error(name, f"{code}: needs at least one network")
            continue
        for network, plans in found.items():
            if network not in networks or network.startswith("_"):
                rep.error(name, f"{code}: {network!r} isn't an Energy Manager distributor")
            if isinstance(plans, bool) or not isinstance(plans, int) or plans < 1:
                rep.error(name, f"{code}: {network}'s plan count must be a whole number above 0 (is {plans!r})")
    return rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tariffs", default=str(REPO / "tariffs"))
    ap.add_argument("--uta-repo", "--eta-repo", help="Utility Tariff Assistant checkout, for the AER brand names")
    ap.add_argument("--postcodes", default=str(REPO / "postcodes.json"), help="the postcode table (checked if present)")
    ap.add_argument("--github", action="store_true", help="also print GitHub Actions annotations")
    ap.add_argument("--summary", help="append a Markdown summary to this file (e.g. $GITHUB_STEP_SUMMARY)")
    a = ap.parse_args()

    brands = load_brands(a.uta_repo)
    rep = check_catalogue(Path(a.tariffs), brands)
    check_postcodes(Path(a.postcodes), rep)
    if brands is None:
        rep.warn("(retailers)", "retailer names weren't checked: pass --uta-repo for the AER brand list")
    for kind, items in (("error", rep.errors), ("warning", rep.warnings)):
        for file, msg in items:
            print(f"{kind.upper():7} {file}: {msg}")
            if a.github:
                path = ("postcodes.json" if file == "postcodes.json" else
                        f"tariffs/{file}" if file.endswith(".json") and " " not in file else "tariffs/index.json")
                safe = msg.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
                print(f"::{kind} file={path},title=Plan check::{safe}")
    plans = len(list(Path(a.tariffs).rglob("*.json"))) - 1
    verdict = (f"{plans} plans: {len(rep.errors)} errors, {len(rep.warnings)} warnings"
               if rep.errors or rep.warnings else f"{plans} plans: all checks passed")
    print(verdict)
    if a.summary:
        lines = [f"## Plan checks\n\n{verdict}\n"]
        for title, items in (("Errors", rep.errors), ("Warnings", rep.warnings)):
            if items:
                lines.append(f"\n### {title}\n\n| File | Problem |\n|---|---|")
                lines += [f"| `{f}` | {m.replace('|', '/')} |" for f, m in items]
        with open(a.summary, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    sys.exit(1 if rep.errors else 0)


if __name__ == "__main__":
    main()
