# EGT710 reference and Windows runtime provenance

The frozen v1.1 task at commit `c53bb8d57a8cb456db207377a9901bcefb364ec1`
uses `reference/reference.csv` and its evaluator-side Windows Python
installation to score `submission.csv` by chemical identity and numeric
values. The migrated verifier uses Python 3.12 with a staged package ZIP;
the solver does not receive either reference or packages.

An earlier retained extraction log identifies the task's original protected
Windows `table1/reference.7z`, 34,691,412 bytes, with 2,013 files. Its extracted
`reference.csv` is 597 bytes, SHA-256
`bb90e3ffdb1523f9e66bf4eed054a60befc1cbce65d4796c00945111889f94f1`.
It is byte-identical to both the earlier verifier reference and oracle
submission. The archived Windows validation `validate-b8b20fc6` reports
untouched 0 and oracle 1. Its dirty lock lacks verifier asset hashes, so it
cannot by itself authenticate the ZIP used in that validation. The original
archive is not currently mounted; the retained extraction log alone does not
provide its hash or prove the extracted files are unmodified.

The public v1.1 release has a separate encrypted `table1/reference.7z`, object
generation `1789838870870702`, 34,691,012 bytes, CRC32C `peUUUg==`, MD5
`ToMIEWVkzd5rfLY74yvQrg==`. Its size differs from the historical Windows
archive. Its SHA-256 is
`b94beda6d80878c411f8f296c7d54215b1eb3f32963da065f3a058060db89ae2`.
Using the authorized reference key, a streamed extraction produced a
597-byte `reference.csv` with the same SHA-256 as the retained original. The
2,003 Windows runtime members were compared individually by SHA-256 against
the authenticated Lenacapavir runtime: 2,002 match; the sole difference is
the NumPy RECORD described below. The public and historical Windows archive
containers remain distinct; this does not authenticate every member of the
historical Windows archive.

The retained extracted Windows `site-packages` has 2,003 regular files,
including NumPy 2.4.4, RDKit 2025.9.6 and Pillow 12.2.0; each package's WHEEL
metadata specifies `cp312-cp312-win_amd64`. The earlier verifier ZIP has the
same 2,003 names and uncompressed sizes. Its metadata files match the retained
extraction. The ZIP has the same member names, sizes and CRCs as the separately
authenticated Lenacapavir runtime, except `numpy-2.4.4.dist-info/RECORD`.
The retained EGT710 RECORD has SHA-256
`b2b745ccf1127404c9d78bc42a758761d251ece981ba5a67140a76572275eac2`,
while Lenacapavir's original RECORD has SHA-256
`24d63451b047c0d9546052c5f03f860f8324d1df5b77b0033b51d94903428698`.
As documented in `lenacapavir-runtime-audit.md`, the two RECORD lines that
differ describe NumPy executable scripts outside the staged ZIP. This name,
size and CRC comparison is not a cryptographic member-by-member comparison;
the old EGT710 ZIP remains unauthenticated.

`verify/materialize_assets.py` pins the public encrypted archive SHA, the
reference CSV SHA and the 2,003-member manifest, then streams its Windows
site-packages into a private fixed-metadata ZIP. It verifies each emitted
member against its extracted source and copies the authenticated reference to
the oracle and verifier. The password is read from the environment and passed
to 7z over stdin. The materializer refuses existing output paths and does not
write any secret to its output. A temporary-directory build produced:

- `verify/assets/python_pkgs.zip`: 43,548,541 bytes, SHA-256
  `2ab174da59e3eb28c36919349dfa81a3c2479a63672010f710160148e0f3d8fe`.
- `verify/assets/reference.csv` and `oracle/assets/submission.csv`: 597 bytes
  each, SHA-256 `bb90e3ffdb1523f9e66bf4eed054a60befc1cbce65d4796c00945111889f94f1`.

ZIP bytes can vary by Python/zlib version. Run the small overwrite test with
`python3 -m unittest discover -s tasks/physical_sciences/egt710_table1_smiles_extraction/verify/tests`.
The three assets were published to private draft #116 at revision
`b5f08a8617a5f898e273443c56329a1efcb76faf` and clean-pulled with matching
SHA-256 values and executable bits. The rebuilt package has not been tested
in Windows; fresh Windows validation is still required. Official wheel
payloads have not been independently checked; the package provenance is the
pinned original protected archive.
