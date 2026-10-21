# Finance Windows verifier assets

`ar_full_300` and `ar_full_1500` use the same staged verifier runtime ZIP,
SHA-256 `33f8f4386dae7d2d6b066d9aaa50b7d0c1e19fa3c116c74319f6656d2f25e552`.
Its historical QEMU use is not established. Both QEMU records only establish
that untouched outputs scored zero, not that this ZIP was used or that an
oracle succeeds.

Both staged `data_samples.json` and `file_manifest.json` files match byte for
byte the protected references recovered from the corresponding original
Windows archives. The Windows archive bytes have SHA-256
`492977c4fc4d84ecb850bab57a10169101467514ad45800027555b2e55d5b712`
and `303fba7cc8d991ef8faf4cc3348d8669e171676ef761d370fe237aab3b3044a5`,
respectively; these differ from the encrypted source-object hashes recorded in
the [recovery report](finance-report-recovery.md), although the decrypted
reference contents match. Reference-derived spreadsheets have passed the
original 50-point data component, but they are only partial oracle candidates:
the exact 300 and 1,500 PDF files needed by the original file checks are not
available. Eight previously recovered samples were tested and discarded; this
does not demonstrate recovery of the full set. Do not use a partial oracle as
a full-score fixture.

Eight official PyPI wheels, named and SHA-256 pinned in
[`build_finance_windows_runtime.py`](../runtime/build_finance_windows_runtime.py),
have been downloaded and validated. All 3,989 wheel members were compared to
the staged ZIP using individual SHA-256 hashes: 3,981 match, and the eight
different members are installer-modified `dist-info/RECORD` files. The staged
ZIP additionally contains 19 installer-created files, including two command
scripts, installer markers and a lock file. The pinned numpy and pandas wheels
target CPython 3.12 on Windows x64, matching `verify/run.ps1`'s interpreter.

For an offline deterministic candidate, download exactly those eight official
wheels into `$WHEEL_DIR`, then run:

```sh
python3 migration/v1.1/runtime/build_finance_windows_runtime.py \
  --wheel-dir "$WHEEL_DIR" --output "$OUTPUT_ZIP"
python3 migration/v1.1/tests/test_finance_windows_runtime.py
```

The builder verifies each complete wheel hash, rejects unsafe or duplicate
paths, fixes ZIP timestamps and file modes, stores uncompressed members and
refuses to overwrite an existing output. Two independent builds produced
83,981,760-byte ZIPs with SHA-256
`c0d33ef06b47189b5bf57d56ba3a84a0d68e77678138856ccec17404c63d9b7c`;
their member comparison and ZIP CRC test passed. The ZIP intentionally
contains original wheel RECORD files and excludes installer-generated files;
its bytes are not the historical ZIP. Test the reconstructed ZIP with the
actual Windows verifier before treating it as an operational runtime. No
private asset draft is claimed by this report.
