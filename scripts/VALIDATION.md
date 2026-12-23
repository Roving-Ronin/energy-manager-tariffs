# Tariff catalogue validation

The **Validate tariff catalogue** GitHub Actions workflow runs on pull
requests and pushes to main-v2. It checks the entire catalogue, then reports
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

Validation does not verify the retailer's actual rates, eligibility, terms
or other charges. Check the source before merging new or updated tariffs.
No catalogue files are generated or altered by this workflow. No credentials
or live Energy Manager installation are needed.
