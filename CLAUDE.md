# CLAUDE.md: UTA to Energy Manager plan conversion

Guidance for Claude Code when working on `scripts/uta_to_em.py` and the plan browser in
ha-energymanager/energy-manager-tariffs. Work is done in the fork Roving-Ronin/energy-manager-tariffs and sent
upstream as a PR, so nothing may depend on being in the fork: the same files must work in both repos. This file
holds the conversion rules and the facts they rest on. Planned and open work is in `CLAUDE-TODO.md`. Read both at
the start of a session.

## What it does

`uta_to_em.py` converts Utility Tariff Assistant (UTA, formerly Energy Tariff Assistant "ETA") library plans (`"format": "ha_tariff_plan"`, v1) into
Energy Manager (EM) custom tariff files (`"format": "energy_manager_custom_tariff"`) for the energy-manager-tariffs
catalogue (`tariffs/<STATE>/*.json` + `tariffs/index.json`): **v2** on `main-v2` (`convert`), **v3** on `main-v3`
(`convert_v3`); `catalogue_filters.json` `plan_file_version` says which a branch writes (`convert_any`).

**v2 (EM 2.2+, from 2026-12-15).** Upstream keeps two catalogues: `main` (v1, EM 2.1.x, frozen: the 17 hand-made
plans) and `main-v2` (v2, EM 2.2+). All of this work targets `main-v2`; the fork's branch `v2` was built from
upstream's `main-v2`. v2 adds three settings per feed-in slot N: `input_select.other_export_N_limit_type`
(`none` / `fixed` / `tiered`), `input_number.other_export_N_excess_tariff` and
`input_select.other_export_N_limit_reset` (`local_day` / `billing_period_daily_average`). Source: upstream
`CONTRIBUTING.md` on `main-v2` (EM developer, 2026-12-15). UTA's plans are under `plans/AU/Electricity/<state>/`
since 2026-12 (Gas and Water beside it).

**v3 (branch `main-v3`, from 2026-12-26).** Plan file v3 carries `import_periods` and `export_periods`, each period
with optional `days` (`mon`…`sun`) and `months` (1–12), as agreed with the EM developer (the proposal
`_out/EM-day-and-season-periods-proposal.md`, "agreed as proposed", Justin, 2026-12-26). It holds weekday/weekend and
seasonal rates exactly, and has no 3/3/3/1/1 window limits. Work on it is on the patch branch
`main-v3-period-arrays`, made from `main-v3` once that was brought up to `main-v2` (b37e9ca); it's merged into
`main-v3` after upstream accepts that baseline. `main-v3`'s catalogue: converted plans v3, hand-made plans stay v2
(EM keeps importing v2); the index is version 3 and each entry has its file's `version`. See "Plan file v3" below.

**Upstream changes merged 2026-12-23** (upstream PRs #19-#22, by saltpool): plan files live in state folders
(`tariffs/NSW/…`, index `"file": "NSW/…json"`, no flat files); a 97th setting,
`input_number.other_free_excess_tariff` (the import rate once a free allowance is used, 0-1, 0 when there's no
allowance); a negative `other_export_N_excess_tariff` is allowed (-1 to 1); his own validator
`scripts/validate_tariffs.py` (+ `test_validate_tariffs.py`, `VALIDATION.md`, workflow `validate-tariffs.yml`), which
also rejects two index entries with one retailer, plan, state, network and start date; `TARIFF_NOTES.md`; 13 new
hand-made Energex plans. Keep his validator and its tests exactly as upstream has them (ruff skips them): the
catalogue must pass both his and ours. UTA's engine now needs the `utility-tariff-engine` package (PyPI, pinned in
UTA's `requirements_engine.txt`, which the import and Pages workflows install from the UTA checkout).

```bash
python3 scripts/uta_to_em.py --uta-repo ../Utility-Tariff-Assistant --library --out out --report report.csv
python3 scripts/uta_to_em.py --uta-repo ../Utility-Tariff-Assistant --library --state NSW --out out
python3 scripts/uta_to_em.py --uta-repo ../Utility-Tariff-Assistant --month 6 PLAN.json ...   # pick the season by month
```

It imports the UTA engine (`custom_components/<integration>/engine`, pure Python, no Home Assistant; found by
`engine_root()` whatever the integration folder is called) from `--uta-repo`, so period matching is identical to
the integration's. Renamed to Utility Tariff Assistant on 2026-12-18 (repo Roving-Ronin/Utility-Tariff-Assistant, folder
`custom_components/utility_tariff_assistant`, sensors `.uta`). This repo's own names followed on 2026-12-18
(`uta_to_em.py`, `import_uta.py`, `import-uta.yaml`, `--uta-repo`; `--eta-repo` still works). The import finds
its own index entries by `"source": "uta"`; it also accepts the old `"eta"` marker, so a catalogue imported before
the rename isn't mistaken for hand-made plans. The report CSV lists each plan as
`clean`, `lossy` (with what was lost) or `unsupported` (with why).

## Files

| File | Role |
|---|---|
| `scripts/uta_to_em.py` | The converter: `convert(raw_plan, month)` (v2) or `convert_v3(raw_plan)` (v3) → `(em_doc, issues)`, or raises `Unsupported`; `convert_any` picks by the branch's `plan_file_version`. CLI for one-off runs and the coverage report. |
| `scripts/verify_v3.py` | Converts every current residential plan in the library with `convert_v3`, checks each file (`check_periods`) and compares its price at every `--step` minutes of every weekday × month with the engine's; exits 1 on any failure. Run by the Tests workflow's converter job (`--step 15`). |
| `scripts/build_em_catalogue.py` | Builds the plan browser (`<out>/site/`) from EM's catalogue (`tariffs/index.json` and its files; `--em-tariffs`). With `--uta-repo` it adds UTA's postcode table. With `--convert` it also converts the whole UTA library into `<out>/tariffs/*.json` + `<out>/tariffs/index.json` and lists those plans too; fails on a duplicate label or file name. Never writes the repo's own `tariffs/`. |
| `scripts/check_catalogue.py` | Checks a catalogue (`--tariffs`, default `tariffs/`) the way EM's `Validate` and `Check` do, plus our own rules (see Catalogue checks). `--github` writes annotations, `--summary` a Markdown summary; exits 1 on errors. Run by `check-plans.yaml`. |
| `scripts/validate_tariffs.py`, `scripts/test_validate_tariffs.py`, `scripts/VALIDATION.md`, `.github/workflows/validate-tariffs.yml` | Upstream's own validator (EM developer, 2026-12-23), its tests and notes, and **Validate tariff catalogue**. Not ours: keep them as upstream has them. |
| `TARIFF_NOTES.md` | Upstream's notes on hand-made plans' sources and assumptions. |
| `postcodes.json` | Postcode → {EM network: plans Energy Made Easy lists there} (`"format": "energy_manager_postcodes"`, v1; from the AER's CDR data via UTA's `plans/AU/postcodes.json`, networks renamed to EM's, WA dropped). Written by the import when its data changes; checked by `check_catalogue.py`; read by the browser. At the top level, not in `tariffs/`: upstream's validator fails any `.json` there that isn't a plan. |
| `scripts/catalogue_rules.json` | Data for the checks: EM's states, distributors (with their states), the 97 allowed settings, number ranges, and the legacy retailer-name list. |
| `scripts/submit_plan.py` | Kept for plans the library can't get (Justin, 2026-12-23): turns a **Plan submission** issue (form answers as JSON) into a plan file and index entry, checks the plan and the whole catalogue, and writes them only if they pass. Writes `result.json`; always exits 0. |
| `.github/ISSUE_TEMPLATE/plan_submission.yml`, `.github/workflows/plan-submission.yaml` | The submission form and its workflow: on an issue opened or edited, run `submit_plan.py`, then comment the errors, or push branch `plan-submission/issue-N`, open (or update) a PR that closes the issue, and start Plan checks, Tests, Security and Plan browser on its branch (GitHub holds a bot-opened PR's own workflows until a maintainer approves them). Needs *Allow GitHub Actions to create and approve pull requests* on. |
| `.github/workflows/check-plans.yaml` | Runs `check_catalogue.py` on pushes to `main-v2` and `main-v3`, PRs touching `tariffs/` or `scripts/`, and by hand. |
| `.github/workflows/tests.yaml`, `tests/`, `ruff.toml`, `requirements_test.txt` | Ruff (pinned 0.16.9, rules as UTA's) over `scripts/` and `tests/`, and pytest: the real catalogue passes `check_catalogue.py`, each kind of mistake fails it (v3 ones in `tests/test_v3.py`), and `submit_plan.py` adds a good export and refuses bad ones without touching `index.json`. A stand-in brand list replaces UTA, so these tests don't need it. A third job, **Converter (v3)**, checks out the library and its engine: `tests/test_convert_v3.py` (hand-written library plans converted, checked and priced against the engine every minute; skipped without `UTA_REPO` or `../Utility-Tariff-Assistant`) and `scripts/verify_v3.py --step 15`. |
| `.github/workflows/security.yaml` | As UTA's: zizmor (config `.github/zizmor.yml`), actionlint and CodeQL (actions, python), on PRs, pushes to `main` and weekly. |
| `.github/ISSUE_TEMPLATE/config.yml`, `.github/PULL_REQUEST_TEMPLATE.md` | No blank issues; links to Energy Manager's repo (questions, bugs), the plan browser and CONTRIBUTING. The PR template is a checklist for plans added by hand (v2 exports; on `main-v3` the index entry also has `"version": 2`). |
| `README.md`, `CONTRIBUTING.md` | On `main-v3`: the v3 format (README "Plan file v3", with Origin Weekend Shift as the example, checked to pass `check_periods`; CONTRIBUTING "Plan file v3", the field reference), then v2 for hand-made plans. |
| `site/` | Plan browser: `index.html`, `app.js`, `style.css`. Static, no build step. `style.css` started as a copy of UTA's `site/style.css`. |
| `.github/workflows/pages.yaml` | Builds the browser from this repo's `tariffs/` (with UTA's `main` checked out for the postcode table and plan details) and publishes it to GitHub Pages, only from `main-v2` (push touching `tariffs/`, `site/`, `scripts/` or the workflow, daily, by hand); a push to `main-v3` builds it as a check. On a pull request, or when started on an import or submission branch, it only builds, as a check. Pages must be set to Source: GitHub Actions. |
| `scripts/import_uta.py` | Brings UTA's plans into `tariffs/` and `index.json` (see UTA import). Writes nothing unless the whole catalogue passes `check_catalogue.py`; `--dry-run`, `--report`. |
| `scripts/source_library.json` | The plan library's name, repository and branch. The workflows check it out from here, and the browser and import report name and link it. Change it if the library is renamed or moves again. |
| `scripts/em_rules.json` | The tunable control values (battery export minimum rate, round trip, wear, battery floors, grid-charging margin, free-window restrict). Edited by the EM developer or Justin; the next import applies them to every converted plan. |
| `scripts/catalogue_filters.json` | Which plan-file version this branch's import writes (`plan_file_version`: 2 on `main-v2`, 3 on `main-v3`; `uta_to_em.PLAN_FILE_VERSION`, `convert_any`) and which converted plans it leaves out: one set of true/false switches, `leave_out_plan_types`, over the library's plan types and the limitations (`import_uta.PLAN_KINDS`; Demand is one switch for the plan type and the `demand_charge` limitation, which always match), retailer and plan-ID lists, and plan IDs always let in (each with a reason). Hand-made plans are never filtered. Checked by `import_uta.load_filters` (an unknown or missing switch, or a non-boolean, stops the import) and `tests/test_filters.py`. `main-v2` leaves out every limitation (Justin, 2026-12-24); `main-v3` lets in Weekend Rates, Seasonal Rates and Shared Feed-in Cap (v3 holds them) and still leaves out Demand, Block Tiers and Free Cap Rate Unknown. It also holds `Business` and `Controlled Load` (true: the 2026-12-04 decisions), decided from the library plan before converting (`import_uta.plan_kinds`). |
| `scripts/handmade_plans.json`, `scripts/em_overrides.json` | What the import does with each hand-made plan UTA also has (replace or keep, with why), and the Energy Manager choices from hand-made plans it applies to every converted version. |
| `.github/workflows/import-uta.yaml` | **Import UTA plans**, one job per catalogue branch in the repository variable `IMPORT_BRANCHES` (JSON list, default `["main-v2"]`; `main-v2`'s PR is `import/uta`, another branch's `import/uta-<branch>`; GitHub runs the schedule from the default branch's copy, so that copy needs the matrix for `main-v3` to be imported weekly): weekly (Sunday 21:17 UTC, after UTA's state imports) and by hand: runs `import_uta.py` (its own `check_catalogue.py`), then `validate_tariffs.py` and `pytest tests`. It respects `main-v2`'s branch protection (EM developer, 2026-12-24): every import goes to the PR `import/uta` (opened or updated; Plan checks, Validate tariff catalogue, Tests, Security and Plan browser started on its branch). Repository variable `IMPORT_AUTOMERGE` = `true`: a passing import is set to auto-merge once the protection rules are met (needs *Allow auto-merge*). A check fails: the PR names it, is not set to merge, and the run fails (`--write-on-error` for the import's own errors). Over 20% fewer plans: refused. `IMPORT_MODE` = `push` commits a passing import straight to `main-v2` (only for a repo without protection on it). Optional GitHub App (variable `IMPORT_APP_ID`, secret `IMPORT_APP_PRIVATE_KEY`, Contents and Pull requests read & write): the import pushes and opens its PR as the app, so the PR's own workflows run without a maintainer's approval and it starts no checks itself; without it, the built-in token's PR has its workflows held for approval (GitHub's rule for PRs a workflow opens), so the import starts the same checks on the branch and the held runs are duplicates. |
| `tariffs/` | EM's catalogue, one folder per state: plans imported from UTA (index `"source": "uta"`, `"plan_id"`) and hand-made or submitted plans. What EM lists and what the browser shows. |

```bash
python3 scripts/build_em_catalogue.py --uta-repo ../Utility-Tariff-Assistant --out _build             # tariffs/ only (as published)
python3 scripts/build_em_catalogue.py --uta-repo ../Utility-Tariff-Assistant --convert --out _build   # + converted UTA plans
python3 -m http.server -d _build/site 8000                                                            # browse it locally
```

Published on each repo's own Pages site once Pages is on: https://ha-energymanager.github.io/energy-manager-tariffs/
upstream (linked from the README), https://roving-ronin.github.io/energy-manager-tariffs/ in the fork (preview).
Both read their own `tariffs/`, so the fork's site shows the fork's catalogue, and a PR that adds plans shows them in
its own build. EM itself always reads upstream's.

**Stages (Justin, 2026-12-04):** first publish the browser over the existing `tariffs/` to confirm it works; later
add the automation that converts UTA's plans into `tariffs/` and `index.json`. Stage 2 is `import_uta.py` and
`import-uta.yaml` (2026-12-05); `--convert` stays for previewing conversion changes before they're imported.

## UTA import (`import_uta.py`)
1. Convert every UTA plan under the conversion rules below. Left out: business and controlled-load plans (by the
   `Business` and `Controlled Load` switches in `catalogue_filters.json`, decided before converting), unsupported,
   and plans UTA has ended (`effective_to` before today). A newer version of a plan is a separate UTA plan; the old one
   goes when UTA ends it.
2. Apply `em_overrides.json` to every converted plan with the same retailer, plan (tidied), state and network.
3. Hand-made and submitted plans (no `"source": "uta"` in the index) stay, except those `handmade_plans.json` lists
   under `replace`: they go once a converted plan with their retailer, plan, state and network is in. Plans under
   `keep` stay, and the UTA plan IDs in their `hide` stay out while the two disagree.
4. A converted plan whose label or file name is already taken by a hand-made plan is left out.
5. Each converted plan's index entry gets `excluded_postcodes` (sorted, unique 4-digit strings, from the UTA plan's
   own list; left out when empty): postcodes on its network where Energy Made Easy says it isn't sold. Not in the
   plan file. Energy Manager's postcode input `input_text.postcode` (developer, 2026-12-23) hides the plan there.
   It also gets `limitations`: what EM can't hold exactly (`uta_to_em.LIMITATIONS`, from `convert()`'s notes and the
   plan's demand charges): `weekend_rates`, `seasonal_rates`, `block_tiers`, `demand_charge`, `shared_feed_in_cap`,
   `free_cap_rate_unknown`, in that order, left out when none. The plan is still converted (simplified as below); the
   flag lets EM warn or filter (943 plans, 2026-12-23).
   It also gets `plan_types`, the library engine's `plan_types()` of the UTA plan (Single Rate or Time of Use,
   Demand, EV Plan; title case since engine 0.6.0), for the browser's Plan Type filter (`import_uta.types_of`).
   Then `catalogue_filters.json` decides whether the plan goes in at all (`import_uta.filtered_out`): on `main-v2`
   every plan with a limitation is left out (943 on 2026-12-24, leaving 1,619 converted plans), to come back in v3.
   Plans left out by the filters don't count towards the 20% drop guard, so switching a filter on isn't refused.
   Every index entry, hand-made ones included, gets `max_export_rate` (EM developer, 2026-12-24): the best feed-in
   rate in $/kWh (`check_catalogue.max_export_rate`: the highest rate of an enabled export slot, or a tiered slot's
   rate after its allowance if higher; 0 when none pays), placed after `source_checked`. `submit_plan.py` writes it
   too.
6. Write `postcodes.json` (`uta_to_em.em_postcodes` of UTA's `plans/AU/postcodes.json`) when its data changes; the
   workflow sends it with the plans.
7. Rewrite only the import's own files and index entries; check the whole result first (any error: nothing is
   written, the workflow fails; `--write-on-error` writes anyway, for the review branch only). A run with nothing new changes only the index's `updated_at`, which the workflow
   ignores.
- The browser reads the import's entries back from UTA by plan ID (`from_uta` in `build_em_catalogue.py`): UTA
  and Energy Made Easy links, `excluded_postcodes` for the Postcode box, and what was simplified.

## Plan browser
- Same idea as UTA's plan browser: filter by state, network, retailer, conversion (exact / simplified) and
  feature (free window, grid charging, battery export window, export cap); search by name or plan ID; sortable
  columns (state, network, peak, shoulder, off-peak, free window, best feed-in, supply). 200 rows at a time.
- **Plan ID column** (as UTA's browser, Justin, 2026-12-24): the list shows the plan name without its ` (PLANID)`
  tail (`planParts()` in `app.js`; a ` FiT A` option stays, as "(FiT A)") and the ID in its own centred column
  right after Plan; the plan page's heading drops it too. The label in the index and EM keeps the ID (upstream's
  validator needs it). Plan column `min-width` 11em so names wrap to two or three lines and the table fits 1664 px.
- Header: Energy Manager's logo (the ha-energymanager GitHub organisation's avatar, loaded from
  `avatars.githubusercontent.com`, also the favicon) and **Energy Manager - Tariff Plan Library** (Justin). Same size as UTA's header (Justin, 2026-12-24): logo 40 px, title 22 px bold (32 px / 18 px on a phone, where the links wrap to a second row).
- The list's heading says what's shown, built from the filters (Justin): "Electricity Plans for postcode 2580 on
  the Essential Energy network from CovaU with a Free Window"; the browser tab title follows it. Feature names are
  capitalised (Free Window, Grid Charging, Battery Export Window, Export Cap); the filter is **Features**.
  **Clear filters** resets every filter and the saved postcode (keeps the sort), disabled when nothing is filtered.
- **Column alignment** (Justin, 2026-12-04): State to Supply /day (Plan ID included) are centred, headings and values (class `centre`
  in `COLUMNS`); Retailer, Plan and Status are left-aligned. The plan page's slot tables keep numbers right-aligned.
- **Status column** shows status badges only: In Energy Manager, Fails 24-hour check, and with `--convert`
  Hand-made / Exact / Simplified (Exact was "Faithful" until 2026-12-24, Justin; the status value stays `faithful`). Feature badges are on the plan page only (Justin, 2026-12-04); in the list the
  Features filter covers them.
- **Feed-in paid** (Justin, 2026-12-04): from the enabled export slots with a rate above 0, the hours feed-in is
  paid: **All day** (every minute), the paid windows (e.g. "16:00–23:00", **Limited hours**) or **None**. A column
  (sorted by paid hours), a **Feed-in** filter (All day / Limited hours / None, param `fit`) with a heading phrase
  ("with All-day Feed-in"), and a line on the plan page. A daily cap doesn't change the hours; the Export Cap
  feature shows it. Catalogue (17): 11 all day (SolarMax among them), 2 limited (GloBird FOUR4FREE 16:00–23:00),
  4 none (CovaU Basics TOU NSW, Solar Sharer ×3).
- **Plan Type** (as UTA's browser, 2026-12-23): a drop-down of tick boxes (`typePicker`, param `type`, comma
  list) over each plan's `types` (the index's `plan_types`). Single Rate and Time of Use ticked together mean
  either; Demand and EV Plan must be there when ticked; nothing ticked = every plan. Hand-made plans have no types,
  so they show only when nothing is ticked. Heading words: "Single Rate or Time of Use Demand", "Time of Use EV".
  Old lower-case links work (`planType`). The plan page says the types, and for Demand that EM leaves the demand
  charge out. Catalogue: Single Rate 920, Time of Use 1,436, Demand 205, EV Plan 47 (converted plans).
- The list opens on **All states** (every state's file is loaded); the State filter has All states plus each state;
  a postcode picks its own states. A plan page's back link returns to the list it was opened from.
- Filter order (Justin, 2026-12-24): Postcode, State, Network, Retailer, Plan Type, Features, Feed-in, Status, Search.
- Status filter: In Energy Manager / Not in Energy Manager yet / Hand-made / Converted: exact / Converted:
  simplified.
- Plan page: the exact **label** to pick in EM's *Available Electricity Plan* list (with Copy, only when it's in EM), import and feed-in
  timelines over 24 hours, slot tables, the battery settings in words, what was simplified, a download of the EM
  file, links to Energy Made Easy and the source UTA plan.
- **Catalogue plans and "In Energy Manager".** EM loads its *Available Electricity Plan* list and the plan files
  only from `ha-energymanager/energy-manager-tariffs` `main` (URL fixed in the Node-RED flow, functions `Resolve`
  and the catalogue fetch); it can't import a file from disk (it only exports to `/config/www/energy-manager/tariffs/export`).
  The build reads the catalogue (`--em-tariffs`, default this repo's `tariffs/`) and lists every plan in it as
  **In Energy Manager** (source "hand", the 17 hand-made plans today), using the index's state and network (some
  files spell the network differently). They're run through EM's 24-hour check (all 17 pass) and have no postcode
  list. With `--convert`, converted plans whose label isn't in the catalogue and whose file name isn't a catalogue
  file are added (converted file names carry the plan ID, so since 2026-12-05 a converted plan no longer clashes
  with its hand-made twin: both are listed until the import replaces hand-made plans, see `CLAUDE-TODO.md`) as **Not in Energy Manager yet**, with the Status filter, the *Not available* page and the conversion About page; without it those are
  hidden (`library.json` `converted`) and About describes the catalogue and EM's Refresh / Import buttons.
- **Postcode box** (as UTA's): `data/postcodes.json` is this repo's `postcodes.json` (postcode → EM network →
  plans on Energy Made Easy, from the AER's CDR data; `--postcodes`, else UTA's table converted the same way), so the
  box works without a UTA checkout. A postcode
  picks its networks and their states (`library.json` `networks`: network → states; 2620 is Essential Energy in
  NSW and Evoenergy in the ACT), and hides plans whose `excluded_postcodes` include it. The plan page says whether
  the plan is sold at the postcode. The last postcode typed is kept in the viewer's `localStorage`.
- **Postcodes in EM.** EM's list filters by `input_select.electricity_distributor`; the developer is adding a
  postcode input, `input_text.postcode` (4 digits, pattern `^\d{4}$`; 2026-12-23), that hides plans whose index
  entry's `excluded_postcodes` include it (557 converted
  plans have one; at 2580, 124 aren't sold there). Hand-made plans have none, so they show everywhere on their
  network. EM's `Validate` and upstream's validator ignore the extra key. The browser reads the same index lists
  (UTA's only as a fallback), so both hide the same plans. `postcodes.json` is there too if EM wants to suggest the
  distributor.
- Pages: `#/` list, `#/plan/<STATE>/<file>`, `#/unsupported` (plans that couldn't be converted, with why), `#/about`
  (the rules in plain words; keep it in step with this file).
- Data: `data/library.json` (states, counts, build time, month used), one `data/<STATE>.json` per state (each plan's
  full EM file + notes), `data/unsupported.json`. NSW is ~4.6 MB, ~115 KB gzipped (GitHub Pages compresses JSON).
- The build turns the converter's notes into plain sentences (`friendly()` in `build_em_catalogue.py`). A new
  converter note needs a matching line there, or it shows as written.
- Plan names are other people's text: the page builds the DOM from text nodes only (`h()`), never `innerHTML`,
  as UTA's browser does.
- **v3 plans** (`schedulesOf` in `app.js`): weekday × month grouped by what's priced into schedules ("Mon–Fri,
  Nov–Mar"; months with the same days go together, `productRows`); one timeline row per schedule; the tables get a
  Days column, with a rate that's the same on several schedules shown once ("Every day"); "What Energy Manager will
  do" says on which days each setting applies (`controlSettingsV3`). List columns: the dearest rate of each type;
  Free window "(some days)" when not every day; Feed-in paid "Varies by day or season" when it does. A v2 plan is one
  "Every day" schedule, drawn as before. About describes v3 when `library.json` `plan_file_version` is 3.
- Checks after a change: `node --check site/app.js`; build **both ways** (without and with `--convert`); open the
  list, a plan page, About (and Not available with `--convert`) with no console errors; postcodes 2580 (two
  networks, NSW), 2620 (two states), 3000 (CitiPower: converted plans only), 4000, 6000 (WA: no plans).

## Where EM's format comes from

Checked 2026-12-04 against `ha-energymanager/ha-energymanager` and `ha-energymanager/energy-manager-tariffs`:

- Fields and meanings: `config/integrations/em_helpers.yaml` (`other_*` helpers, names and ranges).
- Import and catalogue checks: Node-RED `nodered/flows.json`, tab **EnergyManager-Custom**, functions
  `Validate` (catalogue and plan file: format, version, allowed entity list, safe file names, **unique labels and
  file names across the whole index**, distributor filter) and `Check` (time coverage).
- Battery decisions are made on EM's server (`Format JSON for API` posts the `other_*` values). Its logic can't be
  read, so any meaning not stated below came from the EM developer or the hand-made plans.
- The 17 hand-made plans in `energy-manager-tariffs/tariffs` are the examples the control rules were taken from.
  They contain leftover values in disabled slots; ignore those when comparing.

### EM's tariff model
- **Import:** one rate each for `peak`, `shoulder`, `offpeak` (up to 3 windows each), `additional` (1 window), and
  `free` (1 window, rate 0, optional daily kWh cap `other_free_kwh` with `other_free_import_limit`).
- **Export:** up to 3 slots (`other_export_N`), each with one window, its own rate and an optional daily kWh cap.
- **Times:** `HH:MM:SS`. Start = end means all day. End before start wraps midnight.
- **Check rule:** the enabled import windows must cover all 24 hours with no overlap, and so must the enabled
  export windows. Every converted file is checked against this.
- **Not modelled:** weekday/weekend, seasons, holidays, demand charges, controlled load, import block tiers.
  (The rate after a free-period cap is held since 2026-12-23: `other_free_excess_tariff`.)
- **Distributors:** `input_select.electricity_distributor` options. The catalogue filter is an exact
  (case-insensitive) match on the index `dnsp`.

### Field meanings confirmed by the EM developer (2026-12-04)
- `other_export_N_battery_limit`: the battery SoC **floor** EM won't export below in that slot.
- `other_export_N_kwh` (with `other_export_N_limit` on): when that many kWh have been exported in the slot's
  period, **EM stops exporting** for the rest of that period.
- Flat-rate plans are entered as **all-day shoulder**.
- EM users are residential: convert **residential plans only**.

## Conversion rules

### Which plans
- `customer_type == "residential"` only: the import's `Business` switch in `catalogue_filters.json` (true).
- No controlled load: the `Controlled Load` switch (true). `convert()` itself refuses a plan with a `controlled_load`
  entry (unsupported), so it stays out even if the switch is set to false. See Decisions.
- DNSP must map to an EM distributor (table `EM_DNSP`): `Endeavour Energy` → `Endeavour`, `AusNet Services` →
  `Ausnet`, others by the same name. Horizon Power and Western Power (WA) have no EM option: unsupported.

### Which day
EM has one schedule for every day, so one day is converted:
- A **Wednesday** (`REPRESENTATIVE_WEEKDAY`), in the season of `--month` (default 12).
- If Saturday's schedule differs: lossy, "weekends differ".
- If windows are seasonal: lossy, the season used is named.

### Import
1. Lay out the day minute by minute with UTA's matching: the first non-default period whose window covers the
   minute, else the default period.
2. A period whose rate (or first tier's rate) is 0 becomes **free**. Its cap is the first tier's `up_to_kwh`
   (`other_free_kwh`, and `other_free_import_limit` on); the second tier's rate is `other_free_excess_tariff` (0
   when uncapped; a cap with no rate after it: 0, lossy). More than one free period: unsupported.
3. Group the other periods by rate, highest first, and name the groups:

   | Distinct rates | Names (highest first) |
   |---|---|
   | 1 | shoulder (all day) |
   | 2 | peak, offpeak; **peak, shoulder** when the plan has a free window (as the hand-made free-window plans do) |
   | 3 | peak, shoulder, offpeak |
   | 4 | peak, shoulder, offpeak, additional |
   | 5+ | unsupported |

4. Each group's minutes become windows. A run that ends at midnight and one that starts at midnight join into one
   wrapping window. A whole day is `00:00`-`00:00`.
5. Window limits: 3 for peak, shoulder and offpeak; 1 for additional and free. Over a limit: unsupported.
6. Block tiers on a priced period (e.g. first 15 kWh/day at one rate): the first tier's rate is used, lossy.
7. Supply charge → `input_number.electricity_provider_daily_charge`.

### Export
1. Lay out the day the same way. Each run of one period is a slot, so one period may use 2 slots (e.g. the base
   rate either side of a premium evening window). More than 3 slots: unsupported.
2. Slots are numbered by rate, highest first, so `export_1` is the premium window.
3. Each slot's rate is its period's rate, or its first tier's rate.
4. **Limits (v2):**
   - No cap → `limit_type` `none`, `export_N_kwh` 0, excess 0, `export_N_limit` off.
   - Any cap → `tiered`: `export_N_kwh` = allowance, `excess_tariff` = the rate after it (0 when nothing is paid
     after it: a retailer stops paying, it doesn't stop exports; Justin, 2026-12-23, as the EM developer
     suggested), `export_N_limit` off; exports go on. `fixed` (EM stops exporting) isn't written by the converter. Not a loss (note "tiered feed-in"). Battery-export windows too (e.g.
     CovaU SolarMax 18:00-21:00, $0.15 for 30 kWh then $0.05: the EM developer's own tiered example).
   - `limit_reset` is always `local_day` (UTA's caps are daily). A capped period split over 2 slots gives each
     slot the full allowance: lossy.
5. Unused slots: off, rate 0, kWh 0, `none`, excess 0, `local_day`, times `00:00:00`, battery floor 100.

### Control settings
Taken from the hand-made plans, then Justin's rules. The dollar and SoC values are in `scripts/em_rules.json`.

| Setting | Rule |
|---|---|
| `other_free_1`, `_free_bat_1`, `_free_1_restrict`, `_free_force_import` | on when the plan has a free window |
| `other_free_1_battery_restrict_under` | `FREE_RESTRICT_UNDER` (100) with a free window, else 0 |
| `other_free_import_limit`, `other_free_kwh` | on, and the cap, when the free window is capped |
| Grid charging (`offpeak_bat_N`, `shoulder_bat_N`, `additional_bat_1`) | With a free window: off everywhere (charge free instead). Without: on for every window of the **cheapest** priced group when peak − cheapest ≥ `GRID_CHARGE_MIN_SPREAD` ($0.15). Never for a flat plan. |
| `offpeak_N_restrict`, `shoulder_N_restrict`, their `_battery_restrict_under` | off, 0 (every hand-made plan) |
| Battery export (`export_N_export`) | on only for a slot whose (first) rate is ≥ `battery_export.min_rate` ($0.20; $0.30 until 2026-12-24) and ≥ the charge cost / `round_trip_efficiency` (0.9) + `wear_cost` ($0.05). Charge cost (`charge_cost_from`, `solar_when_no_grid_charging`): 0 with a free window; else, when the plan doesn't grid-charge, the feed-in a stored solar kWh gave up (the plan's lowest feed-in rate); else the cheapest import rate (`grid` and `solar` are the other choices). Otherwise off: the slot exports solar only, at whatever it pays. |
| `export_N_battery_limit` (export floor) | `BATTERY_EXPORT_SOC_LIMIT` (80) when battery export is on, keeping charge for the evening; `NO_BATTERY_EXPORT_SOC_LIMIT` (100) otherwise, so the battery never exports |

### Plan file v3 (`convert_v3`, `main-v3`)
The same rules as above, per day type and season, written as periods instead of helpers:
- **Day types and seasons** (`schedules`): weekdays group by which library windows list them (usually Mon–Fri and
  Sat–Sun); months by the library season they fall in (all twelve together when no window is seasonal). Each
  (weekday group, season) is laid out minute by minute with the engine, as v2 lays out its Wednesday.
- **Periods:** each run of one rate in a day is a period. Priced periods are laid out by rate (two library periods at
  one rate are one EM rate, as v2); free and capped feed-in periods by library period (the allowance is the period's).
  Runs never cross midnight, so a period means the same whichever day a wrapping window is taken to belong to (the
  engine's wrap is per calendar day; the proposal's belongs to the start day). Exception (`join_midnight`): a period
  that applies every day all year and has no allowance, running to midnight, joins its twin from midnight into one
  wrapping window (21:00–16:00), as v2 writes them.
- **Merging** (`merge_periods`): identical periods across day types and seasons become one, with `days` and `months`;
  a set that isn't a rectangle is split so that months with the same days go together. `days`/`months` are left out
  when they're every day / all year.
- **Types** (`type_names`): one list of priced rates across the whole plan, named as v2 (1–4 rates); with 5+ the
  middle ones are all shoulder. The type is a label; the rate is what's priced. Free periods: `type` `free`, tariff 0,
  `import_limit_kwh` (null when there's none) and `excess_tariff`.
- **Battery rules, per day type and season:** on a day with a free window, grid charging only there; otherwise in
  that day's cheapest rate when the plan's dearest rate is at least `min_spread` above it. Battery export: as v2,
  with the charge cost from the whole plan (0 with any free window; else per `charge_cost_from`).
- **Shared allowances:** a capped period with more than one window in a day gets `allowance_group` (proposal §3.4),
  so the windows share one daily counter (0 catalogue plans need it on 2026-12-26).
- **No window limits** (the proposal's suggested cap, 12 import / 8 export, isn't enforced): the most a plan needs
  is 9 import and 7 export periods (2026-12-26).
- **File:** `format`, `version` 3, `name`, `provider`, `plan`, `state`, `dnsp`, `effective_from`, `source_checked`,
  `supply_charge`, `import_periods`, `export_periods`, `settings` (`free_force_import`). Field order is fixed
  (`IMPORT_FIELDS`, `EXPORT_FIELDS`) for stable diffs. Labels and file names as v2.
- **Overrides** (`import_uta.override_v3`): `em_overrides.json` is written as v2 helpers. The free-window allowance,
  its rate after, force import, and "no grid charging" (`*_bat_N` false: no grid charging in any priced period) map to
  v3; anything else stops the import.
- **Limitations** in v3: `weekend_rates`, `seasonal_rates` and `shared_feed_in_cap` never apply; `block_tiers`,
  `demand_charge` and `free_cap_rate_unknown` still do.
- **Checked 2026-12-26** against the engine for every current residential plan: 2,796 convert (77 WA don't), all
  pass the v3 checks, and every 5 minutes of every weekday × month prices the same as the engine.

### Names, labels and files
- `name` / index `label`: `{retailer} - {plan} - {state} - {EM dnsp} - {effective_from}`, exactly CONTRIBUTING's
  template. `{plan}` ends with ` ({plan_id})` (and ` FiT {option}`), e.g. "CovaU - SolarMax TOU (COV1117612MRE3) -
  NSW - Essential Energy - 2026-07-01", so a retailer's same-name offers are separate plans (upstream's validator).
  `split_plan` takes the ID back off (only a trailing group of capitals and digits); overrides and
  `handmade_plans.json` match the plan without it. Labels must be unique across the whole index or EM rejects it.
- `{plan}` is UTA's plan name tidied (`tidy_plan`): without the retailer, the state, the network (with its short
  forms, `NETWORK_WORDS`) and "Residential", whole words only. "SolarMax NSW Essential Residential TOU" →
  "SolarMax TOU"; "FOUR4FREE Residential (Flexible Rate)-Essential" → "FOUR4FREE (Flexible Rate)". A "+" is
  part of a word ("aurora+ on Time of Use" stays), and a leftover "_" or dash at either end goes ("NSW_ ENGIE
  -GreenPower Elec" → "GreenPower Elec"; 14 plans fixed 2026-12-23).
- Retailer: the AER's CDR brand for the UTA retailer (exact, case, or ignoring spaces/suffix, e.g. Globird Energy →
  GloBird Energy, Dodo → Dodo Power & Gas); not on the list → unsupported.
- File name (`em_filename`): `{retailer}-{plan}-{plan ID}-{STATE}-{dnsp}-{YYYYMMDD}.json`, letters and digits per
  part, in the state's folder (`em_path`), e.g. `NSW/CovaU-SolarMaxTOU-COV1117612MRE3-NSW-EssentialEnergy-20260701.json`.
- `provider` = retailer, `plan`, `state`, `dnsp` (EM name), `effective_from`, `source_checked` = UTA
  `source.checked`.

## Decisions
Why the rules are the way they are. Add new decisions here, dated, with who made them. Don't reverse one without
asking Justin.

| Date | By | Decision | Why |
|---|---|---|---|
| 2026-12-04 | Justin | **Residential plans only.** | No known business users of EM. |
| 2026-12-04 | Justin | **No plans with a controlled load.** | People with solar and a battery are assumed to have moved hot water off controlled load, heating it from solar, a solar-surplus diverter, or cheap/free import windows. EM doesn't model controlled load anyway. The plain version of most plans stays in the catalogue. 58 retailer + network pairs offer only controlled-load plans, so those retailers aren't listed for those networks. |
| 2026-12-04 | Justin | **Flat-rate plans are all-day shoulder.** | How EM expects a flat plan entered. |
| 2026-12-04 | Justin | **`export_N_battery_limit` is the export floor** (EM won't export the battery below it). | EM's meaning. 80 when battery export is on (as the hand-made plans), 100 when off. |
| 2026-12-04 | Justin | **`export_N_kwh` stops exports** for the slot's period once reached. | EM's meaning. Drives the cap rules under Export. |
| 2026-12-04 | Claude, from the above | **A stepped feed-in that still pays after its cap gets no EM cap**, except in a battery-export window. | A cap would stop exports that still earn. In a battery-export window it stops battery selling once the well-paid kWh are used, as the hand-made CovaU Solar Max does. |
| 2026-12-04 | Claude | **One Wednesday in the season of `--month` is converted.** Weekend and seasonal differences are reported as losses, not split into extra files. | EM has one schedule for every day. Revisit if EM accepts per-season or weekday/weekend files. |
| 2026-12-04 | Claude | **Two priced rates with a free window are named peak + shoulder** (not peak + offpeak). | Matches the hand-made free-window plans (CovaU Solar Max, GloBird FOUR4FREE). |
| 2026-12-04 | Claude | **Grid charging only in the cheapest group, and never when there's a free window.** | Every hand-made free-window plan charges only in the free window. |
| 2026-12-04 | Claude | **Demand charges are dropped silently** (not counted as a loss). | EM doesn't model them; the plan's time-of-use rates still convert correctly. |
| 2026-12-04 | Justin | **New and converted plans use the AER's retailer names** (e.g. GloBird Energy, OVO Energy); the 4 existing plans with older spellings (GloBird ×3, Ovo) are listed in `catalogue_rules.json` and kept until they expire. | Existing EM users keep their selected labels; next July's plans move to the new names. |
| 2026-12-04 | Claude | **An existing plan's details follow its index label**, and `source_checked` is the later of the index's and the file's. | The label is what EM users pick. Fixed: Solstice Circle's `202x-10-03` and `name` "Refresh tariff catalogue", CovaU file plan/dnsp spellings. No label changed. |
| 2026-12-04 | Claude | **A daily kWh cap over 100 (EM's limit) makes a plan unsupported** ("fix it in UTA"), not clipped. | 5 VIC CovaU SolarMax plans hold 10,950 kWh/day (30 × 365, a yearly CDR figure stored per day); guessing would hide the data error. |
| 2026-12-05 | Justin | **Labels don't repeat themselves; plans are residential unless they say Business.** The plan part drops the retailer, state, network and "Residential"; the plan ID stays. | UTA's names copy Energy Made Easy's ("SolarMax NSW Essential Residential TOU"), which repeats what the label already says. |
| 2026-12-05 | Justin | **UTA plans go into `tariffs/` weekly by PR** (`import-uta.yaml`); hand-made plans UTA has are replaced by the converted version (same data, or a newer version), keeping their Energy Manager choices as overrides; where the data disagrees on the same date, the hand-made plan stays and UTA's is held back until checked. Plans UTA doesn't have stay. | Justin, after the comparison of the 17 hand-made plans: 10 replaced, 2 held (CovaU Basics TOU Essential, CovaU Basics Energex), 5 not in UTA. |
| 2026-12-05 | Claude | **Every plan that converts goes in (2,335), until the EM developer says the dropdown can't cope.** | Justin didn't choose a filter; the import can be narrowed later. |
| 2026-12-15 | Justin | **v2 only, on `main-v2`.** Converted plans, checks, submissions and the browser are v2; upstream's `main` (v1) stays the 17 legacy plans. | EM 2.2 moves to v2; upstream asks for contributions to `main-v2`. |
| 2026-12-15 | Justin | **A feed-in that pays less after its allowance is `tiered`, battery-export windows included** (the EM developer's example). | v2 holds the rate after the allowance, so stepped feed-ins convert exactly (189 slots). |
| 2026-12-15 | Justin | **Battery export only where feed-in pays at least $0.30/kWh**; below that, exports are solar only. | Selling stored energy for less isn't worth the battery wear and the evening import. Replaces the $0.12 premium-window rule. |
| 2026-12-24 | Justin | **Battery export from $0.20/kWh** (`em_rules.json` `battery_export.min_rate` 0.30 → 0.20); the charge-cost test still applies. The About page reads the rules from `library.json` (`rules`), so it follows `em_rules.json`. | |
| 2026-12-24 | Justin | **A stored kWh is taken to be solar unless the plan grid-charges** (`em_rules.json` `battery_export.charge_cost_from` = `solar_when_no_grid_charging`): its cost is the feed-in given up (the plan's lowest feed-in rate); with grid charging on, the cheapest import rate. 5 Origin Battery Earner plans (QLD, VIC) now export from the battery; the NSW and SA ones grid-charge, so they don't. | A battery that can't grid-charge holds only solar, so selling it at 26.5c+ pays. One that grid-charges could buy at 29.8c and sell at 29c; EM's server logic can't be read to rule that out. |
| 2026-12-15 | Justin | **The control values live in `scripts/em_rules.json`** so the EM developer can change them without code; the next import applies them. | |
| 2026-12-15 | Claude | **AGL Solar Savers' hand-made override (sell 8 kWh a day from the battery at 8c) dropped**; GloBird SOLARPLUS keeps only "no grid charging" (its 8 kWh cap is now tiered from UTA's data). | Below the $0.30 battery rule; a fixed 8 kWh cap without battery export would only stop paid solar exports. |
| 2026-12-04 | Claude | **WA networks (Horizon Power, Western Power) aren't converted.** | Not in EM's distributor list. |
| 2026-12-23 | Justin | **Upstream's `main-v2` is merged into the fork (not synced over it)**, taking his state folders, new setting, validator and plans, and keeping the fork's tooling and catalogue. | GitHub's Sync fork would have discarded the fork's commits. |
| 2026-12-23 | Justin | **The plan ID goes in the plan part of the label** ("SolarMax TOU (COV1117612MRE3)"), not after the date. | Upstream's validator allows one entry per retailer, plan, state, network and date; 605 converted plans share a name and date with a different offer (different rates or times). Fits CONTRIBUTING's label template exactly. |
| 2026-12-23 | Claude | **The free window's rate after its cap is converted** (`other_free_excess_tariff` from the free period's second tier). | v2 holds it now; the converted values match the developer's hand-entered ones (CovaU SolarMax Essential 0.27478, Endeavour 0.3853, Solar Sharer Ausgrid 0.275). |
| 2026-12-23 | Claude | **The 5 kept hand-made plans keep the fork's metadata fixes** (CovaU spelling, plan names, the later `source_checked`) over upstream's copies, with upstream's settings. The developer's 13 new Energex plans are kept as they are, beside UTA's versions (9 have one), until compared. | As the 2026-12-04 decisions. |
| 2026-12-23 | Claude | **The `--convert` preview leaves out ended plans**, as the import does. | UTA has a few ended plans twice (old and new file names), which clashed. |
| 2026-12-23 | Justin | **A feed-in that pays nothing after its allowance is `tiered` with excess 0**, not `fixed` (12 converted slots). Replaces the 2026-12-04 use of a stopping cap for unpaid feed-in. | The EM developer's suggestion: the plan stops paying, it doesn't stop exports; his validator accepts a 0 excess. |
| 2026-12-23 | Justin | **Plans EM can't hold exactly stay in, flagged** (`limitations` in the index): weekend rates 366, seasonal rates 314, block tiers 261, demand charges 252. | The EM developer's suggestion: flag them rather than only simplify, so EM can warn or filter. |
| 2026-12-23 | Justin | **The weekly import publishes straight to `main-v2`** when every check passes; on a failed check it opens the review PR instead and fails the run. Replaces "weekly by PR" (2026-12-05). `IMPORT_MODE=pr` keeps the PR route for a repo that wants it. | No one should have to approve each week's routine update; a failure still gets a person's eyes. |
| 2026-12-24 | EM developer, Justin | **The weekly import goes through the `import/uta` PR by default**, to respect `main-v2`'s branch protection; `IMPORT_AUTOMERGE=true` merges a passing import by itself once the rules are met, and `IMPORT_MODE=push` keeps the direct push for an unprotected repo. Replaces the direct publish of 2026-12-23 as the default. | Upstream protects `main-v2`; a workflow's push would be refused or go round the rules. |
| 2026-12-23 | Justin | **The EM developer's 13 Energex plans: 11 replaced by UTA's versions, 2 kept** (Diamond Everyday ×2, not in UTA). 9 matched exactly; OVO Free 4 ×2 differed only by his estimated 24 kWh fair-use cap, and UTA's uncapped data is used. Hand-made plans are one-offs for plans UTA can't get; the submission form stays for those. | He built them from UTA's files (`TARIFF_NOTES.md`); the import keeps them current from now on. |
| 2026-12-23 | Justin | **Plan types from the library** (`plan_types` in index entries, UTA's own function), for converted plans only; hand-made plans get none. | Hand-made plans are one-offs; the catalogue is meant to come from UTA, so types match UTA's browser. |
| 2026-12-23 | Justin | **`excluded_postcodes` in index entries**, once the EM developer said he'd add a postcode input. | EM hides plans not sold at the user's postcode; the browser uses the same lists. |
| 2026-12-24 | Justin | **`main-v2` leaves out every plan with a limitation** (weekend rates 366, block tiers 256, seasonal 216, demand 105: 943), via `scripts/catalogue_filters.json`, so EM 2.2 users only see plans it holds exactly; they come back on `main-v3` once v3 holds days and months. Replaces "flagged but kept" (2026-12-23) on `main-v2`. | The EM developer listed the 943 as a concern on upstream PR #26. One file of switches lets him or Justin let a kind back in without code. |
| 2026-12-24 | EM developer, Justin | **OVO The Free 4 Plan ×2 (Energex): UTA's versions replace the hand-made ones, with his 24 kWh fair-use limit from `em_overrides.json`** (`other_free_import_limit` on, `other_free_kwh` 24, `other_free_excess_tariff` 0). Identical to his files in all 97 settings. | The limit is fair use, not billing: energy past 24 kWh is still free, but going over often can trigger a review, so EM stops force-importing there. Energy Made Easy doesn't list it, so it lives in the overrides. |
| 2026-12-24 | Justin | **Business and controlled-load plans are left out by switches in `catalogue_filters.json`** (`Business`, `Controlled Load`, both true), not by code; `convert()` refuses controlled load itself. Keeps the 2026-12-04 decisions. | One file decides what's in the catalogue; a switch, not a code change, if EM ever takes business plans (controlled load needs EM to hold it first). |
| 2026-12-26 | Justin, EM developer | **Plan file v3 as proposed**: periods with `days` and `months`, built on `main-v3-period-arrays` and merged into `main-v3` after upstream accepts the `main-v3` baseline (b37e9ca). | The developer agreed the proposal; a separate PR keeps the v3 diff reviewable. |
| 2026-12-26 | Claude | **`main-v3` keeps hand-made plans as v2**, with a v3 index whose entries say their version. | EM imports v2 files unchanged (proposal §3.3); converting hand-made files would change files their authors wrote. |
| 2026-12-26 | Claude | **v3 periods never cross midnight, except every-day, all-year periods without an allowance.** | The engine wraps per calendar day and the proposal per start day; split windows mean the same under both. Joining the rest keeps v2's layout. |
| 2026-12-26 | Claude | **Battery rules per day type and season** (grid charging in each day's cheapest rate, never on a day with a free window). | v2's rules, applied to each day EM can now tell apart; a cheap weekend can charge for a dear week. |
| 2026-12-26 | Claude | **`days`/`months` lists may not be empty**; leave them out for every day / all year. | One way to write "all" (proposal §4 left it to choose). |
| 2026-12-26 | Claude | **`IMPORT_BRANCHES` decides which catalogue branches the weekly import updates** (default `["main-v2"]`). | One workflow for both branches; `main-v3` joins when the developer is ready, without touching `main-v2`'s import. |
| 2026-12-23 | Justin | **The postcode table is copied into this repo** (`postcodes.json`) by the weekly import. | So the browser, and Energy Manager if it wants postcodes, read them from this repo, not from UTA. |

## Catalogue checks
`check_catalogue.py` checks each plan and the index. Errors fail the check; warnings are listed only.
- **Plan file v3** (`check_periods`, on a branch whose `catalogue_rules.json` `plan_versions` includes 3): the 13
  top-level keys; `supply_charge` 0–10; `settings.free_force_import` true/false; each period's required and allowed
  keys, unique ids, times, `days` (non-empty, from `mon`…`sun`, each once; leave it out for every day), `months`
  (non-empty, 1–12, each once), types, ranges as v2 (tariff 0–1, export excess −1–1, kWh 0–100, percent 0–100), a
  free period's tariff 0 and `import_limit_kwh` null or 0–100, `limit_type`/`limit_reset` values, tiered needs
  `limit_kwh` > 0, one allowance per `allowance_group`; and the 24-hour check for every weekday × month
  (`coverage_problem_v3`; a wrapping window's part after midnight counts on the next weekday, same month), naming the
  day or month ("no import period on sun at 00:00-07:00", "import periods overlap in Jul at 17:00-20:00").
- **Several plan-file versions** (`main-v3`): the index is `catalogue_rules.json` `version` (3) and every entry has
  `"version"`, its file's. `max_export_rate` of a v3 file is the best export tariff or tiered excess
  (`plan_max_export_rate`). Submissions (`submit_plan.py`) are EM exports, so v2 (`ENTITIES_VERSION`).
- **Upstream's validator** (`validate_tariffs.py`) knows v2 only on `main-v3-period-arrays` and rejects a v3 index.
  A proposed patch to his files is on its own branch, `main-v3-validator` (Justin, 2026-12-26): index v2 or v3,
  per-entry `version`, `validate_periods` and `v3_timeline` (every weekday × month, messages naming the days), his v2
  messages unchanged, 10 v3 tests in his `test_validate_tariffs.py`, `main-v3` in `validate-tariffs.yml`, a v3
  paragraph in `VALIDATION.md`. Standard library only, no import of our scripts. His to accept or rewrite.
- **EM's own rules:** format `energy_manager_custom_tariff` v2; exactly the 97 settings (`catalogue_rules.json`);
  booleans true/false; numbers finite and in EM's ranges (`em_helpers.yaml`: tariffs 0–1, feed-in excess −1–1, kWh
  0–100, battery 0–100, supply 0–10); times `HH:MM:SS`; enabled import windows and enabled export windows each
  cover 24 hours with no overlap; index format, unique labels and file names, file `<STATE>/<safe name>.json` in
  the plan's state folder; one entry per retailer, plan, state, network and start date (as upstream's validator).
- **Best feed-in rate:** every index entry has `max_export_rate`, equal to `max_export_rate` of its file (error).
- **Free allowance:** warning when `other_free_excess_tariff` isn't 0 without an allowance.
- **v2 feed-in limits:** the 9 v2 settings present; `limit_type` and `limit_reset` from the allowed values
  (`catalogue_rules.json` `select_values`); for an enabled slot `export_N_limit` is on exactly when the type is
  `fixed`, and `tiered` has an allowance above 0. Warning: `none` with leftover kWh or excess (a 0 kWh fixed cap is
  valid, as upstream says).
- **Template fillers:** `x`, `{provider}`-style placeholders, `x` in a date (`202x-10-03`) or time (`xx:xx:xx`).
- **Dates:** real dates; `effective_from` from 2020 to next year; `source_checked` not in the future.
- **Limitations:** an index entry's optional `limitations` lists keys from `catalogue_rules.json` `limitations`,
  each once, in that order.
- **Plan types:** an index entry's optional `plan_types` lists types from `catalogue_rules.json` `plan_types`
  (Single Rate, Time of Use, Demand, EV Plan), each once, in that order, with exactly one of Single Rate and Time of
  Use.
- **Postcodes:** an index entry's optional `excluded_postcodes` is a non-empty, sorted list of unique 4-digit strings;
  `postcodes.json` has the right format, 4-digit postcodes, EM network names, plan counts above 0 and its source.
- **Names:** the file's `name` is the index label (EM's export writes the dropdown's selected item, e.g. "Refresh
  tariff catalogue"); the index entry's provider, plan, state, dnsp, effective_from and source_checked equal the
  file's; the file name is `{Retailer}-{…}-{STATE}-{Dnsp}-{YYYYMMDD}.json` (letters and digits per part); no orphan
  files.
- **State and network:** EM's states (NSW, ACT, VIC, QLD, SA, TAS); `dnsp` exactly one of EM's distributors, and one
  that serves the state.
- **Retailer:** the AER's CDR brand name (UTA's `scripts/eme_brands.json`, needs `--uta-repo`; with a "did you mean"),
  except files in `legacy_retailer_names`.
- **Warnings:** an enabled slot with rate 0 outside the free window; supply charge 0.

## Rules for working on this
- energy-manager-tariffs has no licence: never copy its plan files into energy-tariff-assistant (GPL-3.0). Reading
  them to compare is fine.
- Never push or open a PR on any repo (the fork, upstream, UTA) without Justin's approval.
- Nothing may depend on being in the fork: no fork URLs in the page, README, scripts or workflow.
- Change a rule here and in the script together. When a rule changes, re-run the whole library and compare the
  totals in `CLAUDE-TODO.md` (status line) and the CovaU Solar Max check below.
- **Checks after any change:**
  - `ruff check .` and `python3 -m pytest -q` pass; a new check in `check_catalogue.py` gets a test in `tests/`.
  - `python3 scripts/check_catalogue.py --uta-repo ../Utility-Tariff-Assistant` and upstream's
    `python3 scripts/validate_tariffs.py` pass on `tariffs/`, and on `_build/tariffs/` after a `--convert` build
    (`--tariffs`).
  - Every output passes EM's 24-hour import and export check (no gaps, no overlaps).
  - No duplicate labels or file names.
  - The converted `NSW/CovaU-SolarMaxTOU-COV1117612MRE3-NSW-EssentialEnergy-20260701.json` matches the hand-made
    `CovaU-SolarMaxTOU-NSW-EssentialEnergy-20260701.json` (v1, upstream `main`) in every enabled import slot and
    in the feed-in times and rates. By design it differs in export 1: `tiered` (30 kWh, then $0.05) with battery
    export off (15c < $0.20), where the hand-made file has a fixed 30 kWh cap with battery export on. Free import:
    50 kWh, then 0.27478 (as the developer's v2 hand-made file).
