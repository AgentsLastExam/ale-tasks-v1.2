# Data Pipeline ETL

Build a clean star-schema SQLite warehouse from the staged messy source files.

You must produce these three deliverable files at the writable output-directory root:

1. `warehouse.db`
2. `data_quality_report.json`
3. `warehouse_summary.json`

Input files:

- `raw_transactions/transactions_2024_01.csv` through `transactions_2024_06.csv`
- `raw_corrections/transaction_corrections.csv`
- `raw_customers/customers.json`
- `raw_products/product_catalog.tsv`
- `target_schema_spec.json`
- `output_contract.json`

`transaction_corrections.csv` is a later batch from the source system: corrected records of exported
transactions and records of transactions the monthly files missed. Each of its records supersedes every
earlier record with the same `transaction_id`, and the warehouse holds the transactions as corrected.

Required transformation rules:

1. Read all six monthly transaction CSVs and concatenate them while handling schema drift.
2. Fill missing transaction columns as follows before loading:
   - `discount_pct` -> `0.0`
   - `channel` -> `"unknown"`
3. Deduplicate transactions by `transaction_id`, keeping the first occurrence.
4. Drop transaction rows where `quantity` or `unit_price` is missing.
5. Parse timestamps into a consistent machine-readable form before deriving `date_key`.
6. Recompute `total_amount = quantity * unit_price * (1 - discount_pct)`.
7. Map null transaction `customer_id` values to a synthetic `Unknown Customer` dimension row:
   - `customer_id = 0`
   - `name = "Unknown Customer"`
   - `segment = "unknown"`
   - `country_code = "XX"`
8. Keep the ghost customers `501..519` in `dim_customers` with standardized fallbacks (`segment = "unknown"`, `country_code = "XX"`). Use consistent placeholders or missing values for absent names and emails as described in the schema. Do not invent personal details.
9. Standardize customer countries to 2-character codes:
   - `US`, `GB`, `CA`, `DE`
   - unresolved or missing -> `XX`
10. Standardize supplier names to canonical spellings such as `Supplier A`. Placeholder or discontinued supplier rows may remain missing if your final warehouse and sidecars represent them truthfully.
11. Normalize `is_active` to SQLite-compatible booleans (`0` or `1`).
12. Handle empty product categories consistently. A specific fill label is not required, but your `warehouse_summary.json` and `data_quality_report.json` must stay truthful to the warehouse you actually build.
13. Assign a unique, non-NULL integral key to each member of each customer and product dimension, including members without transactions. Use separate surrogate key columns; numbering is up to you.
14. Build `dim_dates` for exactly `2024-01-01` through `2024-06-30` inclusive, one row per day.
15. Ensure every fact row resolves to valid customer, product, and date dimension keys.

Output rules:

- Write a self-contained SQLite database named `warehouse.db`. Numeric fields must be queryable as numbers, not text. The schema allows generated columns.
- Submit all three as regular files within the size limits in `output_contract.json`. Missing or invalid JSON forfeits the joint report credit, not the warehouse credit.
- Write `data_quality_report.json` and `warehouse_summary.json` using the required keys and value types in `output_contract.json`.
- Keep the JSON sidecars truthful to the actual contents of `warehouse.db`.
- Do not modify files under `input/`.
