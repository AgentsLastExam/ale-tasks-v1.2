# Skeletal animation verifier runtime

Frozen v1.1 `c53bb8d57a8cb456db207377a9901bcefb364ec1` uses
`C:\Python312\python.exe` as the default remote launcher for Blender rendering;
the Blender script uses Blender's own Python. The original evaluator computes
metrics outside that remote launcher using NumPy, Pillow and FFmpeg. Neither
its exact Python patch release nor the versions of those packages and FFmpeg
are established by the task source. The ALE verifier runs these metrics on
Windows and therefore needs its own compatible dependencies.

The existing local candidate package contains NumPy 2.5.4 and Pillow 12.3.0;
these are reproducible choices, not proven versions of the original VM. Its
extracted package files were compared with the PyPI wheels below: all 944
NumPy and 120 Pillow non-RECORD members match; each distribution's RECORD
file differs. This comparison alone does not authenticate the original 7z
archive. The cached FFmpeg archive's hash matches the Gyan 8.1 official
release. These artifacts do not establish Windows compatibility by themselves.

Pinned public sources and SHA-256:

- [NumPy 2.5.4, CPython 3.12 Windows x86-64](https://files.pythonhosted.org/packages/12/33/fefe62073dc8acfd0f2b9ed7c003af2f50aa61555e113e6db02b8f79f145/numpy-2.5.4-cp312-cp312-win_amd64.whl): `a7b1b6353e36a7e50de2973a38d705c88ee93adcf120673cee7f45a4a3fa223a`.
- [Pillow 12.3.0, CPython 3.12 Windows x86-64](https://files.pythonhosted.org/packages/45/89/da2f7971a317f83d807fdd4065c0af40208e59e692cc43d315a71a0e96d1/pillow-12.3.0-cp312-cp312-win_amd64.whl): `a2b55dd6b2a4c4b7d87ffa56bdb33fdc5fdb9a462173861a7bc097f17d91cb09`.
- [Gyan FFmpeg 8.1 essentials 7z](https://github.com/GyanD/codexffmpeg/releases/expanded_assets/8.1): `9b299a21fc1ca36ac22e4911f8958404c228e4059583c4651743122a8d0a7e56`.

With both wheels in `WHEEL_DIR` and the official FFmpeg archive at
`FFMPEG_ARCHIVE`, the offline materializer creates two new files, refuses
existing destinations, checks source hashes and verifies each zipped wheel
member before publication:

```sh
python3 tasks/visual_media/skeletal_animation_reproduction/verify/materialize_runtime.py \
  --cache-dir "$WHEEL_DIR" --output "$OUTPUT_DIR/python_pkgs.zip" \
  --ffmpeg-source "$FFMPEG_ARCHIVE" --ffmpeg-output "$OUTPUT_DIR/ffmpeg-8.1.7z"
```

A local run generated `python_pkgs.zip`, SHA-256
`58b668d311790b79992dbc91258b50b835b193325f484cfbfd460c19ea63dff1`;
7-Zip tested all 1,066 members successfully. FFmpeg output matched its source
hash, and archive listing includes both `bin/ffmpeg.exe` and `bin/ffprobe.exe`.
ZIP compression bytes can vary with the zlib version. Five synthetic tests
cover member preservation, determinism, bad hashes, unsafe names, collisions,
unsupported wheel layouts and refusal to overwrite. The runtime files remain
verifier assets; do not expose the protected reference to the solver.

The two runtime archives were added to private
[draft #123](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/123)
at `416c47b0633490e4e4df11337715d45ded87a453`. A clean ALE pull at that fixed
revision matched both runtime hashes and the two existing reference archives;
none was executable. The original wheels' SHA-256 values were independently
checked against PyPI, and the FFmpeg hash against its official GitHub release.
The draft is still partial because its diagnostic oracle is not a verified
solution. Full Windows ALE validation remains necessary: verify the interpreter, 7-Zip
extraction and imports, FFmpeg execution, Blender rendering and positive and
negative scoring, including any external judge dependencies. No VM was run and
no model was called as part of this audit.
