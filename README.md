# energy-manager-tariffs
Energy Manager Tariff Templates

## Plan library

**Browse the plans:** https://roving-ronin.github.io/energy-manager-tariffs/

The plan library converts the Australian residential plans in the
[Energy Tariff Assistant](https://github.com/Roving-Ronin/energy-tariff-assistant) library (from Energy Made Easy)
into Energy Manager's custom tariff format, and shows them in a browser:

- Filter by postcode, state, network, retailer and features (free window, grid charging, battery export window,
  export cap), or search by plan name or ID.
- Each plan shows its peak, shoulder, off-peak, free and feed-in times on a 24-hour timeline, the battery settings
  it starts with, and anything Energy Manager can't hold (weekend or seasonal times, stepped feed-in, block rates).
- Copy the plan's label to pick it in Energy Manager, or download its Energy Manager file.

Plans with a controlled load, business plans and WA plans aren't included. How plans are converted is on the
browser's *How plans are converted* page and in [CLAUDE.md](CLAUDE.md).

The hand-made plans in `tariffs/` are unchanged; the converted catalogue is built by
`scripts/build_em_catalogue.py` and isn't committed here yet.

```bash
python3 scripts/build_em_catalogue.py --eta-repo ../energy-tariff-assistant --out _build
python3 -m http.server -d _build/site 8000
```
