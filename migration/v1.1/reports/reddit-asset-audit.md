# Reddit workbook assets

The v1.1 `psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/reference.7z`
is 77,136 bytes, SHA-256
`77b7b50a58b5398140a6c533063ac5627777187b47dbff93c310c8b7e9c0b5fe`.
Its 111,158-byte `ai_addiction_human_annotations_n95.xlsx` has SHA-256
`7504f44b49d4fe1c29ebc373753a38c85e4fdb9f3292929603fac2a26da93fb6`.
It matches both the earlier verifier workbook and reference-copy oracle.

Private [draft #115](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/115)
at `9ee66637ec36e834be8cae90ce3af2d8f7668e1f` contains the two copies. A
clean pull matched their hashes and non-executable bits. The task's
`verify/materialize_assets.py` also recreated both from the pinned original
archive and refused to overwrite existing files. Its password comes from
`ALE_REFERENCE_ARCHIVE_PASSWORD` and is passed to 7z via standard input.

The previous Windows QEMU oracle scored 1 with local unsynchronized assets;
the fixed draft and final shared Windows image still need QEMU validation and
a fresh same-agent comparison. The draft was not merged to dataset main.
