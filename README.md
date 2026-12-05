# energy-manager-tariffs
Energy Manager Tariff Templates

## Plan library

**Browse the plans:** https://ha-energymanager.github.io/energy-manager-tariffs/ (this repo's GitHub Pages site)

The plan library shows the plans in this catalogue (`tariffs/index.json`), the list Energy Manager offers under
*Available Electricity Plan*:

- Filter by postcode, state, network, retailer and features (free window, grid charging, battery export window,
  export cap), or search by plan name.
- Each plan shows its peak, shoulder, off-peak, free and feed-in times on a 24-hour timeline, its rates, and the
  battery settings it starts with, with the label to choose in Energy Manager (Copy).
- Every plan is checked against Energy Manager's rule that import and feed-in times each cover the whole day once.

To use a plan: set your *Electricity Distributor* in Energy Manager, press *Refresh Electricity Plans*, choose the
plan's label in *Available Electricity Plan*, then press *Import Selected Electricity Plan*.

## Where the plans come from

Most plans are converted each week from the [Energy Tariff Assistant](https://github.com/Roving-Ronin/energy-tariff-assistant)
library, which imports retailers' published plans from Energy Made Easy (the AER's CDR data):
`.github/workflows/import-eta.yaml` runs `scripts/import_eta.py` and opens a pull request with what changed. Residential
plans without a controlled load are included, with battery settings worked out from each plan's rates; plans that
have ended drop out. A few plans were made by hand in Energy Manager and are kept where the library doesn't have
them.

## Adding a plan

Most plans arrive from the library each week, so check the plan browser first.

Export the plan from Energy Manager, then open a new issue with the **Plan submission** form and paste the export.
A workflow builds the plan file and its `index.json` entry, checks it, and opens a pull request (or comments on the
issue with what to fix). Every change to `tariffs/` is checked by `.github/workflows/check-plans.yaml`: Energy
Manager's format and ranges, 24-hour coverage, no leftover template values (`x`, `202x-…`), names and labels that
match, Energy Manager's network names and the AER's retailer names. See [CONTRIBUTING.md](CONTRIBUTING.md).

The page is built by `scripts/build_em_catalogue.py` and published by `.github/workflows/pages.yaml` whenever
`tariffs/` changes. The postcode lookup comes from the
[Energy Tariff Assistant](https://github.com/Roving-Ronin/energy-tariff-assistant) library.

```bash
python3 scripts/build_em_catalogue.py --eta-repo ../energy-tariff-assistant --out _build
python3 -m http.server -d _build/site 8000
```

`scripts/eta_to_em.py` can also convert the Energy Tariff Assistant's residential plans to Energy Manager's format
(`--convert`); that isn't switched on yet. The rules are in [CLAUDE.md](CLAUDE.md).
