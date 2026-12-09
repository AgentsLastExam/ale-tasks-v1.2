# Metric Definitions

All glycemic-range metrics are computed on the episode CGM trace, including the reset sample plus subsequent step outputs:

- **TIR 70–180**: `70 <= CGM <= 180`
- **TBR <70**: `CGM < 70`
- **TBR <54**: `CGM < 54`
- **TAR >180**: `CGM > 180`
- **TAR >250**: `CGM > 250`
- **CV%**: `100 * std(CGM) / mean(CGM)`

Each metric is averaged over the episodes of a manifest (`mean_tir_70_180` and so on).

An episode is **catastrophic** when any of these happens; it stops there, and its metrics cover
the CGM samples up to that point:

- the underlying (true) BG falls below 40 mg/dL (`bg_lt_40`), computed from the BG trace, not
  the public observation;
- the simulator terminates the episode, at BG above 600 or below 10 mg/dL (`native_termination`);
- the controller fails: importing, building or `reset()` raises or exceeds the 60 s startup
  budget, or `act()` raises, exceeds the 1 s step budget, or returns a non-finite value or one
  outside 0–30 U/min (`controller_*`, `nonfinite_action`, `action_out_of_range`); an
  allocation past the 1.5 GiB memory budget raises `MemoryError`, which counts as raising.
