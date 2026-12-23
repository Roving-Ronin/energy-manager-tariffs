#!/usr/bin/env python3
"""Validate Energy Manager v2 catalogue files without accessing Home Assistant.

Entity keys/ranges and daily timeline semantics follow the public Energy
Manager v2 importer, helper definitions and Custom tariff validator.
"""
import argparse
from datetime import date, datetime
import json
from pathlib import Path
import re
import sys

STATES = {
    "ACT": {"Evoenergy"},
    "NSW": {"Ausgrid", "Endeavour", "Essential Energy"},
    "QLD": {"Energex", "Ergon Energy", "Essential Energy"},
    "SA": {"SA Power Networks"},
    "TAS": {"TasNetworks"},
    "VIC": {"Ausnet", "CitiPower", "Jemena", "Powercor", "United Energy"},
}
FILE = re.compile(r"(ACT|NSW|QLD|SA|TAS|VIC)/[A-Za-z0-9][A-Za-z0-9_-]{0,199}\.json")
TIME = re.compile(r"(\d{1,2}):(\d{2})(?::(\d{2}))?")
IMPORT = [f"other_{band}_{i}" for band in ("peak", "offpeak", "shoulder") for i in range(1, 4)] + ["other_additional_1", "other_free_1"]
EXPORT = [f"other_export_{i}" for i in range(1, 4)]

# Match the existing public HA helper limits, not arbitrary price limits.
NUMBERS = {f"input_number.other_{b}_tariff": (0, 1) for b in ("peak", "offpeak", "shoulder", "additional")}
NUMBERS.update({"input_number.electricity_provider_daily_charge": (0, 10),
                "input_number.other_free_kwh": (0, 100),
                "input_number.other_free_excess_tariff": (0, 1),
                "input_number.other_free_1_battery_restrict_under": (0, 100)})
BOOLS = {f"input_boolean.{p}" for p in IMPORT + EXPORT}
BOOLS.update(f"input_boolean.{p}" for p in ("other_additional_bat_1", "other_free_bat_1",
                                            "other_free_force_import", "other_free_import_limit",
                                            "other_free_1_restrict"))
TIMES = {f"input_datetime.{p}_{edge}" for p in IMPORT + EXPORT for edge in ("start", "end")}
SELECTS = {}
for i in range(1, 4):
    for b in ("offpeak", "shoulder"):
        NUMBERS[f"input_number.other_{b}_{i}_battery_restrict_under"] = (0, 100)
        BOOLS.update((f"input_boolean.other_{b}_bat_{i}", f"input_boolean.other_{b}_{i}_restrict"))
    p = f"other_export_{i}"
    NUMBERS.update({f"input_number.{p}_tariff": (0, 1), f"input_number.{p}_excess_tariff": (-1, 1),
                    f"input_number.{p}_kwh": (0, 100), f"input_number.{p}_battery_limit": (0, 100)})
    BOOLS.update((f"input_boolean.{p}_export", f"input_boolean.{p}_limit"))
    SELECTS[f"input_select.{p}_limit_type"] = {"none", "fixed", "tiered"}
    SELECTS[f"input_select.{p}_limit_reset"] = {"local_day", "billing_period_daily_average"}
REQUIRED = set(NUMBERS) | BOOLS | TIMES | set(SELECTS)
META = ("provider", "plan", "state", "dnsp", "effective_from", "source_checked")


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key {key!r}")
        obj[key] = value
    return obj


def reject_constant(value):
    raise ValueError(f"non-standard JSON constant {value}")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object,
                      parse_constant=reject_constant)


def normalise(value):
    return re.sub(r"\s+", "", value).casefold()


def local_seconds(value):
    m = TIME.fullmatch(value) if isinstance(value, str) else None
    if m:
        h, minute, s = (int(x or 0) for x in m.groups())
        if h < 24 and minute < 60 and s < 60:
            return h * 3600 + minute * 60 + s
    raise ValueError("expected a local time HH:MM[:SS]")


def parse_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("expected YYYY-MM-DD")
    return date.fromisoformat(value)


def clock(seconds):
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def timeline(entities, periods, name, error):
    # Same rule as the public Custom tariff validator: equal endpoints mean
    # all day, end before start wraps midnight, disabled periods are ignored.
    segments = []
    for p in periods:
        if not entities[f"input_boolean.{p}"]:
            continue
        start, end = (local_seconds(entities[f"input_datetime.{p}_{k}"]) for k in ("start", "end"))
        if start == end:
            segments.append((0, 86400, p))
        elif start < end:
            segments.append((start, end, p))
        else:
            segments.extend(((0, end, p), (start, 86400, p)))
    covered = 0
    previous = ""
    for start, end, p in sorted(segments):
        if start == end:
            continue
        if start > covered:
            error(f"{name} coverage gap {clock(covered)}–{clock(start)}")
        if start < covered:
            error(f"{name} overlap: {previous} and {p} from {clock(start)} to {clock(min(covered, end))}")
        if end > covered:
            covered, previous = end, p
    if covered < 86400:
        error(f"{name} coverage gap {clock(covered)}–24:00:00")


def validate_plan(plan, entry, error, warn):
    if not isinstance(plan, dict):
        error("plan must be an object")
        return
    if plan.get("format") != "energy_manager_custom_tariff" or type(plan.get("version")) is not int or plan["version"] != 2:
        error("expected energy_manager_custom_tariff, version 2")
    for key in sorted(plan.keys() - {"format", "version", "name", "entities", *META}):
        warn(f"unrecognised top-level field {key!r}; not validated or modelled")
    for key in ("name", *META):
        if not isinstance(plan.get(key), str) or not plan[key].strip():
            error(f"missing or invalid {key}")
    for key in ("effective_from", "source_checked"):
        try:
            parsed = parse_date(plan.get(key))
            if key == "effective_from" and (date.today() - parsed).days > 365:
                warn("effective date is more than 12 months old; check rates remain current")
        except ValueError as exc:
            error(f"{key}: {exc}")
    for key in ("state", "provider", "effective_from", "name"):
        expected = entry.get("label" if key == "name" else key)
        if plan.get(key) != expected:
            error(f"{key} differs from catalogue index ({plan.get(key)!r} vs {expected!r})")
    if isinstance(plan.get("dnsp"), str):
        if normalise(plan["dnsp"]) != normalise(entry["dnsp"]):
            error("DNSP differs from catalogue index")
        elif plan["dnsp"] != entry["dnsp"]:
            warn("DNSP spelling differs from catalogue index")
    for key in ("plan", "source_checked"):
        if plan.get(key) != entry.get(key):
            warn(f"{key} differs from catalogue index ({plan.get(key)!r} vs {entry.get(key)!r})")
    e = plan.get("entities")
    if not isinstance(e, dict):
        error("entities must be an object")
        return
    missing, unexpected = REQUIRED - e.keys(), e.keys() - REQUIRED
    for key in sorted(missing):
        error(f"missing entity {key}")
    for key in sorted(unexpected):
        error(f"unsupported entity {key}")
    valid = not missing
    for key, (lo, hi) in NUMBERS.items():
        if key not in e:
            continue
        value = e[key]
        if type(value) not in (int, float) or not lo <= value <= hi:
            error(f"{key}: expected number between {lo} and {hi}")
            valid = False
        elif key.endswith("_tariff") and ((("other_export_" in key) and value > 0.5) or ("other_export_" not in key and value > 0.75)):
            warn(f"{key}: unusually high rate {value} AUD/kWh; verify source")
    for key in BOOLS & e.keys():
        if type(e[key]) is not bool:
            error(f"{key}: expected JSON boolean")
            valid = False
    for key in TIMES & e.keys():
        try:
            local_seconds(e[key])
        except ValueError as exc:
            error(f"{key}: {exc}")
            valid = False
    for key, values in SELECTS.items():
        if key in e and (not isinstance(e[key], str) or e[key] not in values):
            error(f"{key}: expected one of {', '.join(sorted(values))}")
            valid = False
    if not valid:
        return
    for p in EXPORT:
        mode = e[f"input_select.{p}_limit_type"]
        if e[f"input_boolean.{p}_limit"] != (mode == "fixed"):
            error(f"{p}: fixed cap boolean disagrees with limit type")
        if mode == "tiered" and e[f"input_number.{p}_kwh"] <= 0:
            error(f"{p}: tiered allowance must be positive")
    if e["input_boolean.other_free_import_limit"] and e["input_boolean.other_free_1"] and e["input_number.other_free_kwh"] == 0:
        warn("enabled free import allowance is zero; verify intended behaviour")
    for p in IMPORT + EXPORT:
        if e[f"input_boolean.{p}"]:
            for edge in ("start", "end"):
                if local_seconds(e[f"input_datetime.{p}_{edge}"]) % 300:
                    warn(f"{p}_{edge}: not aligned to a five-minute interval")
    timeline(e, IMPORT, "Import", error)
    timeline(e, EXPORT, "Feed-in", error)


def validate_catalogue(root):
    errors, warnings = [], []
    def report(path, message, level):
        (errors if level == "error" else warnings).append((str(path), message))
    index_path = root / "index.json"
    try:
        index = read_json(index_path)
    except (OSError, ValueError) as exc:
        return [(str(index_path), str(exc))], [], 0
    if not isinstance(index, dict) or index.get("format") != "energy_manager_tariff_index" or type(index.get("version")) is not int or index["version"] != 2 or not isinstance(index.get("plans"), list):
        return [(str(index_path), "expected v2 tariff index with plans array")], [], 0
    try:
        stamp = datetime.fromisoformat(index["updated_at"].replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            raise ValueError("missing timezone")
    except (KeyError, AttributeError, TypeError, ValueError):
        report(index_path, "updated_at must be an ISO timestamp with timezone", "error")
    if not index["plans"]:
        report(index_path, "catalogue must contain at least one plan", "error")
    seen_files, seen_labels, identities = set(), set(), set()
    for i, entry in enumerate(index["plans"], 1):
        def index_error(message):
            report(index_path, f"entry {i}: {message}", "error")
        if not isinstance(entry, dict):
            index_error("expected object")
            continue
        if any(not isinstance(entry.get(k), str) or not entry[k].strip() for k in ("label", "file", *META)):
            index_error("missing or invalid metadata")
            continue
        f = entry["file"]
        if not FILE.fullmatch(f):
            index_error(f"invalid state-folder filename {f!r}")
            continue
        if f in seen_files:
            index_error(f"duplicate file {f}")
            continue
        seen_files.add(f)
        label = entry["label"].casefold()
        if label in seen_labels:
            index_error(f"duplicate label {entry['label']!r}")
        seen_labels.add(label)
        identity = tuple(normalise(entry[k]) for k in ("provider", "plan", "state", "dnsp", "effective_from"))
        if identity in identities:
            index_error(f"duplicate plan identity {entry['label']!r}")
        identities.add(identity)
        if entry["state"] != f.split("/")[0]:
            index_error(f"state does not match folder: {f}")
        if entry["dnsp"] not in STATES.get(entry["state"], set()):
            index_error(f"unsupported DNSP/state combination {entry['dnsp']!r}/{entry['state']}")
        for key in ("effective_from", "source_checked"):
            try:
                parse_date(entry[key])
            except ValueError as exc:
                index_error(f"{key}: {exc}")
        path = root / f
        def error(message):
            report(path, message, "error")
        def warn(message):
            report(path, message, "warning")
        try:
            if path.is_symlink() or path.parent.is_symlink():
                raise ValueError("symlinked plan or state directory is not allowed")
            plan = read_json(path)
        except (OSError, ValueError) as exc:
            error(str(exc))
            continue
        validate_plan(plan, entry, error, warn)
    for path in sorted(root.rglob("*.json")):
        f = path.relative_to(root).as_posix()
        if f != "index.json" and f not in seen_files:
            report(path, "tariff JSON is not listed in index.json", "error")
    return errors, warnings, len(seen_files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tariffs", type=Path, default=Path(__file__).resolve().parents[1] / "tariffs")
    args = parser.parse_args()
    errors, warnings, count = validate_catalogue(args.tariffs)
    for level, messages in (("ERROR", errors), ("WARNING", warnings)):
        for path, message in messages:
            print(f"{level}: {path}: {message}")
    print(f"Checked {count} tariff files: {len(errors)} errors, {len(warnings)} warnings")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
