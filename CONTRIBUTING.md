# Contribution guidelines
This repository is strictly used to populate Energy Manager with a list of easily imported Electricity Plans from the Australian market.  It is important that the correct format is followed if you wish to contribute.

Most plans in this catalogue are converted each week from the Energy Tariff Assistant library (Energy Made Easy
data), so search the [plan browser](https://ha-energymanager.github.io/energy-manager-tariffs/) first. Submit a plan
when it isn't there, or when you've tuned its battery settings in a way others would want.

## The easy way: submit a plan with the form
1) Create the plan in Energy Manager and press **Export**. The file is saved in `/config/www/energy-manager/tariffs/export`.
2) Open a new issue and choose **Plan submission**. Fill in the retailer, plan name, state, network and the date
   the rates start, and paste the whole exported file.
3) A workflow builds the plan file and its `index.json` entry from your answers (you don't need to edit `x`,
   `202x-xx-xx` or the `name`), runs the checks below, and opens a pull request. If a check fails it comments on
   your issue with what to fix: edit the issue and it runs again.

The repository setting *Allow GitHub Actions to create and approve pull requests* must be on for the workflow to
open the pull request.

## What every plan is checked for
Every pull request and push that touches `tariffs/` runs `scripts/check_catalogue.py`:

- The file is Energy Manager's format (`energy_manager_custom_tariff`, version 1) with exactly its 87 settings, each
  the right type and within Energy Manager's ranges (rates $0 to $1 per kWh including GST, kWh 0 to 100, battery
  0 to 100 %, supply $0 to $10 a day), times as `HH:MM:SS`.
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

Run the same checks yourself with `python3 scripts/check_catalogue.py --eta-repo ../energy-tariff-assistant`.
Changing the scripts? `ruff check .` and `python3 -m pytest -q` run on every pull request too.

## The manual way
### Step 1: Export your plan
1) Create your plan in Energy Manager and then select **export**.
2) Copy the contents of the created json file in /config/www/energy-manager/tariffs/export.
### Step 2: Update index.json
1) Add the following block to the index.json file:
```bash
    {
      "label": "{provider} - {plan} - {state} - {dnsp} - {start_date}",
      "file": "{provider}-{plan}-{state}-{dnsp}-{start_date_short}.json",
      "provider": "{provider}",
      "plan": "{plan}",
      "state": "{state}",
      "dnsp": "{dnsp}",
      "effective_from": "{start_date}",
      "source_checked": "{date_now}"
    },
```

Note, follow the format of existing plan details if you are unsure what to add.

### Step 3: Create a new json file specifically for the electricity plan
1) Create a new file named according to the following pattern:  {provider}-{plan}-{state}-{dnsp}-{start_date_short}.json
2) Paste the content from Step 1 above, making sure that it matches the below format exactly: (note, export date will need to be removed, plus some others added. Replace all "x" with the real values.)
```bash
{
  "format": "energy_manager_custom_tariff",
  "version": 1,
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
    "input_boolean.other_export_3_limit": x
  }
}
```
### Step 4: Open a pull request
The checks above run on it. The plan will be reviewed and accepted once they pass.
