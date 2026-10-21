# SaaS one-pager asset audit

The frozen v1.1 task uses `base`, and its protected `reference.7z` from the
read-only original Windows data volume is 1,158,512 bytes, SHA-256
`842d40353c7c1e3d14fedb9832fc85c962e1a881c448f304e5c39363cb0204c2`.
Decryption with the configured password found exactly nine regular members;
their individual SHA-256 values and paths are pinned in the task-local
`materialize_assets.py`. All nine matched the previously staged verifier
files. The two staged oracle files match the corresponding original references.
The password was used in memory and was neither printed nor copied.

The 15,440,189-byte historical `python_pkgs.zip` has SHA-256
`5698bbcb0b43523bcbf7ac419d6a71c0e33b4859230462a7a0179e761b9fb585`.
Its contents were checked against the official NumPy 2.1.3 and Pillow 11.1.0
CPython 3.12 Windows wheels: all wheel files matched except the installed RECORD
metadata. All 959 hashes in those installed RECORDs matched, and the only
unrecorded file was an empty `.lock`.

The materializer reconstructs the verifier package from those SHA-256-pinned
official wheels, plus the nine pinned archive members and two reference-copy
fixture files. Its rebuilt zip has SHA-256
`dba92fb2a8ddcfbb03c198d52cd6719c789eb90757333842c9121b29548939e7` in
the isolated test; wheel contents except RECORD matched the old installed
bundle. All 12 resulting task assets were non-executable. The rebuilt bundle
has not been validated in Windows.

**The reference-copy fixture is not a full-score oracle.** Historical scripted
all-yes and all-no visual responses scored 0.9695 and 0.5695 respectively;
the fixture misses a text item and a KPI label. One live judge comparison on
a separately reconstructed candidate matched between the two protocols, but
it skipped the unavailable input-image anti-copy gate. Broader judge equivalence,
a full-score oracle, complete QEMU validation, and the final shared Windows image
remain open.

Private [draft #114](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/114)
at `d6df5e91c219ef8c808464d55b769cd8e1b70496` contains the 12 files.
A clean pull matched all file hashes and non-executable bits. The draft was
not merged into the dataset's main branch.

A historically scored full-credit candidate and the limits of its later
reconstruction are documented in [the historical oracle audit](saas-onepager-historical-oracle-audit.md).
