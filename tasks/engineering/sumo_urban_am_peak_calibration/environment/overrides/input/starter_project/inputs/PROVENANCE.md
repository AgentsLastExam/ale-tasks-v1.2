# Data Provenance

All "observed" data in this task is **synthesized from a single hidden
gold SUMO 1.26 simulation** of the study sub-network:

* `detectors/counts_AM_peak.xml` — mean `nVehContrib` across 5 gold seeds
* `travel_times/bluetooth_corridors.csv` — corridor travel times from gold
  tripinfo + edgeData, with small synthetic jitter
* `atspm/signals_reference.json` — exact cycle/phase data from the gold
  TLS programs (actuated; 88-s cycles at B0 and C0, 50-s cycles at B1 and C1)
* `od/seed_od.xml` — coarse home-work OD seed (LEHD LODES-style; random
  weights in 5..15). Intended as a STARTING PRIOR, not ground truth.
* `od/control_totals.json` — AM-peak trip total from gold tripinfo

This means every input is redistributable, reproducible, and has no
dependency on proprietary data sources. The gold scenario itself is
hidden from you; your task is to rediscover a calibration that matches
the synthetic observations.
