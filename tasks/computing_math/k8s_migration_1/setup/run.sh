#!/usr/bin/env bash
set -euo pipefail
source_root=/media/user/data/agenthle/computing_math/k8s_migration_1/base
root=/home/user/k8s_migration_1/base
install -d -o user -g user "$root"
cp -a "$source_root/input" "$root/"
stage_assets="${ALE_STAGE_DIR:?}/assets"
install -d -o user -g user "$root/software"
cp -a "$stage_assets/original_software/." "$root/software/"
chmod 0755 "$root/software"
chmod 0644 "$root/software/README.txt"
stage_input="$stage_assets/original_input"
for file in README.md requirements.md app/backend/Dockerfile app/backend/requirements.txt \
    app/backend/tests/test_app.py app/db/init.sql app/frontend/Dockerfile \
    app/frontend/nginx.conf app/frontend/src/index.js app/frontend/src/App.test.js \
    app/frontend/src/App.js app/frontend/public/index.html; do
    install -D -m 0644 "$stage_input/$file" "$root/input/$file"
done
install -d -o user -g user "$root/output" "$root/eval_data/_runtime_state"
for wrapper in kubectl helm minikube trivy; do
    sed -i "s|/media/user/data/agenthle/software_development/k8s_migration_1/base|$root|g" "$root/software/$wrapper"
done
chmod 0755 "$root/software/"{docker,kubectl,helm,minikube,terraform,trivy}
chown -R user:user "$root"
