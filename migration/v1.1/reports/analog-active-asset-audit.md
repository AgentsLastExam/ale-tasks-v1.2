# Analog Active asset provenance audit

Private [draft #112](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/112)
contains all four task assets at revision `44ef54cdbd0177e75dc04d260093353a8ee4172e`.
A clean pull matched the exact file set, SHA-256 values and non-executable bits;
asset status was clean. The rebuilt runtime has not been exercised in Windows.
The release material is Windows
variant `Analog_Active_v1`, the first of five in frozen source commit
`c53bb8d57a8cb456db207377a9901bcefb364ec1`.

## Positive fixture and retained QEMU output

The local `v11-tasks/.ale-cache/v11-analog-reference/fixtures/output_test_pos`
has three files that match both `v11-tasks/tasks/engineering/Analog_Active/oracle/assets`
and the captured output from `v11-tasks/.ale-cache/v11-analog-validation/validate-320d0878/analog-active-oracle-ae1be738`:

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `circuit.asc` | 2,666 | `3eb986dbb549fee09dcb80dd2e8e82b11495231bbb29d225eced5494c645d4bf` |
| `circuit.raw` | 52,544,510 | `69df633c2bb4b2e9b1f98da74813d1047f9292828006b7321a4b22d07aa2ff17` |
| `schematic_screenshot.png` | 112,520 | `fa299880b00e6b777b3b5fd0964d1960951c88e967944081a1d2f25fd2f923ce` |

The validation report records untouched 0 and oracle 1, on QEMU with engine
`f9911a48b2e4afe8e5bb3349ab9ac5bbda9a0cc1`. Its retained output confirms the
bytes actually scored, but does not authenticate their earlier origin. The local
`v11-analog-reference/stage1_manifest.json` identifies a legacy
`hardware/Analog_Active/Analog_Active_v1` VM and bucket root and says positive
and negative examples were synced. The 529-byte v1.1 `reference.7z` has SHA-256
`3774d2ef588af7f8de97370fde6c3487e64ec23993a4f8240f007c8b18a0b9f7` and
contains only this 551-byte manifest, which matches the local manifest and has
SHA-256 `0ae1f56f4d5b57c43b661704bf97d96737c460e842a691a6c72f6f0bda4c9f98`.
It does not contain the positive files. Those are present in the manifest's
`gs://agenthle/hardware/Analog_Active/Analog_Active_v1/output_test_pos/` bucket;
their lengths and GCS MD5 metadata match the three local fixtures. The source
object generations are pinned in `oracle/materialize_assets.py`, which verifies
the stronger local/QEMU SHA-256 on download or offline reconstruction. The
fixture is not a historical agent submission. The QEMU lock marks assets dirty
and has no asset revision;
the run used an earlier prompt and provisional VM image. The fixed source's
`eval.py` matches the migrated `verify/v11_eval.py` (SHA-256
`4a8bb8f510fc685bdf410041686de754212a91d0a2975920594a56a73140041d`).

The 1920 × 1080 RGBA screenshot shows LTspice's circuit and transient plot,
with the Windows desktop and taskbar visible. This is consistent with the
fixture but does not establish the screenshot's author.
The frozen scorer reads the schematic and raw waveform, not this screenshot.
The oracle materializer supports offline reconstruction from an existing
matching fixture via `--local-source`; without it, it reads the pinned GCS
generations. Both paths verify sizes and SHA-256 before exposing the assets.

## Runtime provenance and reconstruction plan

The present `v11-tasks/.../verify/assets/python_pkgs.zip` is 32,901,171 bytes,
SHA-256 `4111b054956b417a905095d82c20226991daec6d30673f92355ff8e48dfead92`.
Its central directory identifies 14 distributions: NumPy 2.1.3, ltspice 1.0.6,
matplotlib 3.11.2, Pillow 13.0.0, contourpy 1.4.0, cycler 0.12.1,
fonttools 4.67.0, kiwisolver 1.5.1, packaging 26.3, pyparsing 3.3.3,
python-dateutil 2.9.0.post0, six 1.17.0, deprecated 3.0.0 and wrapt 2.5.1.
The binary wheel metadata declares CPython 3.12 Windows amd64. Those self-reported
versions are not proof of upstream origin. The QEMU run's dirty asset lock also
cannot cryptographically identify the runtime used, even though the present
file predates that run. Do not publish this archive as authenticated.

`verify/runtime_sources.json` records the official PyPI URLs and SHA-256 for
13 wheels and the ltspice sdist. The 6,183-byte ltspice 1.0.6 sdist has PyPI
SHA-256 `b9ec773e35262f72379a44c70874c3967100593e34802ec0546af656adfa17a7`;
its two Python source files match the older runtime archive. All 14 files were
downloaded once and hash-checked.

The task's offline `verify/materialize_runtime.py` checks every source hash,
copies the two ltspice Python files and license from the sdist without executing
setup, and safely packs the wheels under `python_pkgs/`. The sole observed wheel
installation scheme member, the fonttools manpage, is mapped to
`share/man/man1/ttx.1`; other `.data` layouts fail closed. All 2,085 output
members independently matched verified upstream members, including licenses.
The result is 32,565,268 bytes, SHA-256
`5c56eb612c1a09a6251dd4b146c5b50d0b57559f5c3ce920888869bc6124cc2b`
(Python/zlib versions can affect compressed bytes). Rebuild with:

```sh
python3 tasks/engineering/Analog_Active/verify/materialize_runtime.py \
  --cache-dir /path/to/verified-sources --output /path/to/python_pkgs.zip
python3 -m unittest discover -s tasks/engineering/Analog_Active/verify/tests -v
```

These checks establish source and packing integrity, not Windows compatibility.
Run Windows imports and untouched, positive, negative and missing-raw scoring
against the fixed evaluator in QEMU using the current shared image and prompt.
The earlier QEMU run does not validate the rebuilt archive or the current
shared image. A fresh same-model agent comparison remains outstanding.
