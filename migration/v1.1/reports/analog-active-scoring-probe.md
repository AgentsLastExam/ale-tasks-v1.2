# Analog Active variant-0 scoring probe

`tests/analog_active_scoring_probe.py` calls the frozen v1.1 `evaluate` and ALE
`verify.main` with a caller-provided schematic and synthetic waveforms. It reads
the frozen scoring helpers from Git and confirms their bytes match the ALE
copy; the session is simulated, while ALE result files use the real library.
It requires NumPy, LTspice's Python parser, and `ale_verify`.

```sh
PYTHONDONTWRITEBYTECODE=1 python3 migration/v1.1/tests/analog_active_scoring_probe.py \
  --source-repo "$V11_SOURCE_REPO" --schematic "$POSITIVE_SCHEMATIC"
```

With the hash-checked original 2,666-byte positive schematic, both returned 0.4 with no
waveform, 0 for empty or missing schematics, 0.4 for a 100-byte waveform,
and 0.5 for an invalid waveform longer than 100 bytes. The latter matches the
original checkpoint which awards credit for a transient directive and a
sufficiently long raw file before attempting to parse it. This is a scoring
comparison, not evidence of a valid simulation. It does not read the real
52 MB waveform, run LTspice, execute Windows or validate the final VM image.
