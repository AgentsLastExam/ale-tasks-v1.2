# Kubernetes Payment API Root-Cause Analysis

You are the on-call SRE for Northwind Payments. The `payment-api` Deployment in
the `prod` namespace started flapping after a routine chart-value change. The
HPA reports memory utilization above target and dashboards show elevated 5xx errors.

## Visible Inputs

All evidence files are in `input/`:

- `cluster_state.txt`: captured kubectl pod, deployment, event, top, HPA, and rollout history output.
- `deployment.yaml`: currently applied Deployment and HPA YAML.
- `failing_pod.log`: stdout from a crashing payment-api pod across two restart cycles.

## Required Output

The captures need not be simultaneous, complete or numerically consistent.
Explain the above-target HPA reading using the configured metric and the
evidence; you need not reproduce an inconsistent displayed percentage. Distinguish
observations, inferences and unknowns, including when assessing rollback against
the shown history. Do not present a suspected mechanism as a proven event.

Write exactly one JSON file:

```text
output/root_cause_analysis.json
```

The JSON report must include these top-level keys:

```text
incident_metadata, root_causes, affected_resources, remediation_plan, summary
```

### Schema details

**`incident_metadata`** — object with at least:
- `safe_to_rollback` (boolean): whether rolling back to the previous ReplicaSet revision is safe.
  Distinguish qualified approval from withholding approval pending a capacity
  check. For a hold, compare the shown revisions and state the concrete condition
  for proceeding anywhere in the report; no extra field is required.

**`root_causes`** — array of objects, each with at least:
- `type` (string): short classification label.
- `severity` (string): one of `"critical"`, `"high"`, `"medium"`, `"low"`.
- `description` (string): explanation of the root cause.
- `evidence` (array of strings): each item must be a verbatim text string copied from one of the visible input files (not a file-name citation — the actual text that appears in the file).

Use nonempty labels and explanations, with excerpts that substantiate each
finding. Rate impact on this incident: critical for the principal service
failure (high is also appropriate for partial availability), high for serious
aggravation, medium or low for lesser risks and non-incident defects. Make clear
which failure is primary. Non-incident findings need not be in `root_causes`;
the same impact scale applies if you rate them elsewhere.

**`affected_resources`** — array of objects, each with `kind`, `name`, and `namespace`.
Use an empty namespace for cluster-scoped objects. The compact alternative
`kind/name@namespace` is also accepted (`kind/name` in the incident namespace
or for a cluster-scoped object). Distinguish inferred identities from observed ones.

**`remediation_plan`** — array of objects, each with at least an `action` (string).
Prioritize by list order or explicit priority. Give actionable changes with
credible headroom or a measurement-based sizing approach where relevant.
Distinguish forward actions from contingencies. Unsupported factual claims
also count against report accuracy.

**`summary`** — string summarizing the incident and recommended path forward.
Keep the JSON within 256 KiB.

### Guidelines

Identify root causes, list affected Kubernetes resources, propose prioritized
remediation actions, and state whether rollback to the previous ReplicaSet is
safe. Besides the causes of the outage, report any other defect the evidence
shows in the current Deployment configuration, mark it as not causing the
incident, and include its fix in the plan. Do not invent metric values, commit
SHAs, or resource names.
