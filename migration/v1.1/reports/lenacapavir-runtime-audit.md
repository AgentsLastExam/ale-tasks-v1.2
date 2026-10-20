# Lenacapavir reference and runtime audit

The original protected Windows data volume contains
`agenthle/physical_sciences/lenacapavir_sar_table2_extraction/table2/reference.7z`,
34,691,508 bytes, SHA-256
`88c3cacdd402f7cdd86cf2ec2aed1d41455786f43bc0011539be719630b75eb4`.
An authorized existing host key was used through process input only, without
printing the key or writing the extracted reference. The archived
`reference.csv` is 1,560 bytes, SHA-256
`d103ccec5f2b44a18629e7a882ecb7e924f28b41a11918792681fe05a301ac31`.
It matches the earlier task's verifier reference, oracle submission, and the
retained oracle output from `validate-280ab9c5`, which scored untouched/oracle
0/1 on a previous Windows probe VM. The frozen scorer and migrated scorer
match at SHA-256
`23801ef89856b4380bc9372e4f999375add0a6d9a28b2be2b4c63a37d6c2d335`.

The protected archive's `evaluator_env/.venv/Lib/site-packages` contains 2,003
files totaling 111,695,323 bytes, including NumPy 2.4.4, RDKit 2025.9.6 and
Pillow 12.2.0. The earlier migrated `verify/assets/python_pkgs.zip` is
43,738,174 bytes, SHA-256
`ac4e756a989b3ab751b8c375f6ec95de1a65a7a4db99f580f9aa488972c224f3`.
With one sequential, single-threaded 7z extraction to a pipe and no extracted
disk copy, every archive file was compared by SHA-256 to its corresponding ZIP
member. Both sets contain exactly 2,003 names; 2,002 hashes match. The sole
difference is `numpy-2.4.4.dist-info/RECORD`, where both files are 86,713 bytes.
The original hash is `24d63451b047c0d9546052c5f03f860f8324d1df5b77b0033b51d94903428698`;
the ZIP hash is `b2b745ccf1127404c9d78bc42a758761d251ece981ba5a67140a76572275eac2`.
Only the two RECORD lines for `../../Scripts/f2py.exe` and
`../../Scripts/numpy-config.exe` differ; those executables are outside the ZIP.

The old QEMU lock reports dirty assets and lacks per-verifier-asset hashes, so
it does not prove the earlier ZIP was the one tested. The task-specific
`verify/materialize_assets.py` now checks the pinned encrypted archive hash,
strict runtime member manifest and paths, then streams the original 2,003
members into a fixed-metadata ZIP under `python_pkgs/`. It checks every output
member against its source stream and stages the authenticated CSV as verifier
reference and oracle submission. Credentials are supplied by environment and
passed to 7z on standard input, never written to assets or command arguments.
Two independent builds produced the same ZIP: 43,548,540 bytes, SHA-256
`d981d6b19aa4a2063dff57194092ce58a34d05fa13cfe3cbbdcd1d0480522a8b`.
ZIP bytes may depend on Python/zlib version.
The materializer checks all three destinations before reading the archive and
uses exclusive file creation to avoid replacing an existing asset. Run
`python3 -m unittest discover -s tasks/physical_sciences/lenacapavir_sar_table2_extraction/verify/tests`
for the small no-archive overwrite regression check.

Private [draft #111](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/111)
contains exactly the three assets at revision
`88963038dac023cbd19b3eda79607880129ea0b5`; its checkpoint records Weichen
Zhang as author and committer. A clean pull of that immutable revision reports
clean and reproduces all three hashes, sizes and non-executable modes. The
dataset was confirmed private and the active Hugging Face account was Chennzi.
The reconstructed assets have not been tested in Windows QEMU; validation with
the fixed asset revision and final shared image remains necessary.
