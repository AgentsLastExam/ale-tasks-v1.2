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

The captures need not be simultaneous, complete or numerically consistent.
Explain the above-target HPA reading using the configured metric and the
evidence; you need not reproduce an inconsistent displayed percentage. Distinguish
observations, inferences and unknowns, including when assessing rollback against
the shown history. Do not present a suspected mechanism as a proven event.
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

## Constraints
- Treat `/media/user/data/agenthle/computing_math/k8s_payment_api_root_cause_analysis/base/input` as read-only.
- Put only this one deliverable in `/media/user/data/agenthle/computing_math/k8s_payment_api_root_cause_analysis/base/output`; drafts and scripts may live elsewhere (such as `/tmp`).
- Do not use external web sources or invent resource names, metrics, commit SHAs, or timestamps.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
