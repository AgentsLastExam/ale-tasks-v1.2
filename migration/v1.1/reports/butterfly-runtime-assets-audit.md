# Butterfly verifier runtime provenance

## Rebuilt runtime and private draft

Private [draft #108](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/108)
supersedes oracle-only draft #105. It contains the unchanged scorer fixture and
two verifier archives rebuilt from hash-checked public upstream packages. A clean
`ale assets pull --revision ac1c832c621392ca6817391793abbc0e733dead5` restored
all three assets, reported a clean task, and reproduced their SHA-256 values:

| Task-relative path | Bytes | SHA-256 |
| --- | ---: | --- |
| `oracle/assets/output.mp4` | 801,982 | `7c19f2399a518e67b0a8b7af48237de6daa9e8a67be39ba6d78b8173dd5279d8` |
| `verify/assets/python_pkgs.zip` | 51,569,857 | `610e6ff6d879c6f095ab981f90fd90ddfc68e83fd9dd4e4d602f5bb7b6945125` |
| `verify/assets/ffprobe.zip` | 38,788,836 | `4b9a29e382549db30bcb61820b31df4ea1e058d60ec34ef11709e006f491c736` |

The rebuild uses the Windows x86-64 wheels for [NumPy 2.2.6](https://pypi.org/project/numpy/2.2.6/)
(`c1f9540be57940698ed329904db803cf7a402f3fc200bfe599334c9bd84a40b2`)
and [opencv-python-headless 4.12.0.88](https://pypi.org/project/opencv-python-headless/4.12.0.88/)
(`86b413bdd6c6bf497832e346cd5371995de148e579b9774f8eba686dee3f5528`).
The FFmpeg 9.0.2 essentials ZIP from [Gyan's Windows builds](https://www.gyan.dev/ffmpeg/builds/)
has SHA-256 `60f467265b1e312373dbcd92200c2618a74850f98d3d078e94296bb3fa2047ba`;
the rebuilt archive includes its FFmpeg license and README. FFmpeg's official
[download page](https://ffmpeg.org/download.html) links to these Windows builds.
The Python distribution licenses are retained from the original wheels.

Independently comparing the built archives to the hash-checked sources matched
all 982 wheel members, with no extra Python files, and the three selected FFmpeg
members. The `ffprobe.exe` member SHA-256 is
`f0d36ecbbdd3bcfac3efa078c96c7271c2e68b3810595552ac3b7f17e9a65c52`.
Three small unit tests exercise deterministic packing, rejection of unsafe
member names and cached-source hash checks; they do not run Windows software.

Rebuild on a machine with Python 3 and adequate space on the chosen data disk:

```sh
python3 tasks/visual_media/butterfly_flap_animation/verify/materialize_runtime.py \
  --cache-dir /path/on/data-disk/upstream \
  --output-dir /path/on/data-disk/verify/assets
```

`--ffmpeg-archive /path/to/ffmpeg-9.0.2-essentials_build.zip` reuses an existing
archive after checking its hash. Output metadata and member order are fixed;
compressed bytes also depend on the Python/zlib implementation. The rebuilt
archives have **not** been run in the final Windows VM. In particular, Windows
archive expansion, NumPy/OpenCV imports, ffprobe invocation, untouched/oracle
scores, partial and malformed videos, and same-agent comparison remain to be
tested. The earlier QEMU run below is evidence for the prior asset state only.

## Earlier candidate archives

The task's `verify/run.ps1` requires two archives. The following older local
candidates were not included in the oracle-only private draft #105:

| Task-relative path | Bytes | SHA-256 |
| --- | ---: | --- |
| `verify/assets/python_pkgs.zip` | 51,551,937 | `eab980b85282b64d55b320013cde3399c920c446cad13ed3a653dd341dd2c1fe` |
| `verify/assets/ffprobe.zip` | 38,620,444 | `d424307a1ce7a38298bc4a10595b63270182398a7fef41979e26ea14e57440f4` |

These are currently present in the earlier `v11-tasks` task's ignored assets.
The first zip's wheel metadata identifies NumPy 2.2.6 for CPython 3.12 Windows
amd64 and opencv-python-headless 4.12.0.88 for Windows amd64. The second zip
contains `bin/ffprobe.exe`. An adjacent local source zip names its corresponding
member `ffmpeg-9.0.2-essentials_build/bin/ffprobe.exe`; its size and ZIP CRC
match the verifier archive's member. CRC is not cryptographic provenance or
proof of the download origin. The frozen v1.1 scorer itself is byte-identical
to the migrated copy (SHA-256
`7895701aba835e2c2edce5190c160103470bf51294dd19d701c5f0255e075c60`).

The historical ALE/QEMU `validate-1158d25d` on engine `f9911a4` completed
untouched 0 and oracle 0.9999999999999999 using that task path. Its verifier
entrypoint expanded both archives, and both current files predate the run.
However, the historical lock marks the asset state dirty, has no asset revision
or archive hashes, and that engine's task content digest explicitly excludes
`verify/assets`. Thus the record does not cryptographically bind these current
archives to the successful run, establish their upstream origin, or demonstrate
compatibility with the later shared-image candidate. The archive hashes above
were calculated from present files, not a historical attestation.

Do not describe those old candidate runtime archives as verified historical
inputs on this evidence. The replacement above uses hash-pinned official
Windows wheels and an independently authenticated Windows FFmpeg/ffprobe build;
it still needs validation in the final Windows image.
Test imports and `ffprobe`, plus untouched/oracle 0/1 and partial/malformed
media parity on real ALE/QEMU before calling the replacement equivalent. A
matching historical checksum or immutable asset snapshot would alternatively
resolve the byte-identity gap; absent that, the runtime remains unverified.

## Candidate archive inspection

The entire central-directory path list was inspected. The Python archive has
989 entries and 152,263,959 uncompressed bytes; the ffprobe archive has one
105,221,120-byte entry. Both passed decompression and CRC checks. No absolute
paths, drive prefixes, `..` components, backslashes, alternate-stream colons,
case-insensitive duplicate names, symlinks or special Unix file types were
found. The Python paths consist of NumPy, OpenCV, their distribution metadata,
the NumPy DLLs and scripts, and an empty `.lock`; no unrelated task paths or
obvious credential filenames appeared. All 988 distribution-record entries
exist in the archive, and 986 recorded hashes match; the two unhashed entries
are the RECORD files themselves. One recorded `.whl` file is empty.

The old archive's own RECORD files alone did not authenticate its packages.
Subsequent independent comparison with the hash-checked upstream wheels matched
980 members; the two RECORD files differed and seven installer-generated files
were extra. The old ffprobe binary matched the official build member above.
The old candidate archives were not uploaded: draft #108 instead contains the
clean rebuild described above. None of these comparisons proves the identity
of the historically tested archives.
