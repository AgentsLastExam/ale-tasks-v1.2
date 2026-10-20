# Recovered historical build script

The private `recovered-opus-build.py` is a reconstruction of the script used by the
Claude Opus 5.5, variant 0 run dated 2026-10-17. The run reports a score of
1.0 on task revision
`sha256:f8879ef9aacd5456d6f43c156502945651c272fccbc19249431c33020cf77125`.
The run record, trajectory and evaluator result are under:

`gs://ale-unified-logs-1-1/claude_code/claude-opus-5-5_reasoning-max/engineering__2d_drawings_to_3d_building_model/v0/20261017_215251/`

The script was recovered from trajectory step 783 (`Write`) and the four
asserted replacements in steps 786, 792, 918 and 970, in that order. Its
SHA-256 is `3ba53247258f3b50c1ca608790047e51741615344530f95e641252f820f5b268`.
The original output files were not present in the archived run, and this
reconstruction has not yet been run in Blender or rescored. The recorded
score belongs to the original run, not a replay of this recovered script.

A geometry-only probe that substitutes Python vector operations and captures
mesh construction, without Blender's mesh validation or export, produced
16 objects, 2,780 vertices and 2,074 faces, matching the original agent's
final report. The bounds were X 0.013–105.900 m, Y 0–67.940 m, Z 0–40.050 m;
all coordinates were finite, all face indices valid, and no vertex was below
ground. Run `python3 probe-recovered-geometry.py /path/to/private/recovered-opus-build.py`
from this directory. These checks do not prove identical exported geometry or a replayed
score. The agent documented uncertainty in food-court height and mezzanine
levels, and explicitly chose some snapshot-derived dimensions over drawings.

The recovered script retains the original absolute output directory. Under
Blender 4.5.1 the original execution form was:

```sh
/opt/blender-4.5.1/blender --background --factory-startup --disable-autoexec \
  --python-exit-code 1 --python /path/to/private/recovered-opus-build.py
```

Run only in an isolated task environment: the script resets the Blender scene
and writes `model.blend` and `model.obj` into its configured output directory.
The existing partial-credit oracle remains in place until a replay and native
scoring confirm the recovered model.

The build script encodes a solution and belongs in private oracle assets.
Publication and updating `run.sh` should wait for a successful replay. Use
an isolated task environment and adapt `OUT_DIR` only in a scratch copy.
The original renderer timeout is 900 seconds; allowing 1800 seconds for a
slower environment changes the timeout, not the render settings.

Recreate the isolated output directory and run the recovered script under
Blender 4.5.1. Run the original native geometry validation, then render all
14 views at 1024 pixels and 32 samples using the original renderer, followed
by the original eight-question image judge. Preserve the model files, native
report, rendered views and per-question judge report as evidence.

Use original evaluator commit `c53bb8d57a8cb456db207377a9901bcefb364ec1`.
The available local original task scripts were checked against that commit. Configure the original
scorer's evaluator-only `JUDGE_BASE_URL`, `JUDGE_API_KEY` and `JUDGE_MODEL`
via the established private credentials mechanism; it sends the 14 render
views to the configured judge. A successful native report and eight valid
YES answers are needed for a scored 1.0. Judge model/configuration of the
historical 1.0 is unknown, and an earlier attempt using the original GPT-5.4
endpoint returned 503. A different available judge establishes a new trial,
not deterministic equivalence to the historical judge. The original scorer
and ALE structured-judge path are distinct; both should be checked before
replacing the oracle.
