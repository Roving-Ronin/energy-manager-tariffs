"""The v3 converter (uta_to_em.convert_v3) on small plans written here in the library's format.

Needs a Utility Tariff Assistant checkout for its pricing engine: UTA_REPO, else ../Utility-Tariff-Assistant beside
this repo. Without one these tests are skipped (the Tests workflow checks one out for them). Each plan is converted,
checked with check_catalogue.check_periods, and priced against the engine at every minute of every weekday x month.
"""
import os
from datetime import date
from pathlib import Path

import pytest

import check_catalogue as cc
import uta_to_em as u

UTA = Path(os.environ.get("UTA_REPO") or Path(__file__).resolve().parents[1].parent / "Utility-Tariff-Assistant")
try:
    ENGINE = u.engine_root(str(UTA))
    import sys
    sys.path.insert(0, ENGINE)
    from engine.model import load_plan
except (Exception, SystemExit):  # no checkout, or its engine's package isn't installed
    pytest.skip(f"needs a Utility Tariff Assistant checkout with its engine (UTA_REPO; tried {UTA})",
                allow_module_level=True)


def plan(imp, exp, seasons=None, plan_id="TST000001MRE1"):
    raw = {
        "format": "ha_tariff_plan", "version": 1, "country": "AU", "region": "NSW", "dnsp": "Ausgrid",
        "retailer": "Origin Energy", "plan": "Test Plan", "plan_id": plan_id, "customer_type": "residential",
        "effective_from": "2026-12-01", "effective_to": None,
        "source": {"type": "EME", "url": "https://example.invalid", "checked": "2026-12-02"},
        "currency": "AUD", "timezone": "Australia/Sydney", "holidays": {"treat_as": "none"},
        "supply_charge": {"rate": 1.2, "unit": "per_day"},
        "import": {"periods": imp}, "export": {"periods": exp}, "demand": [], "controlled_load": [],
    }
    if seasons:
        raw["seasons"] = seasons
    return raw


FEED_IN = [{"id": "feed_in", "name": "Feed-in", "rate": 0.03, "default": True}]


def convert_and_check(raw):
    """Convert, check the file, and compare every minute of every weekday x month with the engine."""
    doc, issues = u.convert_v3(raw)
    rep = cc.Report()
    cc.check_periods("test.json", doc, rep)
    assert rep.errors == [], rep.errors
    engine_plan = load_plan(raw)
    for d in range(7):
        for m in range(1, 13):
            season = engine_plan.season_for_month(m) if engine_plan.seasons else None
            for stream, periods in ((engine_plan.import_, doc["import_periods"]), (engine_plan.export, doc["export_periods"])):
                line = u.timeline(stream, d, season)
                today = [p for p in periods if cc.period_applies(p, d, m)]
                spill = [p for p in periods if cc.period_applies(p, (d - 1) % 7, m) and cc.period_minutes(p)[1]]
                for minute in range(1440):
                    want = round(u.base_rate(line[minute]) or 0.0, 5)
                    got = [p["tariff"] for p in today if any(lo <= minute < hi for lo, hi in cc.period_minutes(p)[0])] + \
                          [p["tariff"] for p in spill if any(lo <= minute < hi for lo, hi in cc.period_minutes(p)[1])]
                    assert got == [want], (d, m, minute, want, got)
    return doc, issues


def windows(doc, kind="import"):
    return [(p["type"] if kind == "import" else p["id"], p["start"][:5], p["end"][:5], p["tariff"], p.get("days"), p.get("months"))
            for p in doc[f"{kind}_periods"]]


def test_weekend_rates():
    """Origin Weekend Shift's shape: one rate on weekdays, another at weekends (the proposal's example, §5)."""
    doc, issues = convert_and_check(plan([
        {"id": "off_peak", "name": "Off peak", "rate": 0.1661, "windows": [{"days": "weekends", "all_day": True}]},
        {"id": "peak", "name": "Peak", "rate": 0.3322, "default": True}], FEED_IN))
    assert doc["version"] == 3
    assert windows(doc) == [("peak", "00:00", "00:00", 0.3322, ["mon", "tue", "wed", "thu", "fri"], None),
                            ("offpeak", "00:00", "00:00", 0.1661, ["sat", "sun"], None)]
    assert doc["import_periods"][1]["allow_battery_charging"]  # the cheap weekend charges for the dear week
    assert not any("weekend" in i for i in issues)


def test_seasonal_peak():
    """A peak in summer and winter only; shoulder months have no peak. Months with the same rates go together."""
    doc, _ = convert_and_check(plan([
        {"id": "peak", "name": "Peak", "rate": 0.55, "windows": [{"days": "all", "start": "15:00", "end": "21:00",
                                                                  "seasons": ["summer", "winter"]}]},
        {"id": "off_peak", "name": "Off peak", "rate": 0.25, "default": True}], FEED_IN,
        seasons={"summer": [11, 12, 1, 2, 3], "winter": [6, 7, 8], "shoulder": [4, 5, 9, 10]}))
    peak = [p for p in doc["import_periods"] if p["type"] == "peak"]
    assert [(p["start"], p["end"], p.get("months")) for p in peak] == [("15:00:00", "21:00:00", [1, 2, 3, 6, 7, 8, 11, 12])]


def test_weekday_overnight_window_stays_split_at_midnight():
    """Weekdays 22:00-07:00: the engine counts each part on its own calendar day, so the periods split at midnight."""
    doc, _ = convert_and_check(plan([
        {"id": "off_peak", "name": "Off peak", "rate": 0.18, "windows": [{"days": "weekdays", "start": "22:00", "end": "07:00"}]},
        {"id": "peak", "name": "Peak", "rate": 0.40, "default": True}], FEED_IN))
    assert all(p["end"] == "00:00:00" or p["start"] < p["end"] or p["start"] == p["end"] for p in doc["import_periods"])


def test_every_day_overnight_window_wraps():
    """Every day, all year, no allowance: one wrapping window, as v2 writes it."""
    doc, _ = convert_and_check(plan([
        {"id": "off_peak", "name": "Off peak", "rate": 0.18, "windows": [{"days": "all", "start": "21:00", "end": "07:00"}]},
        {"id": "peak", "name": "Peak", "rate": 0.40, "default": True}], FEED_IN))
    assert windows(doc) == [("peak", "07:00", "21:00", 0.4, None, None), ("offpeak", "21:00", "07:00", 0.18, None, None)]


def test_capped_free_window_and_battery_rules():
    """A free window capped at 50 kWh, then the shoulder rate: no grid charging outside it, force import on."""
    doc, _ = convert_and_check(plan([
        {"id": "free", "name": "Free", "tiers": [{"up_to_kwh": 50.0, "rate": 0.0}, {"use_period": "shoulder"}],
         "tier_reset": "day", "windows": [{"days": "all", "start": "11:00", "end": "14:00"}]},
        {"id": "peak", "name": "Peak", "rate": 0.45, "windows": [{"days": "all", "start": "15:00", "end": "21:00"}]},
        {"id": "shoulder", "name": "Shoulder", "rate": 0.27478, "default": True}],
        [{"id": "super", "name": "Super FiT", "tiers": [{"up_to_kwh": 30.0, "rate": 0.15}, {"use_period": "standard"}],
          "tier_reset": "day", "windows": [{"days": "all", "start": "18:00", "end": "21:00"}]},
         {"id": "standard", "name": "Standard FiT", "rate": 0.05, "default": True}]))
    free = next(p for p in doc["import_periods"] if p["type"] == "free")
    assert (free["import_limit_kwh"], free["excess_tariff"], free["allow_battery_charging"]) == (50.0, 0.27478, True)
    assert not any(p["allow_battery_charging"] for p in doc["import_periods"] if p["type"] != "free")
    assert doc["settings"]["free_force_import"] is True
    best = doc["export_periods"][0]
    assert (best["limit_type"], best["limit_kwh"], best["excess_tariff"], best["allow_battery_export"]) == ("tiered", 30.0, 0.05, False)
    assert cc.plan_max_export_rate(doc) == 0.15


def test_capped_feed_in_over_two_windows_shares_one_allowance():
    """One capped feed-in period that runs either side of midnight: two windows in a day, one shared counter."""
    doc, _ = convert_and_check(plan([{"id": "flat", "name": "Flat", "rate": 0.30, "default": True}],
        [{"id": "night", "name": "Night FiT", "tiers": [{"up_to_kwh": 5.0, "rate": 0.10}, {"rate": 0.01}],
          "tier_reset": "day", "windows": [{"days": "all", "start": "22:00", "end": "07:00"}]},
         {"id": "day", "name": "Day FiT", "rate": 0.04, "default": True}]))
    night = [p for p in doc["export_periods"] if p["tariff"] == 0.1]
    assert len(night) == 2 and {p["allowance_group"] for p in night} == {"export_night"}


def test_output_is_valid_in_a_catalogue_entry(tmp_path):
    """The converted file and an index entry with its version pass the whole catalogue check."""
    import json
    doc, _ = convert_and_check(plan([{"id": "flat", "name": "Flat", "rate": 0.30, "default": True}], FEED_IN))
    (tmp_path / "NSW").mkdir()
    file = u.em_path(doc)
    (tmp_path / file).write_text(json.dumps(doc), encoding="utf-8")
    entry = {k: doc[k] for k in ("provider", "plan", "state", "dnsp", "effective_from", "source_checked")}
    entry |= {"label": doc["name"], "file": file, "max_export_rate": cc.plan_max_export_rate(doc), "version": 3}
    (tmp_path / "index.json").write_text(json.dumps({"format": "energy_manager_tariff_index", "version": 3,
                                                     "updated_at": "2026-12-26T00:00:00Z", "plans": [entry]}),
                                         encoding="utf-8")
    if len(cc.PLAN_VERSIONS) < 2:
        pytest.skip("this branch's catalogue holds v2 only")
    assert [m for _, m in cc.check_catalogue(tmp_path, None, date(2026, 12, 26)).errors] == []
