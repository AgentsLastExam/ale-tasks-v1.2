# Human mesh animation asset provenance

The frozen v1.1 task is `visual_media/human_mesh_animation_reproduction`,
variant `base`, task revision
`sha256:15700b3cc55bcec9d035049e8c400a06b1fe0205f1d276d1ddfbde1301317090`.
Its public protected `reference.7z` is object generation
`1789838879708054`, 30,767,249 bytes, SHA-256
`4bf3623f33b9713a48cfd5eb4bb92c0397f666b61183dddbbed4f6ede3de3e61`.
Its encrypted manifest has exactly 60 OBJ frames, the Blender scene,
reference contract and an export-settings image. Credentials were supplied
privately to 7z through stdin. A sequential stream comparison against the
previously staged verifier found all 60 frame SHA-256 values equal. Against
the old oracle, all 60 frames and `final.blend` match; the latter's SHA-256 is
`d6f95a0ff1072e1dd6e6c2e0777a0bc87c62f6b61544c2db75556c7f3e276696`.
The original protected archive is not made available to the solver.

`verify/materialize_assets.py` validates the pinned archive and member
manifest, then builds a verifier archive containing exactly the 60 frames and
an oracle archive containing those frames plus `final.blend`. Every output
member is read back and SHA-256 checked against the decrypted source; existing
asset paths and symlinks are refused. One temporary build yielded:

- `verify/assets/reference.7z`: 8,257,208 bytes, SHA-256
  `ca0673ef0882bdbeed0f177667e578819e4228ab3f97b5b5a5a6646ae4dd4e67`.
- `oracle/assets/reference.7z`: 9,490,862 bytes, SHA-256
  `88ae7aaa7d7081947a1f985c251f93c5f0010cde05107bb0a8a19260fc79475d`.

Archive bytes can vary with 7z version and metadata. The two archives and the
rebuilt ZIP were later published in private draft #119 at revision
`c6aa7339acd5bcbf07887e974bce2330897a0839`; all three assets clean-pulled
with matching SHA-256 values and executable bits. They have not been tested
in Windows after reconstruction.

The frozen `uv.lock` pins CPython 3.12 Windows AMD64 wheels for NumPy 2.5.4
and SciPy 1.18.1, SHA-256 respectively
`a7b1b6353e36a7e50de2973a38d705c88ee93adcf120673cee7f45a4a3fa223a` and
`5e4d44984abc0020154ea81b247adeddcc3ac5527b975ff798bd1ba0adc513c2`.
Both official PyPI wheels matched their pinned hashes. Every wheel member
matched the old extracted runtime except the installed RECORD metadata; the
old 7z itself was then streamed and all 2,487 members matched that runtime by
SHA-256. The old installed RECORDs verified 2,484 member hashes; the metadata
differences are installer records and generated script entries. The new
`verify/materialize_runtime.py` packages the pinned wheels into a deterministic
ZIP and compares every output member to the wheel. The trial bundle SHA-256 is
`e483045e8e30f2f339e7efd5c0fe794a154b798c9c81f3541dd2bafeb729d42f`.
`verify/run.ps1` now extracts that ZIP in place of the earlier 7z; this change
and the new package require a fresh Windows run.

Run the lightweight tests with `python3 -m unittest discover -s
tasks/visual_media/human_mesh_animation_reproduction/verify/tests`.
The earlier `validate-e691ac46` run produced untouched/oracle 0/1 for its
then-staged assets on a local unpublished image with test-only guest and
staging workarounds. It does not validate the newly rebuilt assets or final
shared image. A fresh Codex/Astra-high run scored 0.721680 versus historical
0.757920, but historical output meshes were not retained, configurations and
trajectory timing differ, and this one comparison is not proof of parity.
