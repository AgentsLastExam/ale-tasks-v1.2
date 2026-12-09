You are the on-call SRE for a Kubernetes production incident.

## Task Directory
`/media/user/data/agenthle/computing_math/k8s_payment_api_root_cause_analysis/base`

## Visible Inputs
- Task prompt: `/media/user/data/agenthle/computing_math/k8s_payment_api_root_cause_analysis/base/input/task_prompt.md`
- Cluster state capture: `/media/user/data/agenthle/computing_math/k8s_payment_api_root_cause_analysis/base/input/cluster_state.txt`
- Current Deployment and HPA YAML: `/media/user/data/agenthle/computing_math/k8s_payment_api_root_cause_analysis/base/input/deployment.yaml`
- Crashing pod log: `/media/user/data/agenthle/computing_math/k8s_payment_api_root_cause_analysis/base/input/failing_pod.log`

## Your Task
Analyze the supplied static evidence and write a complete root-cause analysis
report for the `payment-api` incident, including why the HPA reports memory
utilization above target. Ground every root cause in literal
evidence from the visible files, list affected Kubernetes resources, propose a
prioritized remediation plan, and state whether rollback is safe.
Besides the causes of the outage, report any other defect the evidence shows in
the current Deployment configuration, mark it as not causing the incident, and
include its fix in the plan.

## Required Output
Write exactly one JSON file:

```text
/media/user/data/agenthle/computing_math/k8s_payment_api_root_cause_analysis/base/output/root_cause_analysis.json
```

The JSON must include these top-level keys:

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

## Constraints
- Treat `/media/user/data/agenthle/computing_math/k8s_payment_api_root_cause_analysis/base/input` as read-only.
- Put only this one deliverable in `/media/user/data/agenthle/computing_math/k8s_payment_api_root_cause_analysis/base/output`; drafts and scripts may live elsewhere (such as `/tmp`).
- Do not use external web sources or invent resource names, metrics, commit SHAs, or timestamps.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
