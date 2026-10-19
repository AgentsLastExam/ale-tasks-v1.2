#!/usr/bin/env bash
set -euo pipefail
source_root=/media/user/data/agenthle/computing_math/k8s_migration_1/base
root=/home/user/k8s_migration_1/base
install -d -o user -g user "$root"
cp -a "$source_root/input" "$source_root/software" "$root/"
install -d -o user -g user "$root/output" "$root/eval_data/_runtime_state"
for wrapper in kubectl helm minikube trivy; do
    sed -i "s|/media/user/data/agenthle/software_development/k8s_migration_1/base|$root|g" "$root/software/$wrapper"
done
chmod 0755 "$root/software/"{docker,kubectl,helm,minikube,terraform,trivy}
chown -R user:user "$root"
