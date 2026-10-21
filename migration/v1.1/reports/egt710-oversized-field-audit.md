# EGT710 oversized CSV field

The migrated `verify_submission.py` is byte-for-byte identical to the scorer in
frozen revision `c53bb8d57a8cb456db207377a9901bcefb364ec1`. A submitted CSV
with a 131,073-character field exceeds Python's default CSV field limit. The
frozen scorer emits `score: 0.0` with an `unexpected_error:Error:field larger
than field limit (...)` reason, and the frozen task returns that score. The
migrated wrapper previously raised an evaluator error for this response. The
frozen entrypoint also returns the JSON score for other `unexpected_error`
reasons; the migrated wrapper now follows that behavior. This can convert a
scorer-reported infrastructure error into a zero, as in the original release.

Run `python3 migration/v1.1/tests/egt710_oversized_field_probe.py` from the
repository root. It loads the scorer directly from the frozen Git revision,
checks its byte equality with the migrated file, and exercises the scorer and
wrapper on synthetic CSVs. A stub stands in for RDKit because CSV parsing fails
before chemistry is used; the probe does not validate chemical comparisons. It
also checks that a simulated unrelated error payload returns zero.

The earlier local staging contains two 597-byte CSVs and a 42 MiB Windows
Python package archive. The recorded historical QEMU oracle scored 1, but the
existing record does not establish the exact identity and provenance of the
staged archive. A later authenticated asset draft and its limitations are
described in `egt710-asset-provenance-audit.md`. A published shared image and
validation of this change in a real Windows verifier remain outstanding.
