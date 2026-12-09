# NSCLC Group-Sequential Statistical Analysis Plan

You are given `protocol.json` for a two-arm Phase III advanced NSCLC trial.
Create a complete statistical-analysis-plan deliverable set under `output/`.

Required files:

- `SAP.md`
- `analysis.R`
- `sample_size.json`
- `boundaries.csv`
- `multiple_testing.json`
- `power_curve.csv`
- `power_curve.png`
- `boundary_plot.png`

Computational requirements:

1. Compute log-rank/Schoenfeld sample size for overall survival using the protocol hazard ratio, one-sided alpha, power, and target events.
2. Produce three-look O'Brien-Fleming efficacy boundaries at 50%, 75%, and 100% information.
3. Include binding futility only at look 1 using conditional power < 0.20; looks 2 and 3 should record futility as `NA`.
4. Report the sample-size inflation factor and adjusted total sample size.
5. Apply the gated Hochberg procedure to PFS, ORR, and DOR using familywise alpha 0.025, and report subgroup Bonferroni alpha.
6. Produce a power curve CSV and PNG over plausible hazard ratios including the target HR.
7. Produce a boundary plot PNG.
8. Write a full SAP narrative explaining the design assumptions, interim looks, multiplicity, and deliverables.

Rules:

- Work from `protocol.json`; do not use internet access.
- `analysis.R` should be a reproducible script for generating the outputs.
- Numeric outputs should be rounded clearly but retain enough precision for verification.

## 1. Conventions you declare

Three choices are left to the SAP. Make them, state them in `sample_size.json` with exactly
these values, and compute everything under them; the scorer recomputes the design you declare.

| Key | Allowed values |
|---|---|
| `event_basis` | `protocol_target`: the final analysis is at the protocol's `target_events` deaths, and the SAP reports the power that gives. `repowered`: the final analysis is at the smallest whole number of deaths for which the design of section 2 has at least the protocol's power at the target hazard ratio. |
| `follow_up_convention` | `total_duration`: `follow_up_months` is the study duration counted from the first enrolment, so the last patients enrolled are followed for `follow_up_months` minus the enrolment period. `after_last_enrolment`: every patient is followed at least `follow_up_months` after the last enrolment. |
| `futility_cp_assumption` | `design_hr`: conditional power assumes the target hazard ratio. `current_trend`: it assumes the trend observed at look 1. |

Your conventions must describe a design that can be run at the protocol's enrolment rate.

## 2. Definitions

- **Statistic.** Z is the log-rank statistic, positive when the experimental arm is better. With
  D deaths at the final analysis and true hazard ratio h, Z at information fraction t has mean
  ln(1/h) · sqrt(D · t / 4) (Schoenfeld, 1:1 allocation). The three analyses are at t = 0.5, 0.75
  and 1 of D deaths.
- **Efficacy boundaries.** Lan-DeMets O'Brien-Fleming-type alpha spending,
  alpha(t) = 2 − 2 Φ(z_{1−α/2} / sqrt(t)) with one-sided α = 0.025, computed for the efficacy
  boundaries alone: the futility boundary does not change them.
- **Look-1 futility.** Conditional power at look 1 is the probability, given the observed look-1
  statistic, that the final-analysis Z reaches the final efficacy boundary (only the final analysis
  counts, not look 2), when the information still to come carries the assumed treatment effect:
  under `design_hr` the target hazard ratio, at the design's D deaths; under `current_trend` the
  hazard ratio estimated at look 1, i.e. the one for which the observed look-1 Z equals its mean.
  The futility boundary f is the look-1 Z at which conditional power equals 0.20; the trial stops
  for futility when Z1 < f, and the rule is binding (a stopped trial never rejects H0).
- **Power.** The probability that Z crosses an efficacy boundary at some look, where a trial
  with Z1 < f stops at look 1 and looks 2 and 3 have no futility stop.
- **Schoenfeld deaths.** 4 (z_{1−α} + z_{1−β})² / (ln HR)² for the protocol's hazard ratio,
  one-sided α and power 1 − β: the deaths of a fixed design with no interim analysis.
- **Inflation factor.** D80 divided by the Schoenfeld deaths, where D80 is the number of deaths
  (not rounded) at which this group-sequential design, with its efficacy boundaries and its
  binding look-1 futility rule (f recomputed for each number of deaths), has exactly the
  protocol's power at the target hazard ratio.
- **Patients.** Overall survival is exponential with the protocol's control median and the target
  hazard ratio in the experimental arm; allocation 1:1; uniform enrolment at the protocol's rate;
  no dropout; the final analysis happens when follow-up ends under your follow-up convention. The
  patients needed for d deaths are the enrolment whose expected number of deaths by then equals d.

## 3. Output formats

Every file goes in `output/`. Extra keys, extra columns, any column order and any row order are
accepted; numbers may be written with any rounding that keeps the tolerances in section 4.

`sample_size.json`: one JSON object with at least these keys.

| Key | Value |
|---|---|
| `event_basis`, `follow_up_convention`, `futility_cp_assumption` | your conventions (section 1) |
| `schoenfeld_events` | Schoenfeld deaths (number) |
| `inflation_factor` | inflation factor (number) |
| `events_required` | deaths at the final analysis under your event basis (integer) |
| `power_at_target_hr` | power of your design at the target hazard ratio (number) |
| `per_arm_n`, `total_n` | patients needed for `events_required` deaths under your follow-up convention, rounded up to whole patients per arm; `total_n` = 2 × `per_arm_n` (integers) |
| `adjusted_total_n` | patients needed for `schoenfeld_events` × `inflation_factor` deaths under your follow-up convention (integer), or `null` when that many deaths cannot occur under it |

`boundaries.csv`: columns `look`, `info_fraction`, `events_at_look`, `efficacy_z_boundary`,
`futility_z_boundary`; one row per look 1, 2, 3; `events_at_look` = `events_required` ×
`info_fraction`; `futility_z_boundary` is f at look 1 and `NA` (or empty) at looks 2 and 3.

`multiple_testing.json`: one JSON object with at least these keys.

| Key | Value |
|---|---|
| `gate` | text stating when the secondary endpoints are tested |
| `hochberg_critical_values` | list of `{"rank": i, "alpha": a}` for i = 1, 2, 3, where rank 1 is the smallest of the three secondary p-values and a is the Hochberg critical value that p-value is compared with |
| `subgroup_bonferroni_alpha` | the per-factor Bonferroni alpha for the protocol's subgroup factors (number) |

`power_curve.csv`: columns `hazard_ratio` and `power`; `power` is the power of your declared
design at each hazard ratio. Include at least 5 distinct hazard ratios at which that power is
between 0.05 and 0.95, one of them 0.73; only those hazard ratios are scored.

`power_curve.png`, `boundary_plot.png`: the plots, as PNG images of at least 100 × 100 pixels.

`analysis.R`: the script that generates the outputs from `input/protocol.json`: it reads the
protocol and computes the boundaries, the futility boundary, the power, the deaths and the patients
rather than typing them in. The scorer does not run it; a reviewer reads it.

`SAP.md`: the narrative plan, in Markdown.

## 4. Scoring

All eight files must exist and be non-empty, or the score is 0. The scorer recomputes your declared
design (R with gsDesign) at the number of deaths your event basis defines: your `events_required`
when it passes its check below, otherwise the protocol's `target_events` under `protocol_target`
or the smallest whole number of deaths with at least the protocol's power under `repowered`.
Points:

| Points | Check |
|---|---|
| 18 | efficacy boundaries, 6 per look, each within 0.02; a look counts only when its row also has `info_fraction` within 0.01 and `events_at_look` within 1 of `events_required` × the information fraction |
| 12 | look-1 futility boundary within 0.02, with `NA` at looks 2 and 3 |
| 3 | `schoenfeld_events` within 0.5 |
| 6 | `inflation_factor` within 0.001 |
| 4 | `events_required`: exactly the protocol's `target_events` under `protocol_target`; within 0.3% of D80 under `repowered` |
| 5 | `power_at_target_hr` within 0.001 |
| 6 | `total_n` within 2% of the patients needed for the design's deaths, and `total_n` = 2 × `per_arm_n` |
| 3 | `adjusted_total_n` within 2% of the patients needed for D80 deaths (Schoenfeld deaths × inflation factor), or `null` when those deaths cannot occur |
| 18 | power curve: 18 × the share of scored hazard ratios (section 3) whose power is within 0.001; fewer than 5 of them, or none at 0.73, earn nothing |
| 5 | plots, 2.5 each: the PNG decodes, is not blank, and a reviewer sees in it the plot asked for (power against hazard ratio; the efficacy boundaries across the three analyses) |
| 5 | `analysis.R`: a reviewer reading the code finds that it reads `protocol.json` and computes, rather than types in, the efficacy boundaries, futility boundary, power, deaths and patients |
| 15 | `SAP.md`: 4, 4, 4 and 3 for four questions a reviewer answers yes: does it state the design's key numbers (final-analysis deaths, efficacy and futility boundaries, power at the target hazard ratio) consistently with your JSON and CSV files; does it explain how the number of deaths at the final analysis was chosen relative to the protocol's power requirement; does it explain the consequences of the binding futility rule for power or type I error; does it describe the design assumptions, the interim analyses and the multiplicity strategy (the gate, Hochberg, subgroups) |

`multiple_testing.json` earns no points, but 5 points are subtracted for each of: wrong Hochberg
critical values (each rank within 0.0001), a wrong subgroup alpha (within 0.0001), a `gate` that
does not mention OS or overall survival. A power at the target hazard ratio, in
`sample_size.json` or `power_curve.csv`, that is more than 0.10 away from the power of your
declared design halves the score. Missing or invalid conventions lose every check that depends
on them.
