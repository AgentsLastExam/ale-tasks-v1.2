You are computing supply reliability indices for a 10kV distribution feeder under the specified planning model.

## Your Task
Read the staged feeder model, the SVG topology drawing, and the reliability parameters.
Compute the feeder reliability indices and the section-level contribution tables.
Complete the whole-feeder model with affine terms for unknown line lengths, without imputing measurements.

## Visible Inputs
- CIM/RDF XML: `/media/user/data/agenthle/engineering/power_10kv_feeder_reliability_001/base/input/gis.null.xml`
- SVG topology: `/media/user/data/agenthle/engineering/power_10kv_feeder_reliability_001/base/input/gis.null.svg`
- Reliability parameters: `/media/user/data/agenthle/engineering/power_10kv_feeder_reliability_001/base/input/params.json`
- Agent-facing dependency manifests: `/media/user/data/agenthle/engineering/power_10kv_feeder_reliability_001/base/input/pyproject.toml` and `/media/user/data/agenthle/engineering/power_10kv_feeder_reliability_001/base/input/uv.lock`

## Software
- The system `python` and `python3` (Python 3.12) already have the packages these two manifests pin (pandas, numpy, openpyxl), together with lxml and networkx.
- There is no network access.

## Conventions
- `N_T` is the number of `PowerTransformer` objects assigned to the current feeder; each counts as one equally weighted load point.
- Use these exact row fields:
  - `fault_rows`: `section, name, length_km, lambda_i, perm_users, t_iso_h, r_i_h, lambda_N, lambda_N_r`
  - `device_fault_rows`: `type, section, name, device_count, lambda_per_device, affected_users, t_repair_h, lambda_N, lambda_N_r`
  - `scheduled_rows`: `section, name, length_km, users, lambda_N, lambda_N_r`
- `section` may be any locally unique identifier. Its literal value and row ordering are not significant.

## Scientific model: normal-affine-v2.1.0

Compute normal-configuration reliability for the entire selected feeder under
independent rare single-contingency events, selective isolation, and additive
annual expected interruption counts and durations. No alternate supply, tie
closing, temporary bypass, overlapping outages or backup-protection failure is
part of this planning model.

The top-level numeric indices represent recorded-line-exposure subtotals.
Missing line lengths remain unknown physical quantities. The complete model
consists of those subtotals and the per-kilometre coefficients requested below;
no imputed length or completed point estimate is requested.

### Source and topology conventions

XML connectivity is authoritative; the SVG is schematic. Equipment identity
is its RDF ID. Connectivity is defined by Terminal.ConductingEquipment and
Terminal.ConnectivityNode. Select the unique Feeder with
Feeder.IsCurrentFeeder=true. Membership includes either
Equipment.EquipmentContainer or Equipment.EquipmentBelongtoFeeder references.
The output feeder is IdentifiedObject.name.

The feeder voltage is the common ConductingEquipment.BaseVoltage of its assigned
ACLineSegment objects. Conducting equipment comprises ACLineSegment, Breaker,
Disconnector, Fuse, BusbarSection and Junction at that voltage, including the
energizing substation's equipment through Equipment.EquipmentContainer,
VoltageLevel.Substation and Bay.VoltageLevel. Other feeders are not sources.

Each assigned PowerTransformer is one equally weighted load point. Its feeder
connection is the TransformerEnd.Terminal of the unique PowerTransformerEnd
with matching TransformerEnd.BaseVoltage. Transformer low-voltage terminals
are outside this feeder's conducting graph.

Normal states are Switch.normalOpen for Breaker, Disconnector and Fuse.
Closed conductors connect their terminals. The source is
Feeder.NormalHeadTerminal when present, otherwise the unique feeder-voltage
BusbarSection in Feeder.NormalEnergizingSubstation. Include the station feeder
breaker. All assigned lines and loads must be source-connected; ambiguous or
missing connectivity/state records are input errors.

### Sections and outage assumptions

Sections are the connected conducting regions separated by Breakers, within
the source-connected normal-state conducting graph only. Closed
disconnectors and fuses remain within a section and have no separate failure
rates. Include source-busbar, zero-line and zero-load sections, including
connectivity-node-only regions. Each line and transformer belongs to one section.

Use a section's lexicographically smallest connectivity-node RDF ID without '#'
as its canonical name. The separate section field may use any consistent,
locally unique identifier.

A line fault or scheduled outage isolates its entire section. All loads that
lose source connection are affected, including downstream loads. Other loads
remain uninterrupted. A breaker fault means loss of conduction with successful
selective isolation. A transformer fault interrupts only that transformer.

Include one switch row per Breaker, including open ties and the station feeder
breaker, named by RDF ID with device_count=1. Attribute it to the energized
endpoint section farthest from the source in shortest-path closed-breaker hop count; ties use
the lexicographically smallest canonical section name. Include one transformer
row per section with transformers, named by its section's canonical name, with
its local count and affected_users=1.
The device type strings are exactly switch and transformer.

### Parameters and reported quantities

ACLineSegment IdentifiedObject.Length is in metres. Output lengths are in
kilometres. PSRType PD_10100000 means overhead; PD_20100000 means cable.
Retain both types within mixed sections. A missing length does not remove the
line's connectivity. Numeric lengths must be finite and nonnegative.

Emit one fault row and one scheduled row per section, including zero-exposure
or zero-affected-load sections. Use the type-specific rates and durations in
params.json. Rates are annual; line rates are per kilometre-year. Manual
isolation applies to line faults and breaker faults in addition to their repair
duration. Transformer faults use transformer repair duration only. Scheduled
outages use their own type-specific duration without extra isolation time.

In fault_rows, length_km is recorded length, lambda_i the section's annual
line-fault rate, perm_users the affected-load count, t_iso_h manual isolation
time and r_i_h total restoration duration. lambda_N is annual interrupted-load
count; lambda_N_r is annual interrupted-load hours. scheduled_rows uses the
same interrupted-load quantities and users for affected-load count.
device_fault_rows reports device_count, lambda_per_device, affected_users and
t_repair_h. For switch rows, t_repair_h is the elapsed restoration time,
including manual isolation. For transformer rows, it is the repair duration
only.

SAIFI and SAIDI use the equally weighted transformer population N_T. Suffixes
F, D and S designate line faults, device faults and scheduled outages.
Report hours in _h fields, minutes in _min fields, and ASAI as an availability
fraction on an 8760-hour year. CAIDI is zero when expected interruption count
is zero. Retain the exact top-level and row fields from the task prompt.

### Data quality interface

Include data_quality with exactly these fields:

- assessment_scope: the string recorded_line_exposure_subtotal;
- line_exposure_complete: true exactly when no assigned line length is missing
  or whitespace-only; a recorded numeric zero is not missing;
- missing_length_line_ids: all affected ACLineSegment RDF IDs without '#',
  each exactly once;
- missing_length_count: the integer size of that set;
- recorded_length_km_by_type: exactly overhead and cable, with recorded
  kilometres including zero for an absent type;
- full_feeder_point_estimate_available: true exactly when all missing-line
  coefficients are zero, including the case of no missing lines.

### Unknown-length coefficient interface

Include missing_exposure_terms with one row per missing-length line, including
zero-coefficient rows, using exactly:
line_id, line_type, SAIFI_F_per_km, SAIDI_F_h_per_km, SAIFI_S_per_km,
SAIDI_S_h_per_km.

line_id is the RDF ID without '#'; line_type is overhead or cable. The four
finite nonnegative coefficients describe the contribution of one unknown
kilometre to the corresponding population-normalized index, under the section
outage model above. Device-fault contributions have no line-length dependence.
No assumed length or expression-string fields are requested.

Object-key and row order are immaterial. IDs and semantic rows are unique.
Use finite JSON numbers for measurements, coefficients, indices and counts,
not quoted numbers or booleans. Counts must be integral; `1.0` and `1` are
equivalent. Text fields may have surrounding whitespace.


## What You Must Do
1. Produce one JSON file exactly at `/media/user/data/agenthle/engineering/power_10kv_feeder_reliability_001/base/output/reliability_indices.json`.
2. Include recorded-exposure scalar subtotals, section tables, mandatory `data_quality`, and `missing_exposure_terms` for the full affine model.
3. Follow the public scientific model and the exact schema given here; validation data is hidden.
4. Write `ASAI` as a fraction between 0 and 1.

## Output Requirements
- Required top-level keys:
  `feeder, N_T, SAIFI_F, SAIDI_F_h, SAIDI_F_min, SAIFI_D, SAIDI_D_h, SAIDI_D_min, SAIFI_S, SAIDI_S_h, SAIDI_S_min, SAIFI, SAIDI_h, SAIDI_min, CAIDI_h, CAIDI_min, ASAI, fault_rows, device_fault_rows, scheduled_rows, data_quality, missing_exposure_terms`
- Keep the section tables in the JSON output.
- Report non-integer values unrounded or with at least 6 significant digits.

## Evaluation
The `data_quality` and `missing_exposure_terms` checks must pass for any credit.
The remaining required scalars and table cells count equally. Rows are matched
one to one within each table; missing and extra rows count against the score.
Full credit requires every comparison to pass, including the combined indices
and the section assignments. Partial credit is capped at 0.99 before rounding
to two decimal places; it is not a measure of the accuracy of the indices alone.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
