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
original 50-point data component. At the time of this audit, the PDFs needed by
the file checks were unavailable. All 300 PDFs have since been recovered and
checked locally; 1,500-report recovery is ongoing. See the
[recovery update](finance-report-recovery.md). A candidate oracle is not a
validated full-score fixture until the Windows scorer has run.

The following are the exact proposed task-relative files for a **partial**
private draft. All modes should be non-executable. The two runtime entries are
the same reconstructed file, so the listed total counts it twice. Private
drafts #117 and #118 were published and clean-pulled at revisions
`60b3829745df5b3b327b2a9cebec904b5f0b661d` and
`066c8fe7970fad301f8edb0fbdb0c4039ea647ce`; all eight file hashes and
executable bits matched. These drafts do not include PDFs.

| Task | Task-relative path | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| `ar_full_300` | `verify/assets/data_samples.json` | 103282 | `d00142961660372f998b4f5cba432ea88a367bb38de003a64a3afdb64af985ad` |
| `ar_full_300` | `verify/assets/file_manifest.json` | 68221 | `a351e73c7d30922f01c5821689eafdc60584be47a20d4f96997a0bd25d6f1348` |
| `ar_full_300` | `verify/assets/python_pkgs.zip` | 83981760 | `c0d33ef06b47189b5bf57d56ba3a84a0d68e77678138856ccec17404c63d9b7c` |
| `ar_full_300` | `oracle/assets/final_dataset.xlsx` | 21569 | `ccd5e532a058bf847b0f080c2b71f8148cec2808df4ff93c45e5168239ab8c07` |
| `ar_full_1500` | `verify/assets/data_samples.json` | 172839 | `08cdfd3ad281ef0887968b3ba138b5420828dfb07c1e74d3c8cdd3cfc34df8b4` |
| `ar_full_1500` | `verify/assets/file_manifest.json` | 339409 | `a4ab2e1ac9d66df8e2a4072b9e5db032cc833bf60eb332f0df17a596f6b38374` |
| `ar_full_1500` | `verify/assets/python_pkgs.zip` | 83981760 | `c0d33ef06b47189b5bf57d56ba3a84a0d68e77678138856ccec17404c63d9b7c` |
| `ar_full_1500` | `oracle/assets/final_dataset.xlsx` | 33807 | `9cacd15b46a7243ab5d0780fb05442872552f1dd3e19a5dd754d1b21f065e535` |

There are four files and 84,174,832 bytes for 300, four files and 84,527,815
bytes for 1500, and eight files and 168,702,647 bytes in total. The spreadsheets
are existing reference-derived partial candidates: a reproducible spreadsheet
generator has not been established. The 1,500-report oracle still exits with
an explicit error. The 300-report oracle has an untested candidate that also
needs the separately packaged PDFs, which are absent from draft #117. They were
added to private draft #121 at `ff50529a39c672f296e1951701ca028f0709ba1b`;
all five files and executable bits matched after a clean ALE pull. The
regenerated runtime and oracle have not been verified in Windows QEMU.

An authenticated recursive listing of both task-specific v1.1 release prefixes
found only the file list, encrypted reference, and, for the 300-report task,
two launchers; neither prefix contains a PDF. The existing Windows data volume
was also checked at the two exact task `base` directories and contained no
output or downloads directory. This does not rule out copies elsewhere. The
frozen task descriptions instruct the agent to download the reports from East
Money, rather than supplying those PDFs as inputs.

The [recovery aid](../runtime/recover_finance_reports.py) is the bounded next
step: place each pinned list and private manifest in a protected location and
choose an isolated output directory with sufficient capacity. Run `--help` for
its SHA-256, per-file `--only`, request, transfer and delay options. Each
candidate must have a PDF signature and match the manifest's size and MD5;
matching existing files can be resumed, and mismatches are never overwritten.
The two corpora require at least 9,556,143,487 bytes combined before staging
overhead. Full recovery still requires the remaining 1,500-report corpus and
positive Windows verifier runs; alternate sources may be needed for documents
not found in East Money's catalog. Do not expose the manifest or recovered
oracle assets to the agent or commit them to Git.

A bounded single-thread pilot independently selected ten new names from each
list at evenly spaced positions (index 1 and each subsequent tenth of the
list), excluding two previously tested first entries. It recovered 10/10 for
300 and 10/10 for 1500, then independently rechecked every saved file's size
and MD5. Outputs totaled 47,204,162 and 41,472,640 bytes respectively; the
whole 20-file run took 114.12 seconds with a one-second delay per request,
at most 15 requests and 64 MiB of PDF transfer per selection. No failures were
observed in this sample. These nonrandom selections included 19 annual reports
and one prospectus, so they do not establish completeness or performance for
the 1,780 untested files, especially rare prospectus variants. At the observed
mean rate, 1,800 files would take roughly 2.9 hours, excluding long-tail
failures, retries, storage-pressure waits, bandwidth changes and final checks;
9.56 GB of verified PDFs is a lower bound on storage and transfer. The pilot
used temporary storage and is not a published oracle.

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
actual Windows verifier before treating it as an operational runtime.
Publication of the partial drafts does not establish that validation.
