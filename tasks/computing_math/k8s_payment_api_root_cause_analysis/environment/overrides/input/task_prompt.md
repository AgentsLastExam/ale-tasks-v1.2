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

**`root_causes`** — array of objects, each with at least:
- `type` (string): short classification label.
- `severity` (string): one of `"critical"`, `"high"`, `"medium"`, `"low"`.
- `description` (string): explanation of the root cause.
- `evidence` (array of strings): each item must be a verbatim text string copied from one of the visible input files (not a file-name citation — the actual text that appears in the file).

**`affected_resources`** — array of objects, each with `kind`, `name`, and `namespace`.

**`remediation_plan`** — array of objects, each with at least an `action` (string).

**`summary`** — string summarizing the incident and recommended path forward.

### Guidelines

Identify root causes, list affected Kubernetes resources, propose prioritized
remediation actions, and state whether rollback to the previous ReplicaSet is
safe. Besides the causes of the outage, report any other defect the evidence
shows in the current Deployment configuration, mark it as not causing the
incident, and include its fix in the plan. Do not invent metric values, commit
SHAs, or resource names.
