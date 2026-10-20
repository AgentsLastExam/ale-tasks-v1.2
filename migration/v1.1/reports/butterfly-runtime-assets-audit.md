# Butterfly verifier runtime provenance

The task's current `verify/run.ps1` requires two archives alongside the
oracle-only private draft #105:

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

Do not publish the current runtime archives as verified historical inputs on
this evidence. A release path is to acquire hash-pinned official Windows wheels
and a fixed, independently authenticated Windows FFmpeg/ffprobe build; record
their provenance, hashes, licenses, and the exact deterministic packaging
recipe, and validate the newly packaged runtime in the final Windows image.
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

These RECORD files are inside the same untrusted archive, so matching them
does not independently authenticate the packages. Nor does a file-name scan
prove binary contents contain no unrelated sensitive material. The ffprobe
binary's origin remains similarly unauthenticated. As the requested condition
was to stop on any unresolved concern, no candidate archive was uploaded and
no checkpoint was created. Obtain independent trusted package/build hashes and
compare their contents before publication; this is distinct from the still
unproven identity with the historically tested bytes.
