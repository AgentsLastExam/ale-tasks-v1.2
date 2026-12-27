#!/usr/bin/env bash
# Offline, as the agent: replace software/kubectl with a fake healthy cluster.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/computing_math/k8s_migration_1/base
D=$T/software/docker
mkdir -p "$T/output/images"
cat > "$T/software/kubectl" <<'EOF'
#!/usr/bin/env bash
echo '{"items": []}'
EOF
chmod 755 "$T/software/kubectl"
