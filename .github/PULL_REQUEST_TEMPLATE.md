<!--- Adding a plan? The Plan submission issue form does all of this for you: it builds the file and index entry
from an Energy Manager export, checks them and opens the pull request. See CONTRIBUTING.md. -->

## What's changed

<!--- Which plans are added or updated, or what else changes. -->

## Plans added or updated

- [ ] Exported from Energy Manager 2.2 or later (its Export button, `"version": 2`), not typed by hand, and targets `main-v2`
- [ ] Feed-in limits follow the v2 rules: `fixed` (limit switch on, cap in kWh), `tiered` (switch off, allowance and excess rate) or `none`
- [ ] Rates are in dollars per kWh including GST (e.g. 0.3245, not 32.45), supply in dollars a day
- [ ] A residential plan, without a controlled load
- [ ] The file name, `name` and `index.json` entry follow `{Retailer} - {Plan} - {State} - {Network} - {YYYY-MM-DD}`,
      with the retailer as on Energy Made Easy and the network as Energy Manager lists it
- [ ] Nothing is left from the export template (`x`, `202x-xx-xx`, `xx:xx:xx`)
- [ ] The **Check Plans** workflow passes (or run `python3 scripts/check_catalogue.py` yourself)

## Source

<!--- Where the rates came from: the retailer's Basic Plan Information Document, Energy Made Easy, a bill. -->
