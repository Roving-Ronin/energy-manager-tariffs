# Energy Manager tariff templates — v3

This branch (`main-v3`) is for Energy Manager releases that read plan file version 3. Energy Manager 2.2 uses
`main-v2`; 2.1.x and older use the original `main` branch.

The catalogue index is version 3, and every entry says its plan file's version (`"version": 3` or `2`). Plans
converted from the library are version 3; plans made by hand in Energy Manager stay version 2, which version 3 still
reads.

## Plan file v3

A version 3 plan lists its import and feed-in **periods**. Each period has its own rate and times, and can say on
which days of the week (`days`: `mon` … `sun`) and in which months (`months`: 1–12) it applies. A period without
`days` applies every day; one without `months` applies all year. That holds weekday and weekend rates, seasonal
rates, and any number of windows.

```json
{
  "format": "energy_manager_custom_tariff",
  "version": 3,
  "name": "Origin Energy - Weekend Shift (ORI1221934MRE1) - NSW - Ausgrid - 2026-12-01",
  "provider": "Origin Energy", "plan": "Weekend Shift (ORI1221934MRE1)", "state": "NSW", "dnsp": "Ausgrid",
  "effective_from": "2026-12-01", "source_checked": "2026-12-02",
  "supply_charge": 1.5873,
  "import_periods": [
    {"id": "peak_1", "type": "peak", "start": "00:00:00", "end": "00:00:00", "days": ["mon", "tue", "wed", "thu", "fri"],
     "tariff": 0.3322, "allow_battery_charging": false, "restrict_battery_discharge": false, "battery_restrict_under_pct": 0},
    {"id": "offpeak_1", "type": "offpeak", "start": "00:00:00", "end": "00:00:00", "days": ["sat", "sun"],
     "tariff": 0.1661, "allow_battery_charging": true, "restrict_battery_discharge": false, "battery_restrict_under_pct": 0}
  ],
  "export_periods": [
    {"id": "export_1", "start": "00:00:00", "end": "00:00:00", "tariff": 0.03, "allow_battery_export": false,
     "battery_limit_pct": 100, "limit_type": "none", "limit_kwh": 0, "excess_tariff": 0, "limit_reset": "local_day"}
  ],
  "settings": {"free_force_import": false}
}
```

- **Times:** start = end is all day; an end before the start runs past midnight, and the part after midnight belongs
  to the day the period starts on.
- **Import types:** `peak`, `shoulder`, `offpeak`, `additional` or `free`. A free period's tariff is 0, with
  `import_limit_kwh` (its daily allowance, or `null` for none) and `excess_tariff` (the rate once it's used).
- **Feed-in limits:** as version 2 below (`none`, `fixed`, `tiered`, with `limit_kwh`, `excess_tariff` and
  `limit_reset`). Periods that share one daily allowance carry the same `allowance_group`.
- **The 24-hour rule:** on every day of the week in every month, the import periods that apply must cover the whole
  day once, with no gaps or overlaps, and so must the feed-in periods.

The full rules are in [CONTRIBUTING.md](CONTRIBUTING.md#plan-file-v3).

## Plan file v2 (hand-made plans)

Version 2 files are Energy Manager's helper settings. All existing entity keys remain required. Each export period N (1–3) adds:

- `input_select.other_export_N_limit_type`: `none`, `fixed`, or `tiered`.
- `input_number.other_export_N_excess_tariff`: AUD/kWh, including zero.
- `input_select.other_export_N_limit_reset`: `local_day` or `billing_period_daily_average`.

`input_boolean.other_export_N_limit` is true only for fixed caps. `input_number.other_export_N_kwh` is the fixed cap or primary tier allowance. Tiered allowances count all grid exports during the configured window. `local_day` resets at local midnight; `billing_period_daily_average` allocates the daily allowance multiplied by the number of days in the billing period. Exhaustion changes the rate, not the physical export limit. Existing plans migrated without changing rates or limits.

## Catalogue layout

`tariffs/index.json` is the single catalogue index. Individual plan files are stored in state subfolders, e.g. `tariffs/QLD/AGL-BatteryRewards-QLD-Energex-20260701.json`. The corresponding `file` value is `QLD/AGL-BatteryRewards-QLD-Energex-20260701.json`. Use the plan's uppercase state code (`ACT`, `NSW`, `QLD`, `SA`, `TAS`, `VIC`); do not add flat plan definitions to this branch.

See [Tariff notes](TARIFF_NOTES.md) for plan-specific sources, assumptions and limitations.

## Plan library

**Browse the plans:** https://ha-energymanager.github.io/energy-manager-tariffs/ (this repo's GitHub Pages site)

The plan library shows the plans in this catalogue (`tariffs/index.json`), the list Energy Manager offers under
*Available Electricity Plan*:

- Filter by postcode, state, network, retailer, plan type (Single Rate, Time of Use, Demand, EV Plan, as the
  library names them) and features (free window, grid charging, battery export window, export cap), or search by
  plan name.
- Each plan shows its peak, shoulder, off-peak, free and feed-in times on a 24-hour timeline, its rates, and the
  battery settings it starts with, with the label to choose in Energy Manager (Copy).
- Every plan is checked against Energy Manager's rule that import and feed-in times each cover the whole day once.

To use a plan: set your *Electricity Distributor* in Energy Manager, press *Refresh Electricity Plans*, choose the
plan's label in *Available Electricity Plan*, then press *Import Selected Electricity Plan*.

## Where the plans come from

Most plans are converted each week from the [Utility Tariff Assistant](https://github.com/Roving-Ronin/Utility-Tariff-Assistant)
library, which imports retailers' published plans from Energy Made Easy (the AER's CDR data):
`.github/workflows/import-uta.yaml` runs `scripts/import_uta.py`, checks the result (Energy Manager's rules, the
catalogue validator and the tests) and, when every check passes, publishes it straight to the catalogue. If a check
fails, nothing is published: the changes go to a pull request for review instead. Residential
plans without a controlled load are included, with battery settings worked out from each plan's rates; plans that
have ended drop out. The settings the conversion uses (the feed-in rate needed before the battery exports, the
margin for grid charging, battery floors) are in [`scripts/em_rules.json`](scripts/em_rules.json): change a value
there and the next import applies it to every converted plan. A few plans were made by hand in Energy Manager and are kept where the library doesn't have
them.

## Adding a plan

Most plans arrive from the library each week, so check the plan browser first.

Export the plan from Energy Manager 2.2 or later, then open a new issue with the **Plan submission** form and paste the export.
Submissions are version 2 plans and go to `main-v2`; this branch takes them as they are.
A workflow builds the plan file and its `index.json` entry, checks it, and opens a pull request (or comments on the
issue with what to fix). Every change to `tariffs/` is checked by `.github/workflows/validate-tariffs.yml`
(see [scripts/VALIDATION.md](scripts/VALIDATION.md)) and by `.github/workflows/check-plans.yaml`: Energy
Manager's format and ranges, 24-hour coverage, no leftover template values (`x`, `202x-…`), names and labels that
match, Energy Manager's network names and the AER's retailer names. See [CONTRIBUTING.md](CONTRIBUTING.md).

The page is built by `scripts/build_em_catalogue.py` and published by `.github/workflows/pages.yaml` whenever
`tariffs/` changes on `main-v2`; on this branch it's built as a check, not published. Version 3 plans show one
timeline row per set of days and months (for example "Mon–Fri, Nov–Mar"). The postcode lookup uses [`postcodes.json`](postcodes.json): each postcode's networks (with
Energy Manager's names) and how many plans Energy Made Easy lists there, from the AER's Energy Product Reference Data.
The weekly import copies it from the [Utility Tariff Assistant](https://github.com/Roving-Ronin/Utility-Tariff-Assistant)
library, so anything that needs postcodes, Energy Manager included, can read it from this repository. A converted plan's
`index.json` entry also lists the postcodes on its network where it isn't sold (`excluded_postcodes`), which the
Postcode box and Energy Manager's postcode setting (`input_text.postcode`) use to hide it.

```bash
python3 scripts/build_em_catalogue.py --uta-repo ../Utility-Tariff-Assistant --out _build
python3 -m http.server -d _build/site 8000
```

`--convert` adds a preview of the next import (every plan the library would convert) to the build. Building needs
the library's pricing engine: `pip install -r ../Utility-Tariff-Assistant/requirements_engine.txt`. The conversion
rules are in [CLAUDE.md](CLAUDE.md). To check the version 3 converter against the library's own engine (every plan,
every weekday and month), run `python3 scripts/verify_v3.py --uta-repo ../Utility-Tariff-Assistant`.
