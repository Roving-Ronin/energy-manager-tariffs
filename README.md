# Energy Manager tariff templates — v2

This branch is for Energy Manager 2.2+ only. Legacy clients use the original `main` branch.

Catalogue and tariff file versions are 2. All existing entity keys remain required. Each export period N (1–3) adds:

- `input_select.other_export_N_limit_type`: `none`, `fixed`, or `tiered`.
- `input_number.other_export_N_excess_tariff`: AUD/kWh, including zero.
- `input_select.other_export_N_limit_reset`: `local_day` or `billing_period_daily_average` (reserved; not supported by the first daily-only implementation).

`input_boolean.other_export_N_limit` is true only for fixed caps. `input_number.other_export_N_kwh` is the fixed cap or primary tier allowance. Tiered allowances count all grid exports during the configured window and reset at local midnight; exhaustion changes the rate, not the physical export limit. Do not publish billing-period definitions until supported end to end. Existing plans migrated without changing rates or limits.

## Catalogue layout

`tariffs/index.json` is the single catalogue index. Individual plan files are stored in state subfolders, e.g. `tariffs/QLD/AGL-BatteryRewards-QLD-Energex-20260701.json`. The corresponding `file` value is `QLD/AGL-BatteryRewards-QLD-Energex-20260701.json`. Use the plan's uppercase state code (`ACT`, `NSW`, `QLD`, `SA`, `TAS`, `VIC`); do not add flat plan definitions to this branch.
