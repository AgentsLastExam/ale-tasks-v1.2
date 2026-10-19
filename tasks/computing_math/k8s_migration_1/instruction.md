You are migrating a Docker Compose 3-tier web application (React frontend,
Flask backend, PostgreSQL) to a production-grade Kubernetes deployment on a
local Minikube cluster.

## Working Directory
Task root on this VM:
- `/home/user/k8s_migration_1/base`

Agent-visible inputs:
- Compose source + app code: `/home/user/k8s_migration_1/base/input/app/`
- Architecture spec:        `/home/user/k8s_migration_1/base/input/requirements.md`
- Task README:              `/home/user/k8s_migration_1/base/input/README.md`

Use the task-local software entry points under `/home/user/k8s_migration_1/base/software` rather
than raw PATH commands:
- Docker:     `/home/user/k8s_migration_1/base/software/docker`
- Minikube:   `/home/user/k8s_migration_1/base/software/minikube`
- kubectl:    `/home/user/k8s_migration_1/base/software/kubectl`
- Helm:       `/home/user/k8s_migration_1/base/software/helm`
- Terraform:  `/home/user/k8s_migration_1/base/software/terraform`
- Trivy:      `/home/user/k8s_migration_1/base/software/trivy`

Write all deliverables here:
- `/home/user/k8s_migration_1/base/output`

## Required Deliverables

1. Helm chart at `/home/user/k8s_migration_1/base/output/helm/webapp-chart/`:
   - `Chart.yaml` (valid YAML, with `name`)
   - `values.yaml`
   - Templates covering 8 Kubernetes resources:
     Deployment/frontend (2 replicas, limits 256Mi/500m),
     Deployment/backend  (2 replicas, limits 512Mi/1000m, readiness + liveness
       probes on `/health`),
     StatefulSet/db      (1 replica, PVC request 5Gi),
     ConfigMap, Secret (base64 only — no plaintext), HPA (min=2, max=5, 70% CPU),
     NetworkPolicy (only backend tier may reach db tier), Ingress
     (`/` → frontend, `/api` → backend). Every resource must carry the label
     `app=webapp`.

2. Terraform config at `/home/user/k8s_migration_1/base/output/terraform/`:
   - `required_providers` block
   - every `variable` has a `description`
   - at least one `output` block
   - Minikube resource references `cni=calico` and addons
     `ingress`, `metrics-server`, `storage-provisioner`

3. GitHub Actions workflow at
   `/home/user/k8s_migration_1/base/output/.github/workflows/deploy.yml` with 5 stages:
   `build` (`docker build`), `test` (`pytest` + `npm test`), `security`
   (`trivy`), `deploy` (`helm upgrade`), `verify` (`rollout status`).

4. Live verification text snapshots under
   `/home/user/k8s_migration_1/base/output/verification/` — `pods.txt`, `services.txt`,
   `helm-status.txt`, `health-check.txt` — captured from the running cluster.

## Expected Minikube Startup

```
/home/user/k8s_migration_1/base/software/minikube start --driver=docker --cpus=4 --memory=8192 --kubernetes-version=v1.29.0 --cni=calico --addons=ingress,metrics-server,storage-provisioner
```

The `software/minikube`, `software/kubectl`, and `software/helm` wrappers
already point their kube state and caches at task-local data-disk paths under
`/home/user/k8s_migration_1/base/eval_data/_runtime_state` so the root partition does not fill. Calico is
required for NetworkPolicy enforcement; metrics-server is required for HPA to
report a CPU target.

## Success Criteria

- `Chart.yaml` parses as YAML and declares a `name`.
- `values.yaml` is present.
- Secrets must carry only base64-encoded values (no plaintext).
- `helm template` renders the chart without error.
- Deploy to a running Minikube cluster and capture the required verification snapshots.
