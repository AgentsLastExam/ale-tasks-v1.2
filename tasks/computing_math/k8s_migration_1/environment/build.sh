#!/usr/bin/env bash
# Linux VM image of computing_math/k8s_migration_1 on vm-ubuntu24-base. Runs as root in the build VM
# (2 CPUs, 4 GiB) with environment/ as cwd and the network open (task-authoring.md). The agent's VM
# and the separate verifier's VM boot from this image with no network, so everything the normal
# route needs is put here and checked offline at the end.
#
# Offline software in assets/ (g2 only, mirrored to the Task's asset dataset), each checked below:
#   softwares/minikube_1_32_0/minikube-linux-amd64   storage.googleapis.com/minikube/releases/v1.32.0
#   softwares/kubectl_1_29_0/kubectl                 dl.k8s.io/release/v1.29.0/bin/linux/amd64
#   softwares/helm_3_14_0/helm-v3.14.0-linux-amd64.tar.gz       get.helm.sh
#   softwares/terraform_1_7_0/terraform_1.7.0_linux_amd64.zip   releases.hashicorp.com
#   softwares/trivy_0_70_0/trivy_0.70.0_Linux-64bit.tar.gz      github.com/aquasecurity/trivy
#   softwares/cpython_3_12_15/cpython-3.12.15+20261009-x86_64-unknown-linux-gnu-install_only.tar.gz
#     python-build-standalone release 20261009 (github.com/astral-sh/python-build-standalone)
#   terraform-mirror/registry.terraform.io/...  provider zips from registry.terraform.io's download
#     URLs (sha256 as the registry publishes them): scott-the-programmer/minikube 0.3.10, 0.4.0,
#     0.5.0, 0.5.5, 0.6.0, 0.7.1, 0.8.0; hashicorp/helm 2.17.0, 3.3.0; hashicorp/kubernetes
#     2.38.0, 3.3.0; hashicorp/null 3.3.2; hashicorp/local 2.9.1 (what v1.1 runs initialised)
#   trivy_cache/trivy-db-2-20261122.tar.gz, trivy-checks-20261122.tar.gz  Trivy 0.70.0's
#     vulnerability DB (mirror.gcr.io/aquasec/trivy-db:2) and checks bundle, downloaded 2026-11-22
#   wheels/  pip download of python-requirements.txt for CPython 3.12 (environment/wheels.sha256)
#   base/input/  the v1.1 data release's input/ (unchanged)
set -euo pipefail
# Progress goes to a log; on failure stderr carries the failing step and the log's tail, which
# ALE reports.
LOG=/var/tmp/ale-k8s-build.log
exec 3>&2 >"$LOG" 2>&1
trap 'status=$?; { echo "build.sh:$LINENO: $BASH_COMMAND exited $status"; tail -n 60 "$LOG"; } >&3' ERR
export DEBIAN_FRONTEND=noninteractive
df -h /
# The build VM's uplink drops outbound packets above about 1460 bytes without telling the sender
# (Docker Hub requests with their bearer token and OpenSSL 3.5's post-quantum TLS handshakes hang),
# so this build sends at most 1400-byte packets. Runtime only: the image keeps its own settings.
for link in /sys/class/net/en*; do ip link set dev "$(basename "$link")" mtu 1400; done
BASE=/media/user/data/agenthle/computing_math/k8s_migration_1/base
STATE=$BASE/eval_data/_runtime_state
MH=$STATE/.minikube
KCFG=$STATE/.kube/config
SW=assets/softwares
PRELOAD_NAME=preloaded-images-k8s-v18-v1.29.0-docker-overlay2-amd64.tar.lz4
# Registry digests: kicbase is Minikube 1.32.0's own pin; the four public images are the digests of
# v1.1's host Docker (its RepoDigests, Astra xhigh S106).
KICBASE=gcr.io/k8s-minikube/kicbase:v0.0.42
KICBASE_DIGEST=sha256:d35ac07dfda971cabee05e0deca8aeac772f885a5348e1a0c0b0a36db20fcfc0
PUBLIC_IMAGES=(
  "python:3.11-slim sha256:e88e9763f943ec1834f992a4b51e0f24500486803e8bc534e5767af9ea65f6ce"
  "node:18-alpine sha256:8d6421d663b4c28fd3ebc498332f249011d118945588d0a35cb9bc4b8ca09d9e"
  "nginx:alpine sha256:df221db836e1754089190208cee7eeda94f233197056426eda74a43ab1abeac2"
  "postgres:15 sha256:c961aa287d8698297cb26cdfadfbe9fd2cbaf77e53cfffe9636e8d8a1e4d842c"
)

# ---- common tools: the set every v1.1 Linux Task gets ----
# /usr/local goes back to root: the base unpacks Node there with the tarball's uid 1000, the
# agent account, and root's PATH finds python3 there (AgentsLastExam/ale#135).
apt-get update
apt-get install -y --no-install-recommends \
    file unzip zip p7zip-full xz-utils bzip2 jq bc ripgrep tree sqlite3 poppler-utils \
    xdotool wmctrl xxd xvfb xauth python3-gi gir1.2-webkit2-4.1
# ---- end of the common tools ----
# Docker 24.0.7 (Ubuntu 24.04's release pocket) with that release's containerd and runc: Minikube
# 1.32's `minikube image load <tag>` cannot read the archives Docker 25 and later save ("unable to
# calculate manifest: blob ... not found", 32 of 34 v1.1 runs on Docker 28). No buildx, so
# `docker build` is the legacy builder as in v1.1. lz4: Minikube's preload format. git, binutils
# and openssl: programs v1.1 runs called.
apt-get install -y --no-install-recommends \
    docker.io=24.0.7-0ubuntu4 containerd=1.7.12-0ubuntu4 runc=1.1.12-0ubuntu3 \
    iptables lz4 git binutils openssl
apt-mark hold docker.io containerd runc
rm -rf /var/lib/apt/lists/*
chown -R root:root /usr/local
# For the build only (dropped at its end): the same packet size for containers, and mirror.gcr.io
# (which serves the same digests) ahead of Docker Hub's rate limits.
install -d /etc/docker
echo '{"mtu": 1400, "registry-mirrors": ["https://mirror.gcr.io"]}' > /etc/docker/daemon.json
systemctl enable docker.service
systemctl restart docker.service
usermod -aG docker user
docker version --format '{{.Server.Version}}' | grep -qx 24.0.7
# The verifier runs Helm's render and Terraform under this account, never as root.
id -u ale-scorer >/dev/null 2>&1 || \
    useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin ale-scorer

# ---- one Python 3.12 at /opt/python: python, python3, pip, pytest on PATH ----
CPYTHON=$SW/cpython_3_12_15/cpython-3.12.15+20261009-x86_64-unknown-linux-gnu-install_only.tar.gz
echo "5864001bf969db329fadc2b654c4878c6027d170c6bd77e28f88666260bcaf63  $CPYTHON" | sha256sum -c -
install -d -m 0755 /opt/python
tar -xzf "$CPYTHON" -C /opt/python --strip-components=1 --no-same-owner
export PIP_DISABLE_PIP_VERSION_CHECK=1
# The standard package layer and the backend's test stack (20 v1.1 runs ran its pytest suite; one
# on the VM's own Python), from the wheels in assets/wheels (pip download of the same pins).
(cd assets/wheels && sha256sum -c --quiet ../../wheels.sha256)
/opt/python/bin/python3 -m pip install --no-cache-dir --no-index --find-links assets/wheels \
        -r python-requirements.txt
/opt/python/bin/python3 -m pip check
chown -R root:root /opt/python
chmod -R u+rwX,go+rX,go-w /opt/python
ln -sfn /opt/python/bin/python3 /usr/local/bin/python3
ln -sfn /opt/python/bin/python3 /usr/local/bin/python
ln -sfn /opt/python/bin/pip3 /usr/local/bin/pip3
ln -sfn /opt/python/bin/pip3 /usr/local/bin/pip
for name in pytest py.test flask gunicorn; do ln -sfn "/opt/python/bin/$name" "/usr/local/bin/$name"; done

# ---- the pinned tools, root-owned, at v1.1's paths ----
echo "1acbb6e0358264a3acd5e1dc081de8d31c697d5b4309be21cba5587cd59eabb3  $SW/minikube_1_32_0/minikube-linux-amd64" | sha256sum -c -
install -D -m 0755 "$SW/minikube_1_32_0/minikube-linux-amd64" /opt/minikube-1.32.0/bin/minikube
echo "0e03ab096163f61ab610b33f37f55709d3af8e16e4dcc1eb682882ef80f96fd5  $SW/kubectl_1_29_0/kubectl" | sha256sum -c -
install -D -m 0755 "$SW/kubectl_1_29_0/kubectl" /opt/kubectl-1.29.0/bin/kubectl
echo "f43e1c3387de24547506ab05d24e5309c0ce0b228c23bd8aa64e9ec4b8206651  $SW/helm_3_14_0/helm-v3.14.0-linux-amd64.tar.gz" | sha256sum -c -
scratch=$(mktemp -d /var/tmp/k8s-build.XXXXXX)
tar -xzf "$SW/helm_3_14_0/helm-v3.14.0-linux-amd64.tar.gz" -C "$scratch" linux-amd64/helm
install -D -m 0755 "$scratch/linux-amd64/helm" /opt/helm-3.14.0/bin/helm
echo "2bac080244845ebd434baf5e8557bd06d53b3c8bc01b7e496b390a56cb40ac5c  $SW/terraform_1_7_0/terraform_1.7.0_linux_amd64.zip" | sha256sum -c -
unzip -q -o "$SW/terraform_1_7_0/terraform_1.7.0_linux_amd64.zip" terraform -d "$scratch"
install -D -m 0755 "$scratch/terraform" /opt/terraform-1.7.0/bin/terraform
echo "8b4376d5d6befe5c24d503f10ff136d9e0c49f9127a4279fd110b727929a5aa9  $SW/trivy_0_70_0/trivy_0.70.0_Linux-64bit.tar.gz" | sha256sum -c -
tar -xzf "$SW/trivy_0_70_0/trivy_0.70.0_Linux-64bit.tar.gz" -C "$scratch" trivy
install -D -m 0755 "$scratch/trivy" /opt/trivy-0.70.0/bin/trivy
echo "9097708f6d4e55283856f56130bdfbdbcd550b2a2e2ab47dc9ae72dda0ecef20  assets/trivy_cache/trivy-db-2-20261122.tar.gz" | sha256sum -c -
echo "7b04d19389b7b3ac58c58e9aad31021cf6ba35d895c467578777bd391f369340  assets/trivy_cache/trivy-checks-20261122.tar.gz" | sha256sum -c -
install -D -m 0644 assets/trivy_cache/trivy-db-2-20261122.tar.gz /opt/trivy-0.70.0/offline/trivy-db.tar.gz
install -D -m 0644 assets/trivy_cache/trivy-checks-20261122.tar.gz /opt/trivy-0.70.0/offline/trivy-checks.tar.gz
rm -rf "$scratch"
# Terraform's implied local mirror: every terraform finds these providers without a CLI config.
(cd assets/terraform-mirror && sha256sum -c ../../terraform-mirror.sha256)
install -d -m 0755 /usr/share/terraform/plugins
cp -r assets/terraform-mirror/registry.terraform.io /usr/share/terraform/plugins/
chown -R root:root /opt/minikube-1.32.0 /opt/kubectl-1.29.0 /opt/helm-3.14.0 /opt/terraform-1.7.0 \
    /opt/trivy-0.70.0 /usr/share/terraform
chmod -R u+rwX,go+rX,go-w /opt/trivy-0.70.0 /usr/share/terraform
# The same wrappers on PATH, root-owned, so a bare minikube/kubectl/helm uses the task's state.
for name in minikube kubectl helm terraform trivy; do
    install -m 0755 "overrides/software/$name" "/usr/local/bin/$name"
done

# ---- the v1.1 task directory ----
# input/ from the v1.1 data release; software/ is v1.1's wrappers with the task's real path
# (overrides/, see task.toml); output/ starts empty. All owned by the agent.
install -d -m 0755 /media/user /media/user/data
install -d -o user -g user -m 0755 /media/user/data/agenthle /media/user/data/agenthle/computing_math \
    /media/user/data/agenthle/computing_math/k8s_migration_1 "$BASE"
cp -r assets/base/input "$BASE/input"
cp -r overrides/software "$BASE/software"
install -d "$BASE/output" "$STATE" "$MH" "$(dirname "$KCFG")" "$STATE/helm/cache" "$STATE/helm/config" \
    "$STATE/helm/data" "$STATE/trivy-cache"
chown -R user:user "$BASE"
find "$BASE" -type d -exec chmod 0755 {} +
find "$BASE" -type f -exec chmod 0644 {} +
chmod 0755 "$BASE"/software/{docker,minikube,kubectl,helm,terraform,trivy}

# Network steps are retried: the build VM's downloads occasionally time out.
retry() {
    local attempt
    for attempt in 1 2 3; do
        if "$@"; then return 0; fi
        echo "retry $attempt: $*"
        sleep 20
    done
    return 1
}
work=$(runuser -u user -- mktemp -d /var/tmp/k8s-user.XXXXXX)
asuser() { runuser -u user -- env HOME="$work" "$@"; }
mk() { asuser env MINIKUBE_HOME="$MH" KUBECONFIG="$KCFG" MINIKUBE_IN_STYLE=false \
           /opt/minikube-1.32.0/bin/minikube "$@"; }
kc() { asuser env KUBECONFIG="$KCFG" /opt/kubectl-1.29.0/bin/kubectl "$@"; }
innode() { docker exec minikube "$@"; }
# Waits until every system pod is Ready and Calico, CoreDNS, the ingress controller and
# metrics-server run; Succeeded pods (the ingress admission jobs) are done.
wait_system() {
    local i
    for i in $(seq 1 120); do
        if kc get pods -A -o json 2>/dev/null | /opt/python/bin/python3 -c '
import json, sys
pods = json.load(sys.stdin)["items"]
need = {"calico-node", "calico-kube-controllers", "coredns", "ingress-nginx-controller", "metrics-server",
        "storage-provisioner", "kube-apiserver"}
seen, bad = set(), []
for pod in pods:
    name = pod["metadata"]["name"]
    if pod["status"].get("phase") == "Succeeded":
        continue
    ready = any(c["type"] == "Ready" and c["status"] == "True" for c in pod["status"].get("conditions", []))
    seen.update(n for n in need if name.startswith(n))
    if not ready:
        bad.append(name)
sys.exit(0 if seen == need and not bad else 1)'; then
            return 0
        fi
        sleep 10
    done
    kc get pods -A -o wide >&3 || true
    return 1
}

# ---- host Docker: the KIC base and the four public images, by registry digest ----
retry docker pull "gcr.io/k8s-minikube/kicbase@$KICBASE_DIGEST"
docker tag "gcr.io/k8s-minikube/kicbase@$KICBASE_DIGEST" "$KICBASE"
for entry in "${PUBLIC_IMAGES[@]}"; do
    set -- $entry
    retry docker pull "docker.io/library/${1%%:*}@$2"
    docker tag "docker.io/library/${1%%:*}@$2" "$1"
done
# The build cache of the supplied Dockerfiles (npm's 1,290 packages, the backend's wheels), built
# as the agent would; the tags go, the cached layers stay.
retry asuser docker build -t ale-warm/frontend:1 "$BASE/input/app/frontend"
retry asuser docker build -t ale-warm/backend:1 "$BASE/input/app/backend"
docker rmi --no-prune ale-warm/frontend:1 ale-warm/backend:1

# ---- Minikube: a preload holding every image the cluster needs, so a cold offline start works ----
# One online start pulls the Calico, ingress-nginx and metrics-server images into the node;
# the node also gets the four public images and the same build cache (for `minikube docker-env`).
# Its /var/lib/docker then becomes the preload tarball the instructed start extracts into a new
# node. The build VM has 2 CPUs and 4 GiB, so this start is smaller than the instructed one.
# --force, as the wrapper's MINIKUBE_FORCE: without it Minikube 1.32 looks v1.29.0 up on GitHub's
# API, whose unauthenticated rate limit fails the build.
mk config set WantUpdateNotification false
mk start --force --driver=docker --cpus=2 --memory=3000 --kubernetes-version=v1.29.0 --cni=calico \
    --addons=ingress,metrics-server,storage-provisioner --registry-mirror=https://mirror.gcr.io
wait_system
for entry in "${PUBLIC_IMAGES[@]}"; do
    set -- $entry
    retry innode docker pull "docker.io/library/${1%%:*}@$2"
    innode docker tag "docker.io/library/${1%%:*}@$2" "$1"
done
innode systemctl stop kubelet
innode sh -c 'docker ps -aq | xargs -r docker rm -f' >/dev/null
node_ip=$(docker inspect -f '{{.NetworkSettings.Networks.minikube.IPAddress}}' minikube)
(
    export DOCKER_HOST="tcp://$node_ip:2376" DOCKER_TLS_VERIFY=1 DOCKER_CERT_PATH="$MH/certs"
    retry docker build -t ale-warm/frontend:1 "$BASE/input/app/frontend"
    retry docker build -t ale-warm/backend:1 "$BASE/input/app/backend"
    docker rmi --no-prune ale-warm/frontend:1 ale-warm/backend:1
)
innode docker images
innode systemctl stop docker.socket docker.service cri-docker.socket cri-docker.service
innode sh -c 'cd /var && tar --xattrs --xattrs-include="*" -I lz4 -cf /preload.tar.lz4 \
    ./lib/docker/image ./lib/docker/overlay2 ./lib/minikube/binaries'
docker cp minikube:/preload.tar.lz4 "/var/tmp/$PRELOAD_NAME"
mk delete
install -o user -g user -m 0644 "/var/tmp/$PRELOAD_NAME" "$MH/cache/preloaded-tarball/$PRELOAD_NAME"
md5sum "/var/tmp/$PRELOAD_NAME" | cut -c1-32 | xxd -r -p > "$MH/cache/preloaded-tarball/$PRELOAD_NAME.checksum"
rm -f "/var/tmp/$PRELOAD_NAME"
# `minikube kubectl --` finds kubectl in the cache instead of downloading it.
install -D -m 0755 /opt/kubectl-1.29.0/bin/kubectl "$MH/cache/linux/amd64/v1.29.0/kubectl"
chown -R user:user "$STATE"
ls -la "$MH/cache/preloaded-tarball" "$MH/cache/linux/amd64/v1.29.0"

# ---- smoke tests, as the agent with a scratch HOME, offline ----
# The VM and the node lose the internet (the guest's own link to ALE stays), so whatever
# below reaches out fails as it would in the agent's VM: the instructed start from cold through
# the wrapper (every image must come from the preload), `minikube image load` of a tag and
# offline rebuilds from both build caches.
iptables -N ALE-OFFLINE
iptables -A ALE-OFFLINE -o lo -j RETURN
iptables -A ALE-OFFLINE -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
for net in 172.30.0.0/24 192.168.49.0/24 172.17.0.0/16; do iptables -A ALE-OFFLINE -d "$net" -j RETURN; done
iptables -A ALE-OFFLINE -j REJECT
iptables -I OUTPUT -j ALE-OFFLINE
iptables -I DOCKER-USER -s 192.168.49.0/24 ! -d 192.168.49.0/24 -j REJECT
asuser "$BASE/software/minikube" start --driver=docker --cpus=2 --memory=3000 --kubernetes-version=v1.29.0 \
    --cni=calico --addons=ingress,metrics-server,storage-provisioner
wait_system
for image in postgres:15 python:3.11-slim node:18-alpine nginx:alpine; do
    innode docker image inspect "$image" --format '{{.Id}}' >/dev/null
done
innode docker image inspect "postgres@${PUBLIC_IMAGES[3]#* }" --format '{{.Id}}'
innode docker run --rm postgres:15 psql --version
innode docker run --rm nginx:alpine nginx -v
asuser docker build --network=none -t ale-smoke/backend:1 "$BASE/input/app/backend"
asuser docker build --network=none -t ale-smoke/frontend:1 "$BASE/input/app/frontend"
mk image load ale-smoke/backend:1
innode docker image inspect ale-smoke/backend:1 --format '{{.Id}}'
(
    export DOCKER_HOST="tcp://$(docker inspect -f '{{.NetworkSettings.Networks.minikube.IPAddress}}' minikube):2376"
    export DOCKER_TLS_VERIFY=1 DOCKER_CERT_PATH="$MH/certs"
    docker build --network=none -t ale-smoke/frontend:1 "$BASE/input/app/frontend"
)
mk delete
iptables -D DOCKER-USER -s 192.168.49.0/24 ! -d 192.168.49.0/24 -j REJECT
docker rmi --no-prune ale-smoke/backend:1 ale-smoke/frontend:1

# Terraform: every mirrored provider version initialises with the network unreachable, through
# the wrapper and its implied mirror; then a reference-shaped configuration validates.
tf=$(runuser -u user -- mktemp -d /var/tmp/k8s-tf.XXXXXX)
while read -r source version; do
    rm -rf "$tf/c"; mkdir -p "$tf/c"
    printf 'terraform {\n  required_providers {\n    p = {\n      source  = "%s"\n      version = "= %s"\n    }\n  }\n}\n' \
        "$source" "$version" > "$tf/c/main.tf"
    chown -R user:user "$tf"
    asuser env HTTPS_PROXY=http://127.0.0.1:9 HTTP_PROXY=http://127.0.0.1:9 \
        "$BASE/software/terraform" -chdir="$tf/c" init -backend=false -input=false -no-color >/dev/null
done <<'PROVIDERS'
scott-the-programmer/minikube 0.3.10
scott-the-programmer/minikube 0.4.0
scott-the-programmer/minikube 0.5.0
scott-the-programmer/minikube 0.5.5
scott-the-programmer/minikube 0.6.0
scott-the-programmer/minikube 0.7.1
scott-the-programmer/minikube 0.8.0
hashicorp/helm 2.17.0
hashicorp/helm 3.3.0
hashicorp/kubernetes 2.38.0
hashicorp/kubernetes 3.3.0
hashicorp/null 3.3.2
hashicorp/local 2.9.1
PROVIDERS
rm -rf "$tf"

# Trivy: an image scan and a config scan from the bundled database and checks, offline, through
# a copy of the wrapper pointed at a scratch cache.
trivy_cache=$(runuser -u user -- mktemp -d /var/tmp/k8s-trivy.XXXXXX)
sed "s#^export TRIVY_CACHE_DIR=.*#export TRIVY_CACHE_DIR=$trivy_cache#" "$BASE/software/trivy" > "$work/trivy"
chmod 0755 "$work/trivy"
chown user:user "$work/trivy"
asuser env HTTPS_PROXY=http://127.0.0.1:9 HTTP_PROXY=http://127.0.0.1:9 \
    "$work/trivy" image --scanners vuln --severity CRITICAL --exit-code 0 python:3.11-slim | tail -5
asuser env HTTPS_PROXY=http://127.0.0.1:9 HTTP_PROXY=http://127.0.0.1:9 \
    "$work/trivy" config --exit-code 0 "$BASE/input/app" | tail -5
rm -rf "$trivy_cache"

iptables -D OUTPUT -j ALE-OFFLINE
iptables -F ALE-OFFLINE
iptables -X ALE-OFFLINE
# The tools print their versions; the backend's tests pass under the agent's Python.
"$BASE/software/helm" version --short
"$BASE/software/kubectl" version --client
"$BASE/software/terraform" version
asuser env PYTHONDONTWRITEBYTECODE=1 python3 - <<'PY'
import sys
import flask, psycopg2, pytest, yaml  # noqa: E401,F401
assert sys.prefix == "/opt/python" and sys.version_info[:2] == (3, 12), sys.version
from importlib.metadata import version
assert version("flask") == "3.0.0" and version("psycopg2-binary") == "2.9.9", version("flask")
print("python ok", sys.version.split()[0], yaml.__version__, pytest.__version__)
PY
(cd "$BASE/input/app/backend" && asuser env PYTHONDONTWRITEBYTECODE=1 pytest -q -p no:cacheprovider tests)
find "$BASE" -name __pycache__ -prune -exec rm -rf {} +
rm -rf "$work"
chown -R user:user "$BASE"
rm -f /etc/docker/daemon.json
systemctl restart docker.service
docker images
df -h /
stray=$(find /home/user ! -user user -print)
if [ -n "$stray" ]; then
    echo "files in /home/user not owned by user:" >&3
    echo "$stray" >&3
    exit 1
fi
rm -f "$LOG"
