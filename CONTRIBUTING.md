# Contribution guidelines — tariff formats v2 and v3
This repository is strictly used to populate Energy Manager with a list of easily imported Electricity Plans from the Australian market.  It is important that the correct format is followed if you wish to contribute.

Most plans in this catalogue are converted each week from the Utility Tariff Assistant library (Energy Made Easy
data), so search the [plan browser](https://ha-energymanager.github.io/energy-manager-tariffs/) first. Submit a plan
when it isn't there, or when you've tuned its battery settings in a way others would want.

## The easy way: submit a plan with the form
1) Create the plan in Energy Manager 2.2 or later and press **Export**. The file is saved in `/config/www/energy-manager/tariffs/export`.
2) Open a new issue and choose **Plan submission**. Fill in the retailer, plan name, state, network and the date
   the rates start, and paste the whole exported file.
3) A workflow builds the plan file and its `index.json` entry from your answers (you don't need to edit `x`,
   `202x-xx-xx` or the `name`), runs the checks below, and opens a pull request. If a check fails it comments on
   your issue with what to fix: edit the issue and it runs again.

The repository setting *Allow GitHub Actions to create and approve pull requests* must be on for the workflow to
open the pull request.

## What every plan is checked for
Every pull request and push that touches `tariffs/` runs `scripts/check_catalogue.py`:

- A version 2 file is Energy Manager's format (`energy_manager_custom_tariff`, version 2) with exactly its 97 settings, each
  the right type and within Energy Manager's ranges (rates $0 to $1 per kWh including GST, kWh 0 to 100, battery
  0 to 100 %, supply $0 to $10 a day), times as `HH:MM:SS`.
- Feed-in limits follow the v2 rules below: `fixed` has the limit switch on and a cap, `tiered` has it off with an
  allowance above 0 and an excess rate, and the limit type and reset are one of the allowed values.
- The enabled import windows cover all 24 hours with no overlap, and so do the enabled feed-in windows (Energy
  Manager's own check).
- No template fillers are left: `x`, `202x-…`, `xx:xx:xx`, `{provider}` and so on. Dates are real dates.
- `name` matches the `index.json` label (not "Refresh tariff catalogue" or another menu entry), and the index entry's
  retailer, plan, state, network and dates match the file's.
- The state and network are Energy Manager's (e.g. `Essential Energy`, `Endeavour`, `Ausnet`) and the network
  serves that state.
- The retailer is spelt as on the AER's list (Energy Made Easy), e.g. `GloBird Energy`, `OVO Energy`. Plans already
  in the catalogue under older spellings are allowed until they expire.
- The file name follows `{Retailer}-{Plan}-{State}-{Network}-{YYYYMMDD}.json` (letters and digits only in each part),
  and labels and file names are unique.

Run the same checks yourself with `python3 scripts/check_catalogue.py --uta-repo ../Utility-Tariff-Assistant`.
Changing the scripts? `ruff check .` and `python3 -m pytest -q` run on every pull request too.

## The manual way

## Requirements

Use Energy Manager 2.2 or later and submit contributions to `main-v2`, where `tariffs/index.json` and every tariff file have numeric `"version": 2`. The legacy `main` branch remains unchanged for Energy Manager 2.1.x; do not submit v2 definitions there.

`main-v3` holds plan file version 3 (see [Plan file v3](#plan-file-v3)). The weekly import fills it from the Utility Tariff Assistant library; its hand-made plans stay version 2, which version 3 still reads. There, `tariffs/index.json` has `"version": 3` and every entry carries its file's version: `"version": 2` for a hand-made plan, `"version": 3` for a converted one.
### Step 1: Export your plan
1) Create your plan in Energy Manager and then select **Export**.
2) Copy the contents of the exported JSON file in `/config/www/energy-manager/tariffs/export/`.
### Step 2: Update index.json
1) Add the following block to the `plans` array in `tariffs/index.json`:
```json
    {
      "label": "{provider} - {plan} - {state} - {dnsp} - {start_date}",
      "file": "{state}/{provider}-{plan}-{state}-{dnsp}-{start_date_short}.json",
      "provider": "{provider}",
      "plan": "{plan}",
      "state": "{state}",
      "dnsp": "{dnsp}",
      "effective_from": "{start_date}",
      "source_checked": "{date_now}",
      "max_export_rate": {best_feed_in}
    }
```

On `main-v3`, add `"version": 2` (the export's version) to the entry.

`max_export_rate` is the best feed-in rate the plan pays, in $/kWh: the highest rate of an enabled export slot (or the rate after a tiered allowance, if that's higher), 0 when none pays. The checks compare it with the plan file.

Note, follow the format of existing plan details if you are unsure what to add.

Optional: `"limitations": ["weekend_rates", "demand_charge"]` lists what Energy Manager can't hold exactly in the plan (`weekend_rates`, `seasonal_rates`, `block_tiers`, `demand_charge`, `shared_feed_in_cap`, `free_cap_rate_unknown`). Leave it out when there's nothing. On `main-v2` the weekly import leaves out converted plans with any limitation; on `main-v3`, which holds weekend and seasonal rates, only plans with block rates, demand charges or an unknown rate after a free allowance (`scripts/catalogue_filters.json`). Hand-made plans are never filtered.

Optional: `"excluded_postcodes": ["2580", "2581"]` lists postcodes on the plan's network where it isn't sold (sorted, 4-digit strings). Leave it out when the plan is sold across the whole network. Energy Manager hides the plan when its postcode setting (`input_text.postcode`) is one of them.

### Step 3: Create a new json file specifically for the electricity plan
1) Create a new file in `tariffs/{state}/` named according to the following pattern: `{provider}-{plan}-{state}-{dnsp}-{start_date_short}.json`. Use one uppercase state folder (`ACT`, `NSW`, `QLD`, `SA`, `TAS`, or `VIC`) matching the plan\u0027s `state` field. The index `file` value is the relative path from `tariffs/`, including the state folder, with no leading slash. Do not add flat plan files.
2) Paste the content from Step 1 above, making sure that it matches the below format exactly: (replace all placeholders with real values; remove any export-only metadata).
```json
{
  "format": "energy_manager_custom_tariff",
  "version": 2,
  "name": "{provider} - {plan} - {state} - {dnsp} - {start_date}",
  "provider": "{provider}",
  "plan": "{plan}",
  "state": "{state}",
  "dnsp": "{dnsp}",
  "effective_from": "{start_date}",
  "source_checked": "{date_now}",
  "entities": {
    "input_number.other_peak_tariff": x,
    "input_number.other_offpeak_tariff": x,
    "input_number.other_offpeak_1_battery_restrict_under": x,
    "input_number.other_offpeak_2_battery_restrict_under": x,
    "input_number.other_offpeak_3_battery_restrict_under": x,
    "input_number.other_shoulder_tariff": x,
    "input_number.other_shoulder_1_battery_restrict_under": x,
    "input_number.other_shoulder_2_battery_restrict_under": x,
    "input_number.other_shoulder_3_battery_restrict_under": x,
    "input_number.other_additional_tariff": x,
    "input_number.other_export_1_tariff": x,
    "input_number.other_export_2_tariff": x,
    "input_number.other_export_3_tariff": x,
    "input_number.other_export_1_kwh": x,
    "input_number.other_export_2_kwh": x,
    "input_number.other_export_3_kwh": x,
    "input_number.other_export_1_battery_limit": x,
    "input_number.other_export_2_battery_limit": x,
    "input_number.other_export_3_battery_limit": x,
    "input_number.other_free_kwh": x,
    "input_number.other_free_excess_tariff": 0,
    "input_number.other_free_1_battery_restrict_under": x,
    "input_number.electricity_provider_daily_charge": x,
    "input_datetime.other_peak_1_start": "xx:xx:xx",
    "input_datetime.other_peak_1_end": "xx:xx:xx",
    "input_datetime.other_peak_2_start": "xx:xx:xx",
    "input_datetime.other_peak_2_end": "xx:xx:xx",
    "input_datetime.other_peak_3_start": "xx:xx:xx",
    "input_datetime.other_peak_3_end": "xx:xx:xx",
    "input_datetime.other_offpeak_1_start": "xx:xx:xx",
    "input_datetime.other_offpeak_1_end": "xx:xx:xx",
    "input_datetime.other_offpeak_2_start": "xx:xx:xx",
    "input_datetime.other_offpeak_2_end": "xx:xx:xx",
    "input_datetime.other_offpeak_3_start": "xx:xx:xx",
    "input_datetime.other_offpeak_3_end": "xx:xx:xx",
    "input_datetime.other_shoulder_1_start": "xx:xx:xx",
    "input_datetime.other_shoulder_1_end": "xx:xx:xx",
    "input_datetime.other_shoulder_2_start": "xx:xx:xx",
    "input_datetime.other_shoulder_2_end": "xx:xx:xx",
    "input_datetime.other_shoulder_3_start": "xx:xx:xx",
    "input_datetime.other_shoulder_3_end": "xx:xx:xx",
    "input_datetime.other_additional_1_start": "xx:xx:xx",
    "input_datetime.other_additional_1_end": "xx:xx:xx",
    "input_datetime.other_free_1_start": "xx:xx:xx",
    "input_datetime.other_free_1_end": "xx:xx:xx",
    "input_datetime.other_export_1_start": "xx:xx:xx",
    "input_datetime.other_export_1_end": "xx:xx:xx",
    "input_datetime.other_export_2_start": "xx:xx:xx",
    "input_datetime.other_export_2_end": "xx:xx:xx",
    "input_datetime.other_export_3_start": "xx:xx:xx",
    "input_datetime.other_export_3_end": "xx:xx:xx",
    "input_boolean.other_peak_1": x,
    "input_boolean.other_peak_2": x,
    "input_boolean.other_peak_3": x,
    "input_boolean.other_offpeak_1": x,
    "input_boolean.other_offpeak_2": x,
    "input_boolean.other_offpeak_3": x,
    "input_boolean.other_offpeak_bat_1": x,
    "input_boolean.other_offpeak_bat_2": x,
    "input_boolean.other_offpeak_bat_3": x,
    "input_boolean.other_offpeak_1_restrict": x,
    "input_boolean.other_offpeak_2_restrict": x,
    "input_boolean.other_offpeak_3_restrict": x,
    "input_boolean.other_shoulder_1": x,
    "input_boolean.other_shoulder_2": x,
    "input_boolean.other_shoulder_3": x,
    "input_boolean.other_shoulder_bat_1": x,
    "input_boolean.other_shoulder_bat_2": x,
    "input_boolean.other_shoulder_bat_3": x,
    "input_boolean.other_shoulder_1_restrict": x,
    "input_boolean.other_shoulder_2_restrict": x,
    "input_boolean.other_shoulder_3_restrict": x,
    "input_boolean.other_additional_1": x,
    "input_boolean.other_additional_bat_1": x,
    "input_boolean.other_free_1": x,
    "input_boolean.other_free_bat_1": x,
    "input_boolean.other_free_1_restrict": x,
    "input_boolean.other_free_force_import": x,
    "input_boolean.other_free_import_limit": x,
    "input_boolean.other_export_1": x,
    "input_boolean.other_export_2": x,
    "input_boolean.other_export_3": x,
    "input_boolean.other_export_1_export": x,
    "input_boolean.other_export_2_export": x,
    "input_boolean.other_export_3_export": x,
    "input_boolean.other_export_1_limit": x,
    "input_boolean.other_export_2_limit": x,
    "input_boolean.other_export_3_limit": x,
    "input_select.other_export_1_limit_type": "none",
    "input_number.other_export_1_excess_tariff": 0,
    "input_select.other_export_1_limit_reset": "local_day",
    "input_select.other_export_2_limit_type": "none",
    "input_number.other_export_2_excess_tariff": 0,
    "input_select.other_export_2_limit_reset": "local_day",
    "input_select.other_export_3_limit_type": "none",
    "input_number.other_export_3_excess_tariff": 0,
    "input_select.other_export_3_limit_reset": "local_day"
  }
}
```

### Free import allowances

When `input_boolean.other_free_import_limit` is `true`, set `input_number.other_free_kwh` to the daily free import allowance and `input_number.other_free_excess_tariff` to the published import rate for usage beyond that allowance during the free import window. Every v2 tariff file must include `input_number.other_free_excess_tariff` as a JSON number in AUD/kWh from 0 to 1 inclusive. For capped plans, zero is valid only when excess usage is genuinely free. Do not use the normal off-peak rate unless the retailer specifies it as the excess rate. If the allowance is disabled, set the excess rate to 0; it is ignored.

### Export restrictions (new in v2)

All three export periods require the following fields, even when a period is disabled. Replace `N` with 1, 2 or 3.

| Entity | Allowed values / meaning |
| --- | --- |
| `input_select.other_export_N_limit_type` | `none`, `fixed`, or `tiered` |
| `input_boolean.other_export_N_limit` | `true` for fixed caps only; otherwise `false` |
| `input_number.other_export_N_kwh` | Fixed export cap or primary-rate allowance in kWh; use 0 when unrestricted |
| `input_number.other_export_N_tariff` | Primary feed-in rate in AUD/kWh |
| `input_number.other_export_N_excess_tariff` | Feed-in rate after the tier allowance is exhausted, in AUD/kWh; zero is valid |
| `input_select.other_export_N_limit_reset` | `local_day` (Per Day) or `billing_period_daily_average` (Per Day (Monthly Average)) |
| `input_boolean.other_export_N_export` | Whether battery export is permitted; independent of the tariff restriction type |

- **None:** No export allowance or fixed cap. Use `false` for the legacy limit switch, 0 for the allowance and excess rate, and `local_day` for the reset.
- **Fixed:** Use `true` for the legacy limit switch and enter the fixed cap in kWh. The existing fixed-cap behaviour is retained.
- **Tiered:** Use `false` for the legacy limit switch and enter the positive primary-rate allowance in kWh and the excess rate. All grid export during the configured period counts towards the allowance, including solar export. Exhaustion changes the applicable tariff, not the physical export cap.

For example, an illustrative tariff paying 15 cents/kWh for the first 30 kWh per day in export period 1, and 5 cents/kWh thereafter, uses:

```json
{
  "input_select.other_export_1_limit_type": "tiered",
  "input_boolean.other_export_1_limit": false,
  "input_number.other_export_1_kwh": 30,
  "input_number.other_export_1_tariff": 0.15,
  "input_number.other_export_1_excess_tariff": 0.05,
  "input_select.other_export_1_limit_reset": "local_day"
}
```

This is an excerpt of the required `entities` object, not a complete tariff file.

Daily allowances reset at local midnight. For the monthly-average method, the configured kWh value is a daily average: the billing-cycle allowance is that value multiplied by the actual number of days in the billing cycle, not a hard daily cap.  Use the machine-readable reset identifiers shown above, not the Home Assistant display labels.

### Plan file v3

`main-v3` only. A version 3 file has these top-level keys, and no others: `format` (`energy_manager_custom_tariff`), `version` (3), `name`, `provider`, `plan`, `state`, `dnsp`, `effective_from`, `source_checked` (as version 2), `supply_charge` (AUD a day, 0 to 10), `import_periods`, `export_periods` and `settings` (`{"free_force_import": true}` or `false`).

Every **import period** has:

| Field | Meaning |
| --- | --- |
| `id` | Unique in the file, e.g. `peak_1` |
| `type` | `peak`, `shoulder`, `offpeak`, `additional` or `free` (a label: the tariff is what's priced) |
| `start`, `end` | `HH:MM:SS`. Equal means all day; an end before the start runs past midnight |
| `tariff` | AUD/kWh including GST, 0 to 1; 0 for a free period |
| `allow_battery_charging` | Whether the battery may charge from the grid in this period |
| `restrict_battery_discharge`, `battery_restrict_under_pct` | Hold the battery back while under this charge (%) |
| `import_limit_kwh`, `excess_tariff` | Free periods only: the daily allowance (`null` for none, else above 0 to 100) and the rate once it's used (0 to 1) |

Every **feed-in period** has `id`, `start`, `end`, `tariff` (0 to 1), `allow_battery_export`, `battery_limit_pct` (the battery floor for export, %), `limit_type` (`none`, `fixed` or `tiered`), `limit_kwh` (0 to 100; above 0 when tiered), `excess_tariff` (−1 to 1) and `limit_reset` (`local_day` or `billing_period_daily_average`), with the same meanings as version 2's export restrictions above.

Any period may also have:

- `days`: the days it applies, from `mon`, `tue`, `wed`, `thu`, `fri`, `sat`, `sun`, each once. Leave it out for every day; an empty list is an error.
- `months`: the months it applies, 1 to 12, each once. Leave it out for all year; an empty list is an error.
- `allowance_group`: a name shared by periods with one daily allowance between them (for example a feed-in window either side of midnight). They must have the same allowance and rate after it.

**The 24-hour rule:** for every day of the week in every month, the import periods that apply must cover all 24 hours once, with no gaps or overlaps, and so must the feed-in periods. A period that runs past midnight belongs to the day it starts on, so its part after midnight counts on the next day. The checks name the day or month that fails, e.g. "no import period on sun at 00:00-07:00".

The [README](README.md#plan-file-v3) has a complete example. Version 3 plans come from the weekly import; plans submitted by hand are version 2 exports.

### Step 4: Validate and submit

- Check the rates, supply charge, effective date and distributor against the retailer's published plan information. Include a link to the source in the pull request.
- Use numbers for numeric entities (AUD/kWh for energy rates, AUD/day for supply charge, kWh for allowances), JSON booleans for switches, and strings for selectors and times (`HH:MM:SS`).
- Retain every required entity key, including disabled periods. Do not add unrecognised entity keys.
- Ensure enabled import and export periods each cover the full day without overlaps. Run Energy Manager's tariff validator before exporting.
- Ensure the catalogue entry's filename, label and metadata agree with the plan file. Use unique relative file paths and labels.
- Validate both files as JSON and submit a pull request targeting `main-v2` (`main-v3` takes version 2 plans too, with `"version": 2` in the index entry).

The plan will be reviewed before acceptance.
