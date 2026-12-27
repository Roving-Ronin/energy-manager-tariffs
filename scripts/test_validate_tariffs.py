"""Offline regression tests for the public catalogue validator."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

import validate_tariffs as v


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "QLD").mkdir()
        self.path = self.root / "QLD/example.json"
        self.entry = dict(label="Example", file="QLD/example.json", provider="Example",
                          plan="Example", state="QLD", dnsp="Energex",
                          effective_from="2026-07-01", source_checked="2026-07-01")
        self.index = dict(format="energy_manager_tariff_index", version=2,
                          updated_at="2026-07-01T00:00:00Z", plans=[self.entry])
        e = {k: 0 for k in v.NUMBERS}
        e.update({k: False for k in v.BOOLS})
        e.update({k: "00:00:00" for k in v.TIMES})
        e.update({k: "none" if k.endswith("_type") else "local_day" for k in v.SELECTS})
        e["input_boolean.other_peak_1"] = True
        e["input_boolean.other_export_1"] = True
        self.plan = dict(format="energy_manager_custom_tariff", version=2, name="Example",
                         entities=e, **{k: self.entry[k] for k in v.META})
        self.e = e

    def run_check(self):
        self.path.write_text(json.dumps(self.plan), encoding="utf-8")
        (self.root / "index.json").write_text(json.dumps(self.index), encoding="utf-8")
        return v.validate_catalogue(self.root)

    def assert_error(self, substring):
        errors, _, _ = self.run_check()
        self.assertTrue(any(substring in message for _, message in errors), errors)

    def test_valid_flat_rate_equal_times(self):
        self.assertEqual(self.run_check()[0], [])

    def test_valid_midnight_wrapping_and_disabled_period(self):
        self.e.update({"input_datetime.other_peak_1_start": "17:00:00",
                       "input_datetime.other_peak_1_end": "07:00:00",
                       "input_boolean.other_offpeak_1": True,
                       "input_datetime.other_offpeak_1_start": "07:00:00",
                       "input_datetime.other_offpeak_1_end": "17:00:00"})
        self.assertEqual(self.run_check()[0], [])

    def test_import_overlap(self):
        self.e["input_boolean.other_offpeak_1"] = True
        self.assert_error("Import overlap")

    def test_feed_in_gap(self):
        self.e["input_datetime.other_export_1_end"] = "06:00"
        self.assert_error("Feed-in coverage gap")

    def test_missing_excess_rate_even_when_disabled(self):
        del self.e["input_number.other_free_excess_tariff"]
        self.assert_error("missing entity input_number.other_free_excess_tariff")

    def test_zero_excess_rate_valid(self):
        self.e.update({"input_boolean.other_peak_1": False, "input_boolean.other_free_1": True,
                       "input_boolean.other_free_import_limit": True, "input_number.other_free_kwh": 24})
        self.assertEqual(self.run_check()[0], [])

    def test_negative_export_excess_rate_valid(self):
        self.e.update({"input_select.other_export_1_limit_type": "tiered",
                       "input_number.other_export_1_kwh": 10,
                       "input_number.other_export_1_excess_tariff": -0.1,
                       "input_select.other_export_1_limit_reset": "billing_period_daily_average"})
        self.assertEqual(self.run_check()[0], [])

    def test_invalid_tier_allowance(self):
        self.e["input_select.other_export_1_limit_type"] = "tiered"
        self.assert_error("tiered allowance must be positive")

    def test_fixed_zero_cap_valid(self):
        self.e.update({"input_select.other_export_1_limit_type": "fixed",
                       "input_boolean.other_export_1_limit": True})
        self.assertEqual(self.run_check()[0], [])

    def test_fixed_flag_conflict(self):
        self.e["input_boolean.other_export_1_limit"] = True
        self.assert_error("fixed cap boolean disagrees")

    def test_invalid_type_and_rate(self):
        self.e["input_number.other_peak_tariff"] = True
        self.assert_error("expected number")
        self.e["input_number.other_peak_tariff"] = 1.01
        self.assert_error("expected number")

    def test_invalid_time(self):
        self.e["input_datetime.other_peak_1_end"] = "24:00"
        self.assert_error("expected a local time")

    def test_unknown_entity(self):
        self.e["input_number.demand"] = 1
        self.assert_error("unsupported entity")

    def test_invalid_dnsps(self):
        self.entry["dnsp"] = "Ausgrid"
        self.assert_error("unsupported DNSP/state")

    def test_index_metadata_difference_warning(self):
        self.plan["source_checked"] = "2026-07-02"
        errors, warnings, _ = self.run_check()
        self.assertEqual(errors, [])
        self.assertTrue(any("source_checked differs" in msg for _, msg in warnings))

    def test_duplicate_file(self):
        self.index["plans"].append(copy.deepcopy(self.entry))
        self.assert_error("duplicate file")

    def test_unindexed_plan(self):
        (self.root / "QLD/extra.json").write_text("{}")
        self.assert_error("not listed")

    def test_unsafe_path(self):
        self.entry["file"] = "QLD/../example.json"
        self.assert_error("invalid state-folder filename")

    def test_duplicate_json_key(self):
        self.run_check()
        self.path.write_text('{"version":2,"version":2}')
        errors, _, _ = v.validate_catalogue(self.root)
        self.assertTrue(any("duplicate JSON key" in msg for _, msg in errors))

    def test_invalid_date(self):
        self.entry["effective_from"] = "2026-02-30"
        self.assert_error("effective_from")

    def test_missing_plan(self):
        self.run_check()
        self.path.unlink()
        errors, _, _ = v.validate_catalogue(self.root)
        self.assertTrue(errors)

    def test_empty_catalogue(self):
        self.index["plans"] = []
        self.assert_error("at least one plan")



class V3CatalogueTests(unittest.TestCase):
    """Plan file v3 in a v3 index (main-v3): periods with days and months."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "NSW").mkdir()
        self.path = self.root / "NSW/weekend.json"
        self.entry = dict(label="Origin Energy - Weekend Shift - NSW - Ausgrid - 2026-12-01", file="NSW/weekend.json",
                          provider="Origin Energy", plan="Weekend Shift", state="NSW", dnsp="Ausgrid",
                          effective_from="2026-12-01", source_checked="2026-12-02", version=3)
        self.index = dict(format="energy_manager_tariff_index", version=3,
                          updated_at="2026-12-26T00:00:00Z", plans=[self.entry])

        def priced(pid, start, end, tariff, days=None, months=None, ptype="peak"):
            p = dict(id=pid, type=ptype, start=start, end=end, tariff=tariff, allow_battery_charging=False,
                     restrict_battery_discharge=False, battery_restrict_under_pct=0)
            if days:
                p["days"] = days
            if months:
                p["months"] = months
            return p
        self.priced = priced
        # Origin Energy Weekend Shift: 33.22c on weekdays, 16.61c at weekends, 3c feed-in
        self.plan = dict(format="energy_manager_custom_tariff", version=3, name=self.entry["label"],
                         supply_charge=1.5873, settings=dict(free_force_import=False),
                         import_periods=[priced("peak_1", "00:00:00", "00:00:00", 0.3322, ["mon", "tue", "wed", "thu", "fri"]),
                                         priced("offpeak_1", "00:00:00", "00:00:00", 0.1661, ["sat", "sun"], ptype="offpeak")],
                         export_periods=[dict(id="export_1", start="00:00:00", end="00:00:00", tariff=0.03,
                                              allow_battery_export=False, battery_limit_pct=100, limit_type="none",
                                              limit_kwh=0, excess_tariff=0, limit_reset="local_day")],
                         **{k: self.entry[k] for k in v.META})

    def run_check(self):
        self.path.write_text(json.dumps(self.plan), encoding="utf-8")
        (self.root / "index.json").write_text(json.dumps(self.index), encoding="utf-8")
        return v.validate_catalogue(self.root)

    def assert_error(self, substring):
        errors, _, _ = self.run_check()
        self.assertTrue(any(substring in message for _, message in errors), errors)

    def test_valid_weekday_and_weekend_rates(self):
        self.assertEqual(self.run_check()[0], [])

    def test_gap_on_sundays_only(self):
        self.plan["import_periods"][1]["days"] = ["sat"]
        self.assert_error("Import coverage gap 00:00:00–24:00:00 on sun")

    def test_overlap_in_july_only(self):
        self.plan["import_periods"].append(self.priced("peak_2", "17:00:00", "20:00:00", 0.5, months=[7]))
        self.assert_error("in Jul")

    def test_friday_window_runs_into_saturday(self):
        # A Friday 21:00-07:00 period covers Friday 21:00 to Saturday 07:00 (the day it starts on)
        self.plan["import_periods"] = [
            self.priced("peak_1", "07:00:00", "21:00:00", 0.33),
            self.priced("offpeak_1", "21:00:00", "07:00:00", 0.15, ["sun", "mon", "tue", "wed", "thu", "fri"], ptype="offpeak"),
            self.priced("offpeak_2", "21:00:00", "00:00:00", 0.15, ["sat"], ptype="offpeak"),
            self.priced("offpeak_3", "00:00:00", "07:00:00", 0.15, ["sun"], ptype="offpeak")]
        self.assertEqual(self.run_check()[0], [])
        self.plan["import_periods"][3]["end"] = "06:00:00"
        self.assert_error("Import coverage gap 06:00:00–07:00:00 on sun")

    def test_empty_or_bad_days_and_months(self):
        self.plan["import_periods"][0]["days"] = []
        self.assert_error("days must list")
        self.plan["import_periods"][0]["days"] = ["mon", "tue", "wed", "thu", "fri"]
        self.plan["import_periods"][0]["months"] = [13]
        self.assert_error("months must list")

    def test_free_period_rules(self):
        self.plan["import_periods"][0]["type"] = "free"
        self.assert_error("missing import_limit_kwh")
        self.plan["import_periods"][0].update(import_limit_kwh=50, excess_tariff=0.27)
        self.assert_error("free period's tariff must be 0")

    def test_tiered_and_allowance_group(self):
        e = self.plan["export_periods"][0]
        e["limit_type"] = "tiered"
        self.assert_error("tiered allowance must be positive")
        e.update(start="00:00:00", end="07:00:00", limit_kwh=10, excess_tariff=0.01, allowance_group="fit")
        self.plan["export_periods"] += [dict(e, id="export_2", start="07:00:00", end="22:00:00", limit_type="none",
                                             limit_kwh=0, excess_tariff=0, tariff=0.05, allowance_group=None),
                                        dict(e, id="export_3", start="22:00:00", end="00:00:00", limit_kwh=12)]
        del self.plan["export_periods"][1]["allowance_group"]
        self.assert_error("allowance group 'fit' must have one allowance")

    def test_entry_version_must_match(self):
        self.entry["version"] = 2
        self.assert_error("differs from the plan file's 3")
        del self.entry["version"]
        self.assert_error("version must be 2 or 3")

    def test_v3_plan_in_v2_index_is_rejected(self):
        self.index["version"] = 2
        self.assert_error("version 2")

    def test_v2_plan_in_v3_index_still_validates(self):
        e = {k: 0 for k in v.NUMBERS}
        e.update({k: False for k in v.BOOLS})
        e.update({k: "00:00:00" for k in v.TIMES})
        e.update({k: "none" if k.endswith("_type") else "local_day" for k in v.SELECTS})
        e["input_boolean.other_peak_1"] = True
        e["input_boolean.other_export_1"] = True
        self.plan = dict(format="energy_manager_custom_tariff", version=2, name=self.entry["label"], entities=e,
                         **{k: self.entry[k] for k in v.META})
        self.entry["version"] = 2
        self.assertEqual(self.run_check()[0], [])


if __name__ == "__main__":
    unittest.main()
