# Cailian Road variant-0 native receipt probe

The original native Road evaluator and ALE wrapper were compared with synthetic
native verifier receipts. With `ale_verify` installed, run:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 migration/v1.1/tests/cailian_native_receipt_probe.py \
  --source-repo "$V11_SOURCE_REPO"
```

The probe extracts the original scoring and evaluator functions from frozen
commit `c53bb8d57a8cb456db207377a9901bcefb364ec1`, calls them using a simulated
native command, and calls ALE's `verify.main()` with a simulated systemd run
and actual ALE record writing. Positive, native-error, missing sample, and
nonfinite sample receipts scored 1, 0, 0, and 0 in both. This establishes the
comparison for these synthetic receipt cases only; it does not run the native
FreeCAD/Road adapter, systemd, a VM, or actual task output and does not verify
the final shared image. No task code was changed by this comparison.
