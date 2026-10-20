# Storyboard oracle asset draft

Private [draft #107](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/107)
contains the single `visual_media/video_storyboard_001` oracle asset,
`oracle/assets/reference_storyboard.docx`: 249,581 bytes, non-executable
(`100644`), SHA-256
`b8743bb9d91eb43f0e8af6701bce709122d998969f69ab2272948a26c248dcb6`.
It matches the cached v1.1 reference and the document retained by historical
Windows QEMU validation `validate-6d592409`, which scored untouched/oracle 0/1
with the Judge. The verifier needs the solver's question document and an ALE
Judge but declares no verifier assets.

A clean task directory pulled immutable revision
`72e83517d3761a73b2e97826bcb73bc82b50916d`; the single task asset, size,
SHA-256 and non-executable mode match, and `ale assets status` reports clean.
The historical validation predates this draft and used a local image and
temporary provider workarounds. Revalidation on the final shared image with the
fixed asset revision, Judge behavior and same-model comparison remain pending.
