"""Reference solution: read the four inputs, measure what the report states, write the RCA.

Every number in the report is computed here from the inputs (start-to-listen times, warm-up
durations, heap sizes, per-pod usage against request and limit, restart and OOM-kill counts, the
revision 16 diff), and every evidence item is a line or field copied from an input file, so a
change to the inputs that this analysis does not survive fails the reference solution instead of
leaving a stale answer. It corrects v1.1's reference report (F12): no invented incident number or
endpoints, 2 of 3 pods (67%) unhealthy, the HPA at 3 of 8 replicas, and the revision 16 rollback
grounded in the rollout history the inputs now contain.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

BASE = Path("/media/user/data/agenthle/computing_math/k8s_payment_api_root_cause_analysis/base")
STATE = (BASE / "input/cluster_state.txt").read_text()
YAML = (BASE / "input/deployment.yaml").read_text()
LOG = (BASE / "input/failing_pod.log").read_text()


def line(text: str, pattern: str, nth: int = 0) -> str:
    """The nth line matching pattern, stripped: a verbatim quote."""
    found = [row.strip() for row in text.splitlines() if re.search(pattern, row)]
    if len(found) <= nth:
        raise SystemExit(f"input line not found: {pattern!r} #{nth}")
    return found[nth]


def stamp(row: str) -> datetime:
    return datetime.fromisoformat(row.split()[0].replace("Z", "+00:00"))


def mi(value: str) -> float:
    number = float(re.match(r"[\d.]+", value).group())
    return number * 1024 if value.endswith("Gi") else number


def section(text: str, header: str) -> str:
    start = text.index(header)
    rest = text[start + len(header):]
    end = rest.find("\n$ ")
    return rest if end < 0 else rest[:end]


# Current revision (describe) and the revision 16 rollout history.
current = section(STATE, "$ kubectl describe deployment payment-api -n prod")
previous = section(STATE, "$ kubectl rollout history deployment/payment-api -n prod --revision=16")
revision = re.search(r"deployment.kubernetes.io/revision: (\d+)", current).group(1)
image = re.search(r"Image:\s+(\S+)", current).group(1)
previous_image = re.search(r"Image:\s+(\S+)", previous).group(1)
limit = re.search(r"Limits:\s+cpu:\s+\S+\s+memory:\s+(\S+)", current).group(1)
request = re.search(r"Requests:\s+cpu:\s+\S+\s+memory:\s+(\S+)", current).group(1)
previous_limit = re.search(r"Limits:\s+cpu:\s+\S+\s+memory:\s+(\S+)", previous).group(1)
previous_request = re.search(r"Requests:\s+cpu:\s+\S+\s+memory:\s+(\S+)", previous).group(1)
previous_liveness = re.search(r"Liveness:\s+(.+)", previous).group(1).strip()
assert image == previous_image and request == previous_request, (image, previous_image, request, previous_request)
assert re.search(r"delay=(\d+)s", previous_liveness).group(1) == re.search(r"initialDelaySeconds: (\d+)", YAML).group(1)
assert "METRICS_PORT" not in previous and "METRICS_PORT" not in YAML

# Pods, restarts and usage.
pods = {}
for row in STATE.splitlines():
    match = re.match(r"(payment-api-\w+-\w+)\s+(\d+/\d+)\s+(\S+)\s+(\d+)", row)
    if match:
        pods[match.group(1)] = {"ready": match.group(2), "status": match.group(3), "restarts": int(match.group(4))}
usage = {m.group(1): mi(m.group(2)) for m in re.finditer(r"^(payment-api-\S+)\s+payment-api\s+\S+\s+(\d+Mi)", STATE, re.M)}
crashing = sorted(name for name, pod in pods.items() if pod["status"] == "CrashLoopBackOff")
running = sorted(name for name, pod in pods.items() if pod["status"] == "Running")
ooms = {name: len(re.findall(rf"OOMKilled\s+pod/{name}\s", STATE)) for name in pods}
assert len(crashing) == 2 and len(running) == 1 and all(ooms[name] == 3 for name in crashing), (pods, ooms)
mean_usage = sum(usage.values()) / len(usage)
limit_mi, request_mi = mi(limit), mi(request)
hpa = re.search(r"memory: (\d+)%/(\d+)%, cpu: (\d+)%/(\d+)%\s+(\d+)\s+(\d+)\s+(\d+)", STATE)
target, min_replicas, max_replicas, replicas = int(hpa.group(2)), int(hpa.group(5)), int(hpa.group(6)), int(hpa.group(7))
replica_set = re.search(r"Scaled up replica set (\S+)", STATE).group(1)
pod_template_hash = re.search(r"pod-template-hash=(\S+)", previous).group(1)

# Startup, warm-up and heap from the log.
starts = [stamp(row) for row in LOG.splitlines() if "payment-api starting" in row]
listens = [stamp(row) for row in LOG.splitlines() if "http server listening" in row]
startup = [(listen - start).total_seconds() for start, listen in zip(starts, listens)]
warmups = re.findall(r"cache warm-up complete \(duration=([\d.]+)s, heap=(\d+) MiB\)", LOG)
heaps_after_warmup = [int(heap) for _, heap in warmups]
pauses = [int(p) for p in re.findall(r"pause p95=(\d+)ms", LOG)]
delay = int(re.search(r"livenessProbe:.*?initialDelaySeconds: (\d+)", YAML, re.S).group(1))
timeout = int(re.search(r"livenessProbe:.*?timeoutSeconds: (\d+)", YAML, re.S).group(1))
threshold = int(re.search(r"livenessProbe:.*?failureThreshold: (\d+)", YAML, re.S).group(1))
period = int(re.search(r"livenessProbe:.*?periodSeconds: (\d+)", YAML, re.S).group(1))
assert len(startup) == 2 and min(startup) > delay

top_lines = {name: line(STATE, rf"^{name}\s+payment-api\s") for name in usage}
first, second = crashing
evidence_oom = [
    line(YAML, r'memory: "256Mi"'),
    line(STATE, rf"OOMKilled\s+pod/{first}\s"),
    line(STATE, rf"OOMKilled\s+pod/{second}\s"),
    top_lines[first],
    top_lines[second],
    line(LOG, r"cache warm-up complete"),
    line(LOG, r"heap grew past 240 MiB"),
    line(LOG, r"-- container exited with code 137"),
    line(previous, r"memory:\s+512Mi"),
]
evidence_probe = [
    line(YAML, r"initialDelaySeconds: 5"),
    line(YAML, r"timeoutSeconds: 1"),
    line(YAML, r"failureThreshold: 2"),
    line(LOG, r"payment-api starting", 1),
    line(LOG, r"liveness probe hit before server ready"),
    line(LOG, r"cache warm-up complete", 1),
    line(LOG, r"http server listening", 1),
    line(LOG, r"liveness probe hit while GC in progress"),
    line(LOG, r'reason="GC pause exceeded probe timeout"'),
    line(STATE, rf"Unhealthy\s+pod/{first}\s"),
]
evidence_metrics = [
    line(LOG, r"METRICS_PORT not set"),
    line(YAML, r"- name: LOG_LEVEL"),
]

hpa_text = (
    f"The HPA's memory target is averageUtilization {target}, which Kubernetes computes against the container "
    f"memory request ({request}), not the limit: {target}% of {request} is {request_mi * target / 100:.1f}Mi per pod. "
    f"kubectl top shows " + ", ".join(f"{usage[name]:.0f}Mi" for name in sorted(usage)) +
    f" per pod (mean {mean_usage:.1f}Mi, {100 * mean_usage / request_mi:.0f}% of the request), so memory is far "
    f"above target. The heap is already {min(heaps_after_warmup)}-{max(heaps_after_warmup)} MiB right after the "
    f"cache warm-up, before any traffic ({100 * min(heaps_after_warmup) / request_mi:.0f}% of the request): every "
    f"replica preloads the same merchant cache and rate-limiter rules, so per-pod memory does not fall when replicas "
    f"are added and scaling out (the HPA is at {replicas} of max {max_replicas}) cannot bring it under {target}%. "
    f"The above-target reading reflects a request set below the service's real working set, not excess load."
)

report = {
    "incident_metadata": {
        "service": "payment-api",
        "namespace": "prod",
        "deployment_revision": int(revision),
        "image": image,
        "observed_impact": (
            f"{len(crashing)} of {len(pods)} pods ({100 * len(crashing) / len(pods):.0f}%) are in CrashLoopBackOff with "
            f"{pods[first]['restarts']} restarts each; {running[0]} is Running but has restarted "
            f"{pods[running[0]]['restarts']} times at {usage[running[0]]:.0f}Mi of the {limit} limit. "
            f"The Deployment has 1 of 3 replicas available."
        ),
        "safe_to_rollback": True,
        "rollback_target_revision": 16,
        "rollback_assessment": (
            f"Revision 16 (pod-template-hash {pod_template_hash}) runs the same image ({previous_image}) with the same "
            f"probes, environment, ConfigMap volume and requests as revision {revision}; the only difference is its "
            f"{previous_limit} memory limit, which revision {revision} lowered to {limit}. Rolling back reverts exactly the "
            f"chart-value change after which the pods started flapping. The release is Helm-managed, so roll back "
            f"through Helm or restore the chart value, otherwise the next upgrade reapplies {limit}."
        ),
    },
    "root_causes": [
        {
            "type": "memory_limit_below_working_set",
            "severity": "critical",
            "description": (
                f"The {limit} memory limit (revision 16 had {previous_limit}) is below the service's working set. The heap "
                f"is {min(heaps_after_warmup)}-{max(heaps_after_warmup)} MiB as soon as the cache warm-up finishes, grows past "
                f"220 and 240 MiB under traffic with GC pause p95 rising to {max(pauses)} ms, and kubectl top shows the pods "
                f"at " + ", ".join(f"{usage[name]:.0f}Mi" for name in sorted(usage)) + f" against the {limit_mi:.0f}Mi "
                f"limit. The runtime then fails to allocate and the kernel kills the container (exit code 137, OOMKilled): "
                f"{ooms[first]} OOM kills each for {first} and {second} in the captured events, leaving both in "
                f"CrashLoopBackOff. This is the primary cause of the crash loop."
            ),
            "evidence": evidence_oom,
        },
        {
            "type": "liveness_probe_before_startup",
            "severity": "high",
            "description": (
                f"The liveness probe (initialDelaySeconds {delay}, periodSeconds {period}, timeoutSeconds {timeout}, "
                f"failureThreshold {threshold}, no startupProbe) starts checking before the service is up: from the start "
                f"line to 'http server listening' took {startup[0]:.3f} s and {startup[1]:.3f} s, the merchant-cache warm-up "
                f"alone {warmups[0][0]} s and {warmups[1][0]} s. The log records a probe answered with HTTP 500 before the "
                f"server was listening and another during GC ('GC pause exceeded probe timeout' against the {timeout} s "
                f"timeout), and both crash-looping pods have Unhealthy events. With two failures allowed, these false "
                f"failures add restarts and 5xx on top of the OOM kills and will keep doing so as GC pauses lengthen; they "
                f"are a contributing cause, not the reason the containers die. (The log puts the pre-ready probe 0.5 s "
                f"after the second start, earlier than a {delay} s initial delay allows, so its timing is approximate.)"
            ),
            "evidence": evidence_probe,
        },
        {
            "type": "metrics_port_unset",
            "severity": "low",
            "description": (
                "METRICS_PORT is not among the Deployment's environment variables, so on every start the application warns "
                "and disables its metrics endpoint. It does not cause the crash loop, and the HPA's Resource metrics come "
                "from the kubelet, not from this endpoint; but with it off the heap and GC metrics are not exported, so "
                "the growth that preceded the OOM kills shows only in the log."
            ),
            "evidence": evidence_metrics,
        },
    ],
    "hpa_analysis": hpa_text,
    "affected_resources": [
        {"kind": "Deployment", "name": "payment-api", "namespace": "prod"},
        {"kind": "HorizontalPodAutoscaler", "name": "payment-api", "namespace": "prod"},
        {"kind": "Pod", "name": first, "namespace": "prod"},
        {"kind": "Pod", "name": second, "namespace": "prod"},
        {"kind": "Pod", "name": running[0], "namespace": "prod"},
        {"kind": "ReplicaSet", "name": replica_set, "namespace": "prod"},
    ],
    "remediation_plan": [
        {
            "priority": 1,
            "action": (
                f"Restore the memory limit to {previous_limit}: roll back to revision 16, which differs from revision "
                f"{revision} only in that limit, or set resources.limits.memory to {previous_limit} in the chart values and "
                f"upgrade. Make the change through Helm so the next upgrade does not reapply {limit}."
            ),
            "verification": "No new OOMKilled events or exit-137 restarts; 3 of 3 replicas available.",
        },
        {
            "priority": 2,
            "action": (
                "Add a startupProbe on /healthz (periodSeconds 2, failureThreshold 15, a 30 s budget) so liveness starts "
                f"only after the {max(startup):.0f} s startup, and raise the liveness timeoutSeconds from {timeout} to 3 so "
                "GC pauses do not fail it."
            ),
            "verification": "No 'liveness probe hit before server ready' or GC-related probe failures after a restart.",
        },
        {
            "priority": 3,
            "action": (
                "Set METRICS_PORT in the Deployment's env (9090 is the default the application names), expose it to "
                "the monitoring scrape and alert on heap size and GC pause p95."
            ),
            "verification": "The METRICS_PORT warning is gone and heap/GC metrics are scraped from every pod.",
        },
        {
            "priority": 4,
            "action": (
                f"Set the memory request from measured steady-state usage (at least the ~{mean_usage:.0f}Mi seen now) and "
                f"retarget or drop the HPA's memory metric, which per-pod memory makes unreachable; scale on CPU."
            ),
            "verification": "HPA memory utilization reflects real headroom; scaling follows load.",
        },
    ],
    "summary": (
        f"payment-api in prod is crash-looping because revision {revision}'s {limit} memory limit is below the service's "
        f"working set: the heap is ~{min(heaps_after_warmup)} MiB after the cache warm-up and the pods reach "
        f"{min(usage.values()):.0f}-{max(usage.values()):.0f}Mi, so the containers are OOM-killed (exit 137) and "
        f"{len(crashing)} of {len(pods)} pods are in CrashLoopBackOff. A liveness probe that starts before the "
        f"~{max(startup):.0f} s startup and times out during GC adds failures, and the unset METRICS_PORT leaves the heap "
        f"and GC metrics unexported. Measured against the {request} request the pods' memory is "
        f"~{100 * mean_usage / request_mi:.0f}%, so the HPA shows memory above target, and per-pod memory does not fall with "
        f"more replicas. Rolling back to revision 16 is safe (it "
        f"differs only in its {previous_limit} limit); then add a startupProbe, set METRICS_PORT and size the request from "
        f"measured usage."
    ),
}

out = BASE / "output" / "root_cause_analysis.json"
out.write_text(json.dumps(report, indent=2) + "\n")
print(f"wrote {out}")
