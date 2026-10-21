# QM9 reference and Windows runtime

The encrypted v1.1 `physical_sciences/qm9_mmff94_forcefield_survey_1/base/reference.7z`
is 420,576 bytes, SHA-256
`0672086c781050497f702c086c10004ee7e6f14d9c3d46738ea34d43b08748bb`.
Its ten reference files match the previous local verifier assets, oracle assets,
and the ten retained oracle output files in Windows QEMU run `validate-9d5ef3a6`.
That earlier run scored untouched/oracle 0/1, but used unpinned local assets,
an earlier wrapper and a provisional VM. It does not validate the rebuilt
runtime or final shared image. The two setup inputs match their source blobs in
frozen commit `c53bb8d57a8cb456db207377a9901bcefb364ec1`.

The previous Windows verifier ZIP contained NumPy 2.2.6, Pillow 13.0.0 and
RDKit 2026.3.1. Comparing its contents with the three official CPython 3.12
Windows wheels found all 1,962 wheel members present: 1,959 byte-identical and
three differing `RECORD` files. The ZIP additionally contained nine installer
files, scripts or caches; it was not authenticated by the earlier QEMU lock.
The reconstruction uses only wheel members, including the original wheel
`RECORD` files. Each source URL and SHA-256 is pinned in
`verify/runtime_sources.json`.

`verify/materialize_assets.py` takes the release archive, wheel cache, frozen
source checkout and a destination task directory. It verifies source hashes,
checks archive member paths, independently stages the ten protected files in
both verifier and oracle, copies the two source inputs and builds the Windows
runtime ZIP. The password is read from `ALE_REFERENCE_ARCHIVE_PASSWORD` and
passed to 7z on standard input, not its command line. It refuses to overwrite
existing assets. Two independent runtime builds matched SHA-256
`700eb37522e44620d0818321f2924545daa1ab8b2836170c98b083b1eb9720e1`;
all 1,962 resulting members matched the checked official wheels. ZIP bytes may
vary with Python or zlib version. The generated verifier and oracle files are
independent copies.

This establishes the origin of 23 staged task files, not runtime compatibility.
The reconstructed runtime, revised scoring wrapper, shared VM, native Python
dependencies and task setup still require a Windows QEMU run. A fresh agent
comparison with the v1.1 baseline also remains necessary.

Private [draft #113](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/113)
at `3dc578595ad6aa7c60d8245020555476decef228` contains these 23 files. A clean
pull matched all hashes and non-executable bits. It was not merged into the
dataset's main branch.
