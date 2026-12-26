# Tariff catalogue validation

The **Validate tariff catalogue** GitHub Actions workflow runs on pull
requests and pushes to main-v2 and main-v3. It checks the entire catalogue, then reports
errors (failure) and warnings (review only). To run locally from the repository
root, with Python 3 and no extra dependencies:

```sh
python3 -m unittest discover -s scripts -p 'test_validate_tariffs.py'
python3 scripts/validate_tariffs.py
```

The checks follow the public Energy Manager v2 tariff importer, helper
ranges and Custom tariff validator. They cover JSON parsing (including
duplicate keys), required entities, types and limits, supported export
allowances, index/file consistency, state folders and distributor
assignments, duplicate entries, and complete 24-hour import and feed-in
coverage without overlap. Equal enabled start/end times mean all day;
overnight periods wrap midnight. Zero excess rates and a zero fixed export
cap are valid. Negative excess export rates are allowed within the helper
range. Unusual prices, older dates, metadata discrepancies and non-five-
minute boundaries are warnings for maintainer review.

A v3 catalogue (index version 3, main-v3) holds v2 and v3 plans; each
index entry gives its file's `version`. A v3 plan carries `import_periods`
and `export_periods`; each period may list `days` (mon to sun) and `months`
(1 to 12), and applies every day or all year without them (empty lists are
errors). The same ranges apply per period, a free period's tariff is 0 with
an optional `import_limit_kwh`, and periods sharing an `allowance_group`
must have one allowance. Import and feed-in coverage is checked for every
weekday in every month; a wrapping period belongs to the day it starts on,
so its part after midnight counts on the next day. Errors name the days or
months that fail.

Validation does not verify the retailer's actual rates, eligibility, terms
or other charges. Check the source before merging new or updated tariffs.
No catalogue files are generated or altered by this workflow. No credentials
or live Energy Manager installation are needed.
