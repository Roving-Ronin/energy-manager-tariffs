"""Plan file v3 (main-v3): import and export periods with days and months, as agreed with the EM developer.

The cases are the proposal's (§5, §6): Origin Weekend Shift, a gap on Sundays only, an overlap in July only, and a
Friday window that runs past midnight into Saturday."""
import copy
from datetime import date

import pytest
from conftest import read, write

import check_catalogue as cc

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri"]


def priced(pid, start, end, tariff, days=None, months=None, ptype="peak"):
    p = {"id": pid, "type": ptype, "start": start, "end": end, "tariff": tariff, "allow_battery_charging": False,
         "restrict_battery_discharge": False, "battery_restrict_under_pct": 0}
    if days:
        p["days"] = days
    if months:
        p["months"] = months
    return p


FEED_IN = {"id": "export_1", "start": "00:00:00", "end": "00:00:00", "tariff": 0.03, "allow_battery_export": False,
           "battery_limit_pct": 100, "limit_type": "none", "limit_kwh": 0, "excess_tariff": 0,
           "limit_reset": "local_day"}

# Origin Energy Weekend Shift (ORI1221934MRE1): 33.22c weekdays, 16.61c weekends, 3c feed-in (proposal §5)
WEEKEND_SHIFT = {
    "format": "energy_manager_custom_tariff", "version": 3,
    "name": "Origin Energy - Weekend Shift (ORI1221934MRE1) - NSW - Ausgrid - 2026-12-01",
    "provider": "Origin Energy", "plan": "Weekend Shift (ORI1221934MRE1)", "state": "NSW", "dnsp": "Ausgrid",
    "effective_from": "2026-12-01", "source_checked": "2026-12-02", "supply_charge": 1.5873,
    "import_periods": [priced("peak_1", "00:00:00", "00:00:00", 0.3322, WEEKDAYS),
                       priced("offpeak_1", "00:00:00", "00:00:00", 0.1661, ["sat", "sun"], ptype="offpeak")],
    "export_periods": [FEED_IN],
    "settings": {"free_force_import": False},
}
FILE = "NSW/OriginEnergy-WeekendShift-ORI1221934MRE1-NSW-Ausgrid-20261201.json"


def problems(doc):
    rep = cc.Report()
    cc.check_plan(FILE, doc, rep, None, date(2026, 12, 26))
    return [m for _, m in rep.errors]


def changed(change):
    doc = copy.deepcopy(WEEKEND_SHIFT)
    change(doc)
    return problems(doc)


def test_weekend_shift_passes():
    assert problems(WEEKEND_SHIFT) == []


def test_sunday_only_gap_is_named():
    def change(d):
        d["import_periods"][1]["days"] = ["sat"]
    found = changed(change)
    assert any("no import period on sun at 00:00-00:00" in m for m in found), found


def test_july_only_overlap_is_named():
    def change(d):
        d["import_periods"].append(priced("peak_2", "17:00:00", "20:00:00", 0.5, months=[7]))
    found = changed(change)
    assert any("overlap" in m and "in Jul" in m and "17:00-20:00" in m for m in found), found


def test_friday_window_runs_into_saturday():
    """A Friday 21:00-07:00 period covers Friday 21:00 to Saturday 07:00 (the day it starts on owns it)."""
    def change(d):
        d["import_periods"] = [
            priced("peak_1", "07:00:00", "21:00:00", 0.33),                       # every day 07:00-21:00
            priced("offpeak_1", "21:00:00", "07:00:00", 0.15, ["sun", "mon", "tue", "wed", "thu", "fri"], ptype="offpeak"),
            priced("offpeak_2", "21:00:00", "00:00:00", 0.15, ["sat"], ptype="offpeak"),  # Saturday to midnight only
            priced("offpeak_3", "00:00:00", "07:00:00", 0.15, ["sun"], ptype="offpeak"),  # so Sunday morning is its own
        ]
    assert changed(change) == []

    def gap(d):  # Saturday's evening period stops at 23:00: the last hour before midnight has no rate
        change(d)
        d["import_periods"][2]["end"] = "23:00:00"
    found = changed(gap)
    assert any("no import period on sat at 23:00-00:00" in m for m in found), found


@pytest.mark.parametrize("change, expect", [
    (lambda d: d["import_periods"][0].update(days=[]), '"days"'),
    (lambda d: d["import_periods"][0].update(days=["monday"]), '"days"'),
    (lambda d: d["import_periods"][0].update(months=[13]), '"months"'),
    (lambda d: d["import_periods"][0].update(type="cheap"), '"type"'),
    (lambda d: d["import_periods"][0].update(tariff=1.5), '"tariff"'),
    (lambda d: d["import_periods"][1].update(id="peak_1"), "used twice"),
    (lambda d: d["import_periods"][0].pop("allow_battery_charging"), "allow_battery_charging"),
    (lambda d: d["export_periods"][0].update(limit_type="tiered"), "tiered needs"),
    (lambda d: d["export_periods"][0].update(excess_tariff=-2), '"excess_tariff"'),
    (lambda d: d["import_periods"][0].update(import_limit_kwh=10), "only a free period"),
    (lambda d: d.pop("supply_charge"), "supply_charge"),
    (lambda d: d.update(settings={}), "free_force_import"),
    (lambda d: d.update(version=4), '"version"'),
])
def test_period_mistakes(change, expect):
    found = changed(change)
    assert any(expect in m for m in found), found


def test_free_period_and_allowance_group():
    def change(d):
        d["import_periods"] = [
            priced("peak_1", "14:00:00", "11:00:00", 0.4),
            {"id": "free_1", "type": "free", "start": "11:00:00", "end": "14:00:00", "tariff": 0,
             "allow_battery_charging": True, "restrict_battery_discharge": True, "battery_restrict_under_pct": 100,
             "import_limit_kwh": 50, "excess_tariff": 0.27478},
        ]
        d["export_periods"] = [
            dict(FEED_IN, id="export_1", start="00:00:00", end="07:00:00", limit_type="tiered", limit_kwh=10,
                 excess_tariff=0.01, allowance_group="feed_in"),
            dict(FEED_IN, id="export_2", start="07:00:00", end="22:00:00", tariff=0.05),
            dict(FEED_IN, id="export_3", start="22:00:00", end="00:00:00", limit_type="tiered", limit_kwh=10,
                 excess_tariff=0.01, allowance_group="feed_in"),
        ]
    assert changed(change) == []

    def mismatch(d):
        change(d)
        d["export_periods"][2]["limit_kwh"] = 12
    assert any("allowance group" in m for m in changed(mismatch))

    def free_rate(d):
        change(d)
        d["import_periods"][1]["tariff"] = 0.1
    assert any("free period's tariff must be 0" in m for m in changed(free_rate))


def test_max_export_rate_v3():
    doc = copy.deepcopy(WEEKEND_SHIFT)
    assert cc.plan_max_export_rate(doc) == 0.03
    doc["export_periods"].append(dict(FEED_IN, id="export_2", tariff=0.15, limit_type="tiered", limit_kwh=30,
                                      excess_tariff=0.2, months=[1]))
    assert cc.plan_max_export_rate(doc) == 0.2


def test_index_entry_needs_its_version(tariffs):
    """On a catalogue of v2 and v3 plans, each index entry says its file's version."""
    if len(cc.PLAN_VERSIONS) < 2:
        pytest.skip("this branch holds one plan-file version")
    index = read(tariffs / "index.json")
    entry = next(e for e in index["plans"] if e.get("version") == 3)
    entry["version"] = 2
    write(tariffs / "index.json", index)
    found = [m for _, m in cc.check_catalogue(tariffs, None, date.today()).errors]
    assert any('needs "version": 3' in m for m in found), found
