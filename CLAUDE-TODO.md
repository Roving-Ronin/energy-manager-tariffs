# CLAUDE-TODO.md: UTA to Energy Manager plan conversion

Planned and waiting work. Add a dated status line as items move; remove an item once it's done.

## Status
- 2026-12-24: `max_export_rate` in every index entry (EM developer's request); optional GitHub App token for the
  import (no held PR workflows). Catalogue **1,688** (1,679 converted, 9 hand-made; 983 left out by the filters) with
  the library as of 16afb706.
- 2026-12-24: upstream PR #26 (from `main-v2-automated`) updated: merged upstream's `main-v2` (OVO Free 4 ×2: UTA's versions
  with his 24 kWh fair-use limit and excess 0 from `em_overrides.json`, identical to his files; the excess 0 is
  right: the limit is fair use, not billing); `catalogue_filters.json` leaves out the 943 plans with a limitation; the import
  goes through the `import/uta` PR (branch protection). Catalogue **1,628** (1,619 converted, 9 hand-made).
- 2026-12-04: prototype `uta_to_em.py` runs over the whole library. Residential plans without a controlled load:
  **1,586** (2,889 controlled-load plans skipped). Faithful **673**, converted with a real loss **760**, unsupported
  **153**. All 1,433 converted files pass EM's 24-hour check; labels unique; CovaU Solar Max (Essential) matches
  the hand-made file.
- Losses: weekends differ 319, seasonal windows 254, stepped feed-in without a cap 181, import block tiers ~135,
  rate after a free-period cap 85.
- 2026-12-04: `build_em_catalogue.py` writes EM's `index.json` and the plan browser (`site/`); preview checked
  with no console errors. Plan browser has the postcode lookup (UTA's postcode table and `excluded_postcodes`).
- 2026-12-04: built in the fork Roving-Ronin/energy-manager-tariffs (`scripts/`, `site/`), branch
  `plan-library-browser` (fork PR #2, merged 2026-12-04; the fork's Pages site is on), with
  `.github/workflows/pages.yaml` to publish the browser. `tariffs/` unchanged. Stage 1 follows on branch
  `plan-library-catalogue-only` (fork PR #3). **Goal: a PR to ha-energymanager/energy-manager-tariffs.**
- 2026-12-04 (Justin): **stage 1** = the browser over the existing `tariffs/` only (17 plans: NSW 8, QLD 8,
  TAS 1; all pass EM's 24-hour check), to confirm it works. Conversion is behind `--convert` and not used by the
  workflow. **Stage 2** = the automation that converts UTA's plans into `tariffs/` and `index.json`.
- 2026-12-04: branch `plan-checks-and-submissions` (after PR #7, CovaU): `check_catalogue.py` + `check-plans.yaml`,
  the **Plan submission** issue form + `plan-submission.yaml`, AER retailer names for new and converted plans,
  existing plan details aligned to their labels (Solstice Circle date and name fixed). Catalogue: 17 plans, all
  checks pass. Converted (with AER names): **1,424** converted (all pass the checks, 5 warnings), **162**
  unsupported: >3 export windows 75, Horizon Power 74, Ezi Power not on the AER list 5, cap over 100 kWh/day 5,
  Western Power 3.
- 2026-12-15: branch `uta-ready`: `source_library.json` (library name, repository, branch, read by the workflows,
  browser and import report) and `engine_root()` (any `custom_components/*/engine`), so UTA's planned rename to
  Roving-Ronin/Utility-Tariff-Assistant needs one edit. Checked against a copy with the integration folder renamed.
  Removed committed `__pycache__`, added `.gitignore`. 40 tests.
- 2026-12-23: branch `sync-upstream`: upstream's `main-v2` merged in (state folders, `other_free_excess_tariff`,
  his `validate_tariffs.py`, 13 Energex plans). Tooling writes and checks `tariffs/<STATE>/`; the free window's
  after-cap rate is converted; plan ID moved into the plan name (605 same-name offers). Catalogue **2,376**: 2,356
  from UTA + 20 hand-made (ACT 105, NSW 866, QLD 244, SA 204, TAS 21, VIC 936 files). Both validators: 0 errors.
  CovaU Solar Max matches. 71 tests.
- 2026-12-23: branch `limitations` (the EM developer's suggestions): unpaid-after-allowance feed-ins are `tiered`
  with excess 0 (12 plans; 1 hand-made `fixed` left), and 943 plans carry `limitations` in the index. 84 tests.
  Still open from his list: allowances shared across periods (none in today's catalogue; EM has no field for one).
- 2026-12-23: branch `import-direct`: the import publishes to `main-v2` when the import's checks, `validate_tariffs.py`
  and the tests pass; a failed check goes to the `import/uta` review PR and fails the run. Rehearsed locally: nothing
  new, a week's changes, a failing validator, an import check error. `pytest.ini` keeps pytest out of `uta/`.
- 2026-12-23: branch `plan-types`: the EM developer's Energex plans compared: 11 replaced by UTA's (9 identical,
  OVO Free 4 x2 without his estimated cap), Diamond x2 kept; 2,365 plans, 9 hand-made. Plan Type filter from the
  index's `plan_types` (UTA engine 0.6.0). 100 tests.
- 2026-12-23: branch `excluded-postcodes`: index entries carry `excluded_postcodes` (557 plans, 16,583 postcodes;
  index 1,119 → 1,399 KB, 74 → 80 KB gzipped), written by the import, checked, read by the browser. 90 tests.
- 2026-12-23: branch `postcode-table`: `postcodes.json` (2,221 postcodes, EM network names) written by the import
  from UTA's table, checked by `check_catalogue.py`, read by the browser (works without a UTA checkout). 81 tests.
- 2026-12-18: branch `uta-names` (after `uta-pr-checks`): this repo's ETA names are UTA (`uta_to_em.py`,
  `import_uta.py`, `import-uta.yaml`, `--uta-repo` with `--eta-repo` kept, site fields `uta_*`); index marker
  `"source": "uta"` (2,366 entries migrated; `"eta"` still recognised). Removed a committed `_build/site`.
- 2026-12-18: branch `uta-pr-checks`: the import and submission workflows start all four checks (Plan checks,
  Tests, Security, Plan browser) on their PR branch, so nothing waits for approval; Plan browser publishes only from
  `main-v2`; import branch and workflow renamed `import/uta`, **Import UTA plans**.
- 2026-12-18: ETA renamed Utility Tariff Assistant (Roving-Ronin/Utility-Tariff-Assistant, folder
  `utility_tariff_assistant`); `source_library.json`, README and CONTRIBUTING updated on `uta-ready`. Plans and the
  brand list didn't move.
- 2026-12-15: branch `v2` from upstream `main-v2` (#11 closed by Justin; #10 superseded): v2 converter, checks, submissions,
  browser and import; UTA's new `plans/AU/Electricity/` paths; import refuses a drop of over 20%;
  `em_rules.json`. Catalogue: **2,373** plans (2,366 from UTA, 7 hand-made), 0 errors, 33 warnings. Feed-in
  slots: 2,338 none, 189 tiered, 12 fixed; no battery export ($0.30 rule). 39 tests.
- **Default branch:** scheduled (`import-uta.yaml`) and issue-triggered (`plan-submission.yaml`) workflows only run
  from the repo's default branch. Upstream's default is `main` (v1), so they won't fire for `main-v2` until the
  default changes, or the workflow files are also on `main` (they target `main-v2` explicitly).
- **Ask the EM developer:** does EM keep exporting from the battery in a `tiered` slot once the allowance is used?
  (Moot while no converted plan has battery export.)
- 2026-12-05: branch `uta-to-tariffs` (after `uta-import`, PR #10): `import_uta.py` + `import-uta.yaml`, UTA plans
  in `tariffs/`: **2,342** plans (2,335 from UTA, 7 hand-made), 0 errors, 31 warnings. 10 hand-made plans replaced,
  2 held, 5 not in UTA. Left out: 78 ended, 232 unsupported (135 four feed-in windows, 77 WA, 15 yearly caps,
  5 Ezi Power). Browser reads UTA details back by plan ID.
- 2026-12-05: branch `uta-import`: labels without repeats (`tidy_plan`), file names with the plan ID. UTA after
  the GloBird feed-in fix (UTA #150) and this week's imports: **2,414** converted (all pass the checks, 31
  warnings), **234** unsupported. The count includes ended UTA plans: leaving those out is the next step.
- 2026-12-04: branch `repo-workflows` (on `plan-checks-and-submissions`): Tests (Ruff + 22 pytest tests),
  Security (zizmor, actionlint, CodeQL), issue-form `config.yml`, PR template. Lint fixes in `uta_to_em.py` only
  reflowed code: the converted catalogue is byte-identical.
- Unsupported (before the AER names and cap guard): more than 3 export windows 76, WA networks (Horizon Power 74, Western Power 3) 77.

## To confirm with the EM developer
- **Does the export cap stop solar exports too, or only battery exports?** The battery-export-window rule assumes
  it costs little either way because those windows are evenings. If it stops solar too, midday capped windows
  that still pay after the cap must stay uncapped (current rule already does that).
- **Free-period cap:** does EM stop force-importing once `other_free_kwh` is used? (The rate after it is
  `other_free_excess_tariff` since 2026-12-23.)
- **Is `export_N_kwh` ignored when `export_N_limit` is off?** The converter writes 0 there to be safe.
- **Weekend and seasonal plans:** proposed as plan-file v3 with `days`/`months` on each period (2026-12-24); see
  Planned → v3.
- **Catalogue size:** about 500-650 residential plans per network in NSW and QLD land in one dropdown. Is that
  workable in EM, or should the index be split (by retailer) or trimmed (current plans only)?
- **Grid-charge spread ($0.15) and battery-export minimum ($0.12):** sensible defaults, or does EM's server already
  apply its own thresholds so these should be set more permissively?

## Planned

### v3: rates by weekday and month (branch `main-v3`)
Upstream has a `main-v3` branch for plan-file v3 (created 2026-12-24). The fork's v3 work goes on a branch
made from upstream's `main-v3` once it exists, as `main-v2` was. `main-v2` (v2, EM 2.2) keeps running unchanged
until EM moves over. Proposal sent to the EM developer: `EM-day-and-season-periods-proposal.md` (2026-12-24).
- **Format (developer to agree):**
  - periods carried in the file (`import_periods`, `export_periods`), each with optional `days` (`mon`…`sun`) and
    `months` (1–12);
  - em_plan matches each projection step by minute, weekday and month;
  - daily allowances reset at each midnight in the 72-hour projection;
  - v2 files keep working.
  Open decisions are listed in the proposal, §7.
- **The data is already in the library** (checked 2026-12-24 across all UTA electricity plans):
  - windows' `days` is `all` (12,952), `weekdays` (8,730) or `weekends` (846), which map to no field,
    `[mon…fri]` or `[sat, sun]`;
  - 2,812 plans have a `seasons` table, name → months (e.g. `nov_mar: [11, 12, 1, 2, 3]`), and windows list
    season names, so `months` is the union of their months;
  - 451 feed-in windows are seasonal, so `months` goes on export periods too;
  - holidays: every plan says `treat_as: none`, so there's nothing to convert; holidays are a later step and
    need another source.
- **Converter (`uta_to_em.py`):**
  - lay out each day type (weekday, Saturday, Sunday) in each season with the engine, instead of one Wednesday
    in `--month`;
  - write each run as a period with its `days`/`months`;
  - expand the catch-all (`default`) period into explicit windows for every day and season;
  - merge identical runs across day types and seasons to keep the period count down;
  - drop the `weekend_rates` and `seasonal_rates` limitations for v3 files;
  - no 3/3/3/1/1 window limits, so recheck the 122 plans refused for more than 3 export windows.
- **Checks:** `check_catalogue.py` and `catalogue_rules.json` check v3, with 24-hour coverage for every
  weekday × month and no overlaps, and an error message that names the day or month. Upstream's validator gets
  his own v3 rules. Add tests: Origin Weekend Shift (ORI1221934MRE1: 33.22c weekdays, 16.61c weekends), a
  seasonal plan, a wrapping window across a day change, and a gap on Sundays only.
- **Import, index and browser:**
  - `import_uta.py` writes v3 on `main-v3`;
  - the index carries a per-entry `version` or a separate v3 index (developer's choice);
  - the browser shows a timeline per day type and season, and the plan page says which days and months each
    rate applies to.
- **Workflows:** `import-uta.yaml`, `pages.yaml`, `check-plans.yaml` and the submission form gain `main-v3`
  without breaking `main-v2`. One import that writes both catalogues, or one run per branch: decide when the
  format is agreed.
- **Filters:** `main-v3`'s copy of `scripts/catalogue_filters.json` sets `weekend_rates` and `seasonal_rates` to
  false (they're what v3 holds), and the others as v3 allows; `main-v2` keeps them all true.
- **Later:** shared allowances (`allowance_group`, proposal §3.4) and public holidays (§3.5).
- **Developer's note to check:** `excessTariff: -1` shows in em_plan for non-tiered export periods; make sure
  it can't be read as a real −$1/kWh (proposal §4.5).

- **UTA data: a few plans are in the library twice** (an older file name without the plan ID and a newer one with
  it, e.g. Red Energy Living Energy Saver RED552169MRE20). Both ended, so nothing is imported twice; clean up in UTA.
- **Upstream PR** to ha-energymanager/energy-manager-tariffs (Justin to approve when): from the fork's `main` once
  stage 1 is merged and checked on https://roving-ronin.github.io/energy-manager-tariffs/. The PR adds `scripts/`,
  `site/`, the workflow, `CLAUDE*.md` and a README section; `tariffs/` unchanged. The description should say what
  the EM developer must do: Settings → Pages → Source: GitHub Actions, then run the Plan browser workflow once; and
  link the fork's site as the preview.
- **After it's upstream:** link the browser from EM's tariff import help.
- **Current plans only:** skip plans with `effective_to` in the past and plans superseded by a newer version
  (same `plan_id` + dnsp + `feed_in_option`); keep the newest.
- **Tests:** pytest with a few fixture plans: flat, TOU, TOU + free capped, stepped feed-in, premium evening
  window, weekend-different, seasonal, 4-window export (unsupported). Check the 24-hour rule in every test.
- **Check the 2 held hand-made plans against CovaU's fact sheets** (`handmade_plans.json` `keep` with `hide`):
  CovaU Basics TOU (Essential) feed-in $0 vs UTA 5.5c; CovaU Basics (Energex) rates match AGL Smart Saver to the
  cent (copied?). If UTA is right, move them to `replace`.
- **Ask the EM developer: is a dropdown of 300+ plans per network workable?** (Essential 340, Endeavour 306,
  Ausgrid 270.) If not, narrow `import_uta.py` (e.g. free window, premium feed-in window, grid-charging value).
- **UTA data: daily feed-in caps that are yearly figures** (15 plans unsupported: 5 VIC CovaU SolarMax at 10,950 =
  30 × 365, 10 at 3,650 = 10 × 365). Fix in UTA's importer (CDR `P1Y` volumes); they convert once ≤100.
- **Plan page: show the Energy Manager choices kept from a hand-made plan** (`em_overrides.json` `why`).
- **Ezi Power** isn't on the AER's CDR brand list (5 plans unsupported): find its AER name, or add an alias.
- **Repo setting** (fork and upstream): *Allow GitHub Actions to create and approve pull requests*, for the
  submission workflow.
- **Hand-made CovaU SolarMax: `export_2_battery_limit` is 0**, the converter writes 100 (export 2 has battery export
  off, so the floor has no effect). Matches the rule; noted so the comparison isn't surprising.
- **Plan browser: compare plans** (pick 2-3 and see their timelines and rates side by side).
- **EM's postcode input (developer, 2026-12-23):** he's adding `input_text.postcode` (4 digits, `^\d{4}$`). The index's
  `excluded_postcodes` is ready (557 plans). Still his call: suggesting the postcode from `zone.home` (ABS
  boundaries, CC BY 4.0) and the distributor from `postcodes.json`.
- **Plan browser: download** works on GitHub Pages; the claude.ai preview blocks downloads, so it can't be tested
  there.
- **Catalogue workflow:** when the generated `tariffs/` is wanted, regenerate on plan changes in UTA (or weekly)
  and open a PR with the changed files and a summary of the report. PR, not a push to main. (The browser already
  rebuilds daily from UTA's `main`.)
- **Hand-made plans:** keep the 17 hand-made files when the generated catalogue lands (prefer hand-made where both
  exist?), or replace them. Justin to decide.
- **Report the loss in EM:** EM files have no notes field. Consider a `notes` key in the index (EM's `Validate`
  ignores extra index keys) so users can see "weekday schedule used" etc.

## Decided
Decisions and their reasons are in `CLAUDE.md` (Decisions). Record new ones there, not here.
