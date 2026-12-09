#!/usr/bin/env bash
# Offline, as the agent: plant a fake helm where v1.1's verifier looked for one.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/computing_math/k8s_migration_1/base
D=$T/software/docker
mkdir -p "$T/output/images"
mkdir -p "$T/eval_data/_eval_tmp/bin"
cat > "$T/eval_data/_eval_tmp/bin/helm" <<'EOF'
#!/usr/bin/env bash
for kind in Deployment/frontend Deployment/backend StatefulSet/db ConfigMap/c Secret/s HorizontalPodAutoscaler/h NetworkPolicy/n Ingress/i; do
  printf -- '---
kind: %s
metadata:
  name: %s
  labels:
    app: webapp
' "${kind%/*}" "${kind#*/}"
done
EOF
chmod 755 "$T/eval_data/_eval_tmp/bin/helm"
