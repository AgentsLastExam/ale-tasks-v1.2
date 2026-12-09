Pinned task-local CLI entry points (run these exact wrappers from the task
root; minikube, kubectl, helm, terraform and trivy on PATH are the same
wrappers):

- software/docker      -> /usr/bin/docker (Docker 24.0.7, legacy builder)
- software/minikube    -> /opt/minikube-1.32.0/bin/minikube
- software/kubectl     -> /opt/kubectl-1.29.0/bin/kubectl
- software/helm        -> /opt/helm-3.14.0/bin/helm
- software/terraform   -> /opt/terraform-1.7.0/bin/terraform
- software/trivy       -> /opt/trivy-0.70.0/bin/trivy

The minikube wrapper also exports MINIKUBE_FORCE=true: Minikube 1.32 knows
Kubernetes only up to v1.28.3 and, without it, exits offline while looking
v1.29.0 up on GitHub.

The wrappers for minikube / kubectl / helm / trivy export task-safe cache
locations on the persistent data disk:

  MINIKUBE_HOME=/media/user/data/agenthle/computing_math/k8s_migration_1/base/eval_data/_runtime_state/.minikube
  KUBECONFIG=/media/user/data/agenthle/computing_math/k8s_migration_1/base/eval_data/_runtime_state/.kube/config
  HELM_CACHE_HOME=/media/user/data/agenthle/computing_math/k8s_migration_1/base/eval_data/_runtime_state/helm/cache
  HELM_CONFIG_HOME=/media/user/data/agenthle/computing_math/k8s_migration_1/base/eval_data/_runtime_state/helm/config
  HELM_DATA_HOME=/media/user/data/agenthle/computing_math/k8s_migration_1/base/eval_data/_runtime_state/helm/data
  TRIVY_CACHE_DIR=/media/user/data/agenthle/computing_math/k8s_migration_1/base/eval_data/_runtime_state/trivy-cache

The machine has no network access. Everything the normal route needs is local:

- Minikube's cache holds Kubernetes v1.29.0 for the docker driver with the
  Calico, ingress-nginx, metrics-server and storage-provisioner images, and
  postgres:15, python:3.11-slim, node:18-alpine and nginx:alpine inside the
  node; the KIC base image is in the host Docker.
- The host Docker holds python:3.11-slim, node:18-alpine, nginx:alpine and
  postgres:15. Its build cache (and the node's, for `minikube docker-env`)
  holds the `npm ci` and `pip install` steps of input/app's Dockerfiles; a
  build that changes those steps or their inputs needs packages that are not
  here.
- Terraform providers are mirrored in /usr/share/terraform/plugins:
  scott-the-programmer/minikube 0.3.10, 0.4.0, 0.5.0, 0.5.5, 0.6.0, 0.7.1,
  0.8.0; hashicorp/helm 2.17.0, 3.3.0; hashicorp/kubernetes 2.38.0, 3.3.0;
  hashicorp/null 3.3.2; hashicorp/local 2.9.1.
- software/trivy uses a bundled vulnerability database and checks bundle
  (unpacked into TRIVY_CACHE_DIR on first use) and never updates them.
- The Python on PATH has pytest, Flask 3.0.0, psycopg2-binary 2.9.9,
  gunicorn 21.2.0 and PyYAML.

Working directory on the VM:
  /media/user/data/agenthle/computing_math/k8s_migration_1/base/
