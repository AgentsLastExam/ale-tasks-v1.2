# Mota reference asset audit

Frozen v1.1 revision `c53bb8d57a8cb456db207377a9901bcefb364ec1` scores
the contents of the task's staged `reference` directory. The frozen
`baked_in_sandbox` provider decrypts the task's protected `reference.7z` and
normalizes its contents into that directory. The read-only original Windows
data volume contains `agenthle/other/mota_exploration/mota_24_ez/reference.7z`
(18,823,441 bytes; SHA-256
`2f641afc208ec640b939549de1a932d91c950f6eab455a578be733dab41f88c4`).
Using the configured archive password, py7zr 1.1.4 listed exactly three regular
files and streamed their decrypted contents into SHA-256 sinks. Their lengths
and hashes matched the following table; no other archive members were present.
The password was read into memory and was not copied or printed.

The earlier `v11-tasks` cache has precisely these files in both
`verify/assets/reference` and `oracle/assets/reference`. Each pair also matches
the retained oracle output from Windows QEMU `validate-40ef7072`:

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `1.png` | 6,743,911 | `5ca6e5b2831dca6b02b4d8e4c2f26eabefd090fb741080adb4f1bd2a487e1660` |
| `2.png` | 5,168,991 | `9f753ffd522eda0b21f9a2db49cbd5390c17802faaeffa0ae630d7da0d16a904` |
| `3.png` | 6,910,234 | `ea9577cba606b71bade2b25678240e74f8c5c58803216522832b09d82fe4a80e` |

That historical test recorded untouched/oracle scores of 0/1, but its lock
does not enumerate verifier asset hashes. The independent archive check now
establishes both the identity and completeness of these historical files. The
existing migration documentation notes a reference labeling defect that must
remain unchanged for fidelity.

The task-local `materialize_assets.py` reconstructs both asset trees from that
exact archive and checks every member and hash before installation. The original
archive can be supplied as `ALE_MOTA_REFERENCE_ARCHIVE` and the password as
`ALE_REFERENCE_ARCHIVE_PASSWORD`. Reconstruction was exercised in an isolated
data-disk copy and both trees matched the earlier local copies.

The six files were published to private HF [draft #109](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/109)
at immutable revision `5f02bd0cac5f51adffd42edeb6917e0ec941a4e2`. The HF
account was `Chennzi`, the dataset was private, and the asset commit's author
and committer were Weichen Zhang. A clean ALE pull at that revision contained
exactly those six paths, each with the expected SHA-256 and no executable bits.
No merge to dataset main was performed. Final shared Windows image and
same-revision QEMU validation remain outstanding.
