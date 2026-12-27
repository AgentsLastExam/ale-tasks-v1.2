# FDS Reconstruction Contract

This benchmark uses a deterministic FDS-style reconstruction model so the evaluator can score submissions quickly while still requiring a professional FDS case package.

All times are seconds, lengths are meters, temperatures are deg C, HRR is kW, and visibility is meters.

## Field Traces

Sort the rows of `field_sensor_traces.csv` by `time_s` before using them; they are not always in time order.

`peak_layer_temperature_c` is the largest `upper_layer_temp_c` of the traces minus `ambient_c`, and `peak_obscuration_od_per_m` is the largest `obscuration_od_per_m`.

## HRR Ramp

Infer `ignition_delay_s`, `growth_time_s`, `peak_hrr_kw`, `steady_duration_s`, and `decay_time_s` from `field_sensor_traces.csv`. The brief intentionally does not expose these truth anchors. Use the last zero-HRR observation before the first positive HRR observation as ignition, the first maximum HRR observation as the end of growth, the final maximum HRR observation as the end of steady burning, and the first later zero HRR observation as decay end. Then generate a t-squared growth ramp:

- `hrr_kw = peak_hrr_kw * ((t - ignition_delay_s) / growth_time_s)^2` during growth, clamped to peak.
- `hrr_kw = peak_hrr_kw` during steady burning.
- `hrr_kw = peak_hrr_kw * (1 - elapsed_decay / decay_time_s)` during decay, clamped to zero.

Write `hrr_reconstruction.csv` with rows at 0, ignition, 25/50/75/100 percent growth, steady end, decay midpoint, and decay end. Round HRR to 3 decimals and times to 2 decimals.

`phase` is `pre_ignition` for the 0 s row, `growth` for the ignition row and the four growth rows, `steady` for the steady-end row, and `decay` for the decay-midpoint and decay-end rows.

## Characteristic Fire Diameter

Use the FDS characteristic fire diameter expression:

`Dstar = (Q / (rho_air * cp_air * ambient_k * sqrt(g))) ** 0.4`

with `rho_air=1.2 kg/m3`, `cp_air=1005 J/kg/K`, `g=9.81 m/s2`, `ambient_k = ambient_c + 273.15`, and `Q = peak_hrr_kw * 1000`.

For each mesh candidate in `room_geometry.json`, compute `dstar_over_dx = Dstar / dx_m`. A mesh is accepted when `4.0 <= dstar_over_dx <= 16.0`. Round `dx_m`, `dstar_m` and `dstar_over_dx` to 3 decimals.

`accepted` is `true` or `false`. `activation_time_delta_s` is not scored; write 0 or leave it empty.

## Detector Activation

For each detector:

- Distance is Euclidean distance from `fire_origin_m`.
- `transport_time_s = ceiling_jet_delay_s + distance / smoke_velocity_mps`.
- Heat detector activation time:
  `ignition_delay_s + growth_time_s * sqrt(activation_temperature_c / peak_layer_temperature_c) + transport_time_s + rti_sqrt_ms * 0.18`
- Smoke detector activation time:
  `ignition_delay_s + growth_time_s * sqrt(soot_threshold_od_per_m / peak_obscuration_od_per_m) + transport_time_s + entry_lag_s`

Clamp the fraction under each of these two square roots to `[0.05, 1.0]` before taking the root. Round activation times to 2 decimals.

Peak local detector temperature:
`ambient_c + peak_layer_temperature_c * exp(-distance / detector_decay_length_m)`

`activation_basis` is `optical_density` for smoke detectors and `link_temperature` for heat detectors.

`soot_threshold_time_s` is the activation time for smoke detectors and empty for heat detectors.

## Tenability

For each target in `incident_brief.json.tenability_targets`:

- `upper_layer_peak_c = ambient_c + peak_layer_temperature_c * target_layer_factor`
- `temperature_threshold_time_s = ignition_delay_s + growth_time_s * sqrt((temperature_threshold_c - ambient_c) / peak_layer_temperature_c) + target_transport_lag_s`
- `visibility_threshold_time_s = ignition_delay_s + growth_time_s * sqrt(visibility_obscuration_threshold_od_per_m / peak_obscuration_od_per_m) + target_transport_lag_s`
- `first_untenable_time_s = min(temperature_threshold_time_s, visibility_threshold_time_s)`
- `min_visibility_m = 3.0 / max(peak_obscuration_od_per_m * target_smoke_factor, 0.01)`

Round times to 2 decimals, temperatures to 2 decimals, and visibility to 2 decimals. `peak_upper_layer_temp_c` is `upper_layer_peak_c`.

## Output Schemas

`detector_activation.csv` columns:
`case_id,detector_id,detector_type,activation_time_s,activation_basis,peak_local_temp_c,soot_threshold_time_s`

`tenability_summary.csv` columns:
`case_id,target_id,temperature_threshold_time_s,visibility_threshold_time_s,first_untenable_time_s,peak_upper_layer_temp_c,min_visibility_m`

`grid_sensitivity.csv` columns:
`case_id,mesh_id,dx_m,dstar_m,dstar_over_dx,activation_time_delta_s,accepted`

`hrr_reconstruction.csv` columns:
`case_id,time_s,hrr_kw,phase`

`device_manifest.json`:
`{"case_id": str, "devices": [{"id": str, "type": str, "xyz": [x,y,z], "quantity": str}]}`

The manifest's `devices` are the detectors of `detector_datasheets.csv`, one entry each and no other device.

In the manifest, `type` is the datasheet `detector_type`, `xyz` the datasheet location, and `quantity` the FDS device quantity: `CHAMBER OBSCURATION` for smoke detectors and `LINK TEMPERATURE` for heat detectors.

## Engineering Memo

The memo must contain these exact headings:

- `## Incident Reconstruction Summary`
- `## HRR Ramp Rationale`
- `## Mesh and Dstar Sensitivity`
- `## Detector Placement and Activation`
- `## Tenability Findings`
- `## FDS and Smokeview Package Notes`
- `## Assumptions and Limits`

Write a short case-specific memo. Of its 8 points:

- 1 is divided equally among the seven exact headings on their own lines with nonempty, distinct section bodies. An empty outline or the same boilerplate under every heading earns nothing.
- 1 is for the ramp rationale. Explain how a trace observation or anchor determines the ramp. The check looks for a reference to traces, observations, samples, readings, measurements, data or anchors and a sentence linking a phase to its rule (e.g. ignition and last zero, growth and first peak or quadratic rise, steady burning and final peak, decay and linear fall).
- 1 is for assumptions and limits. State a concrete qualification of the model or its use. For example, explain what the model assumes or what these estimates do **not** establish about CFD, validation or safety. Use the corresponding sections for these two explanations. These are minimum content checks, not an assessment of writing quality.
- 1 is for citing a detector ID from `detector_activation.csv` in the body.
- 2 are for a mesh ID and its `dstar_over_dx`; 2 are for a target ID and its `first_untenable_time_s`. Use at least one of each, not necessarily the first. Each labelled finding of that kind must agree with both the correct result and a unique matching row of your CSV for this case. The cited CSV value must itself be within the CSV tolerance. Other metrics and competing thresholds are not substitutes.

For unambiguous prose or bullets, put the exact ID before the labelled number in the same sentence on one line, e.g. `MESH_ID: dstar_over_dx=VALUE` and `TARGET_ID: first_untenable_time_s=VALUE s`. Replace the placeholders with your IDs and numbers. `D*/dx`, `Dstar/dx`, `first untenable time` and `becomes untenable at` are also recognized. Alternatively, use Markdown pipe tables with `mesh_id` and `dstar_over_dx` or `target_id` and `first_untenable_time_s` column headers; put each ID and its number on the same row. Extra columns are fine. Do not give conflicting values. Use the rest of the memo to interpret the findings.

## Scoring Tolerances

All seven outputs are required. Once the CLI, file-safety and deck checks pass, a missing or empty CSV, manifest or memo earns zero for its component, without rescaling the others. A missing detector, mesh or target table cannot support the corresponding memo finding.

CSV rows are matched on `case_id` and `detector_id`, `target_id` or `mesh_id`; HRR rows on `case_id` and `time_s` within 0.01 s, and the HRR table must have exactly the nine rows. A table with a missing, extra or duplicate row scores 0.

Values are compared as numbers: times within 0.5 s, temperatures within 0.5 C, HRR within 0.5 kW, visibility within 0.05 m, `dx_m` within 0.001 m, `dstar_m` within 0.002 m, `dstar_over_dx` within 0.01 and manifest coordinates within 0.005 m; in the memo, D*/dx within 0.05 and times within 0.5 s.

Labels are compared ignoring case and treating `-`, `_` and spaces alike.
