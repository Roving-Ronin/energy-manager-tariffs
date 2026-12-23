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


if __name__ == "__main__":
    unittest.main()
