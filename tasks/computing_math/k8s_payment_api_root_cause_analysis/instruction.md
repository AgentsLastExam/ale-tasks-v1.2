You are the on-call SRE for a Kubernetes production incident.

## Task Directory
`/home/user/k8s_payment_api_root_cause_analysis/base`

## Visible Inputs
- Task prompt: `/home/user/k8s_payment_api_root_cause_analysis/base/input/task_prompt.md`
- Cluster state capture: `/home/user/k8s_payment_api_root_cause_analysis/base/input/cluster_state.txt`
- Current Deployment and HPA YAML: `/home/user/k8s_payment_api_root_cause_analysis/base/input/deployment.yaml`
- Crashing pod log: `/home/user/k8s_payment_api_root_cause_analysis/base/input/failing_pod.log`

## Your Task
Analyze the supplied static evidence and write a complete root-cause analysis
report for the `payment-api` incident, including why the HPA reports memory
utilization above target. Ground every root cause in literal
evidence from the visible files, list affected Kubernetes resources, propose a
prioritized remediation plan, and state whether rollback is safe.

## Required Output
Write exactly one JSON file:

```text
/home/user/k8s_payment_api_root_cause_analysis/base/output/root_cause_analysis.json
```

The JSON must include these top-level keys:

```text
incident_metadata, root_causes, affected_resources, remediation_plan, summary
```

### Schema details

**`incident_metadata`** — object with at least:
- `safe_to_rollback` (boolean): whether rolling back to the previous ReplicaSet revision is safe.

**`root_causes`** — array of objects, each with at least:
- `type` (string): short classification label, e.g. `"OOMKilled"`, `"liveness_probe_too_aggressive"`, `"missing_metrics_port_env"`.
- `severity` (string): one of `"critical"`, `"high"`, `"medium"`, `"low"`.
- `description` (string): explanation of the root cause.
- `evidence` (array of strings): each item must be a verbatim text string copied from one of the visible input files (not a file-name citation — the actual text that appears in the file).

**`affected_resources`** — array of objects, each with `kind`, `name`, and `namespace`.

**`remediation_plan`** — array of objects, each with at least an `action` (string).

**`summary`** — string summarizing the incident and recommended path forward.

## Constraints
- Treat `/home/user/k8s_payment_api_root_cause_analysis/base/input` as read-only.
- Keep generated files inside `/home/user/k8s_payment_api_root_cause_analysis/base/output`.
- Do not use external web sources or invent resource names, metrics, commit SHAs, or timestamps.
