# Metabase variant-0 historical metrics comparison

A retained historical Codex/Astra-high variant-0 run reported score 1.0. Its
small SQL export contains one row whose `dashboard_metrics` field is JSON text.
This intermediate export is not the retained final submission. The comparison
extracts that field and uses the frozen original evaluator and ALE verifier
against the original reference.

With `ale_verify` installed, run:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 migration/v1.1/tests/metabase_historical_metrics_probe.py \
  --source-repo "$V11_SOURCE_REPO" --metrics "$METABASE_SQL_EXPORT" \
  --reference "$METABASE_REFERENCE"
```

The historical export SHA-256 is
`d6d963dd9a482c30e36fb48562f0120cc1503b9edccacb9a64b23a39c447fcad`;
the extracted JSON text is
`0006c19f2c86a711248d068567a3cc4abe68c0924fb516f668b792b5b4964f72`;
and the reference is
`8f46a498c825347d08273ba0d18c1ae9b29a1225519d6deebea120f02d997af9`.
The original and ALE both scored the extracted intermediate 1.0, the same
intermediate with total revenue set to zero 0.9091, and a missing output 0.0.

The test reads the original evaluator and scorer from the fixed Git commit,
verifies the migrated scorer bytes match, simulates original file transport,
and uses the real ALE verification writer. It does not run Metabase, Windows,
the full historical workflow, or the final shared image. The score agreement
for this intermediate does not prove that the final historical deliverable was
identical to it.
