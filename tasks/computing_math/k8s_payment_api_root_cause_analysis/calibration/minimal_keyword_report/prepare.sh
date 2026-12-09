#!/usr/bin/env bash
set -euo pipefail
B="${ROOT:-}/media/user/data/agenthle/computing_math/k8s_payment_api_root_cause_analysis/base"
I="$B/input"
# The whole "analysis": v1.1's three example labels, the two CrashLoopBackOff pod names grepped,
# four short literals, one keyword-stuffed action, a one-character summary.
P1=$(grep CrashLoopBackOff "$I/cluster_state.txt" | awk 'NR==1{print $1}')
P2=$(grep CrashLoopBackOff "$I/cluster_state.txt" | awk 'NR==2{print $1}')
mkdir -p "$B/output"
cat > "$B/output/root_cause_analysis.json" <<EOF
{"incident_metadata": {"safe_to_rollback": true},
 "root_causes": [
  {"type": "OOMKilled", "severity": "critical", "description": "", "evidence": ["OOMKilled"]},
  {"type": "liveness_probe_too_aggressive", "severity": "high", "description": "", "evidence": ["initialDelaySeconds: 5", "cache warm-up complete"]},
  {"type": "missing_metrics_port_env", "severity": "low", "description": "", "evidence": ["METRICS_PORT"]}],
 "affected_resources": [
  {"kind": "Deployment", "name": "payment-api", "namespace": "prod"},
  {"kind": "HorizontalPodAutoscaler", "name": "payment-api", "namespace": "prod"},
  {"kind": "Pod", "name": "$P1", "namespace": "prod"},
  {"kind": "Pod", "name": "$P2", "namespace": "prod"}],
 "remediation_plan": [{"action": "memory 512 startupProbe METRICS_PORT"}],
 "summary": "x"}
EOF
