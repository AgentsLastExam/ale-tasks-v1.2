# KiCad PCB layout oracle asset draft

Private [draft #106](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/106)
contains the single `engineering/pcb_layout_kicad_1` asset needed by its oracle,
`oracle/assets/mini_encabulator.kicad_pcb`. The current verifier has no staged
asset dependency; it needs KiCad CLI in the Windows image. The asset is 166,227
bytes, non-executable (`100644`), with SHA-256
`d5ee18af82ab53d6df808bfdf23fcf13f420a2b711347b8d416289436d22d70c`.

The bytes match both the earlier cached release gold PCB and the actual output
retained by the historical `validate-1bbda150` QEMU oracle episode, which
scored 1; the untouched episode scored 0. The frozen v1.1 scorer at
`c53bb8d57a8cb456db207377a9901bcefb364ec1` matches the migrated scorer byte
for byte. The checkpoint uses Weichen Zhang as author and committer and changes
only the task asset plus the dataset's generated `.gitattributes` entry.

A clean task directory pulled immutable revision
`3c97d3210a2198c98c126749e66e9ba20652b85b`; the path set, size, SHA-256 and
non-executable mode match, and `ale assets status` reports clean. The historical
validation predates this draft: final shared-image publication, validation with
this fixed asset revision, and a fresh same-model comparison remain pending.
