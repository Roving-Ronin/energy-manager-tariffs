# CLAUDE-TODO.md: ETA to Energy Manager plan conversion

Planned and waiting work. Add a dated status line as items move; remove an item once it's done.

## Status
- 2026-12-04: prototype `eta_to_em.py` runs over the whole library. Residential plans without a controlled load:
  **1,586** (2,889 controlled-load plans skipped). Faithful **673**, converted with a real loss **760**, unsupported
  **153**. All 1,433 converted files pass EM's 24-hour check; labels unique; Covau Solar Max (Essential) matches
  the hand-made file.
- Losses: weekends differ 319, seasonal windows 254, stepped feed-in without a cap 181, import block tiers ~135,
  rate after a free-period cap 85.
- 2026-12-04: `build_em_catalogue.py` writes EM's `index.json` and the plan browser (`site/`); preview checked
  with no console errors. Plan browser has the postcode lookup (ETA's postcode table and `excluded_postcodes`).
- 2026-12-04: lives in Roving-Ronin/energy-manager-tariffs (`scripts/`, `site/`), branch `plan-library-browser`,
  with `.github/workflows/pages.yaml` to publish the browser. `tariffs/` unchanged.
- Unsupported: more than 3 export windows 76, WA networks (Horizon Power 74, Western Power 3) 77.

## To confirm with the EM developer
- **Does the export cap stop solar exports too, or only battery exports?** The battery-export-window rule assumes
  it costs little either way because those windows are evenings. If it stops solar too, midday capped windows
  that still pay after the cap must stay uncapped (current rule already does that).
- **Free-period cap (`other_free_kwh` + `other_free_import_limit`):** after the cap, which rate does EM assume, and
  does it stop force-importing? ETA plans give the after-cap rate (e.g. GloBird FOUR4FREE $0.22); EM has no field.
- **Is `export_N_kwh` ignored when `export_N_limit` is off?** The converter writes 0 there to be safe.
- **Weekend and seasonal plans:** would EM take more than one file per plan (e.g. "…- Summer", "…- Winter"), or a
  weekday/weekend split in a future format version?
- **Catalogue size:** about 500-650 residential plans per network in NSW and QLD land in one dropdown. Is that
  workable in EM, or should the index be split (by retailer) or trimmed (current plans only)?
- **Grid-charge spread ($0.15) and battery-export minimum ($0.12):** sensible defaults, or does EM's server already
  apply its own thresholds so these should be set more permissively?

## Planned
- **Turn on GitHub Pages** (Settings → Pages → Source: GitHub Actions) after the PR merges, then run the Plan
  browser workflow once by hand. Link the browser from EM's tariff import help.
- **Current plans only:** skip plans with `effective_to` in the past and plans superseded by a newer version
  (same `plan_id` + dnsp + `feed_in_option`); keep the newest.
- **Tests:** pytest with a few fixture plans: flat, TOU, TOU + free capped, stepped feed-in, premium evening
  window, weekend-different, seasonal, 4-window export (unsupported). Check the 24-hour rule in every test.
- **Plan browser: compare plans** (pick 2-3 and see their timelines and rates side by side).
- **Ask the EM developer: postcodes in EM?** EM lists every plan on the chosen distributor. Adding
  `excluded_postcodes` to `index.json` (EM ignores unknown keys) and a postcode helper in EM would let its list
  match the browser's.
- **Plan browser: download** works on GitHub Pages; the claude.ai preview blocks downloads, so it can't be tested
  there.
- **Catalogue workflow:** when the generated `tariffs/` is wanted, regenerate on plan changes in ETA (or weekly)
  and open a PR with the changed files and a summary of the report. PR, not a push to main. (The browser already
  rebuilds daily from ETA's `main`.)
- **Hand-made plans:** keep the 17 hand-made files when the generated catalogue lands (prefer hand-made where both
  exist?), or replace them. Justin to decide.
- **Report the loss in EM:** EM files have no notes field. Consider a `notes` key in the index (EM's `Validate`
  ignores extra index keys) so users can see "weekday schedule used" etc.

## Decided
Decisions and their reasons are in `CLAUDE.md` (Decisions). Record new ones there, not here.
