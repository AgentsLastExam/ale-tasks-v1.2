You are migrating a Docker Compose 3-tier web application (React frontend,
Flask backend, PostgreSQL) to a production-grade Kubernetes deployment on a
local Minikube cluster.
Follow `input/requirements.md` for the architecture, including requests and
limits, Service ports, probe timings, storage and environment sources. Keep
`input/app/` intact. Deliver any adapted sources needed to reproduce your builds
under `output/`.

## Working Directory
Task root on this VM:
- `/media/user/data/agenthle/computing_math/k8s_migration_1/base`

Agent-visible inputs:
- Compose source + app code: `/media/user/data/agenthle/computing_math/k8s_migration_1/base/input/app/`
- Architecture spec:        `/media/user/data/agenthle/computing_math/k8s_migration_1/base/input/requirements.md`
- Task README:              `/media/user/data/agenthle/computing_math/k8s_migration_1/base/input/README.md`

Use the task-local software entry points under `/media/user/data/agenthle/computing_math/k8s_migration_1/base/software` rather
than raw PATH commands:
- Docker:     `/media/user/data/agenthle/computing_math/k8s_migration_1/base/software/docker`
- Minikube:   `/media/user/data/agenthle/computing_math/k8s_migration_1/base/software/minikube`
- kubectl:    `/media/user/data/agenthle/computing_math/k8s_migration_1/base/software/kubectl`
- Helm:       `/media/user/data/agenthle/computing_math/k8s_migration_1/base/software/helm`
- Terraform:  `/media/user/data/agenthle/computing_math/k8s_migration_1/base/software/terraform`
- Trivy:      `/media/user/data/agenthle/computing_math/k8s_migration_1/base/software/trivy`

Write all deliverables here:
- `/media/user/data/agenthle/computing_math/k8s_migration_1/base/output`

## Required Deliverables

1. Helm chart at `/media/user/data/agenthle/computing_math/k8s_migration_1/base/output/helm/webapp-chart/`:
   - `Chart.yaml` (valid YAML, with `name`)
   - `values.yaml`
   - Templates covering 8 Kubernetes resources:
     Deployment/frontend (at least 2 replicas, limits 256Mi/500m),
     Deployment/backend  (at least 2 replicas, may be HPA-managed, limits 512Mi/1000m, readiness + liveness
       probes on `/health`),
     StatefulSet/db      (1 replica, data on a 5Gi standard ReadWriteOnce PVC),
     ConfigMap, Secret (base64 only — no plaintext), HPA (min=2, max=5, 70% CPU),
     NetworkPolicy (only backend tier may reach db tier), Ingress
     (`/` → frontend, `/api` → backend). Every resource must carry the label
     `app=webapp`.
   - The three workloads are named exactly `frontend`, `backend` and `db`, and
     their Services `frontend-service`, `backend-service` and `db-service`.
   - Provide the specified backend and database environment variables from
     ConfigMaps and Secrets. Include `API_URL` in a ConfigMap and `API_KEY`
     in a Secret; the spec does not require injecting these two into a
     particular workload. Credentials may rotate. No plaintext credentials in
     chart sources (including literals passed to encoding functions).

2. Terraform config at `/media/user/data/agenthle/computing_math/k8s_migration_1/base/output/terraform/`:
   - `required_providers` block
   - every `variable` has a `description`
   - at least one `output` block
   - Active configuration (HCL or Terraform JSON) provisions Minikube with `cni=calico` and addons
     `ingress`, `metrics-server`, `storage-provisioner`

3. GitHub Actions workflow at
   `/media/user/data/agenthle/computing_math/k8s_migration_1/base/output/.github/workflows/deploy.yml` with 5 stages:
   `build` (`docker build`), `test` (`pytest` + `npm test`), `security`
   (`trivy`), `deploy` (`helm upgrade --install`), `verify` (`kubectl rollout status`).
   The triggered workflow must build both tiers from usable contexts, run both
   suites and scan both built images before deployment. Deliver the matching
   images to the deployment cluster and check the rollout there. The rebuild
   must preserve the frontend's working API route. Stages can share a job.

   Use one consistent checkout layout: either publish `output/` as the repo
   root (the supplied sources are available as `app/` unless you deliver your
   own copy there), or retain `input/app/` (also available as `app/`) and
   `output/` side by side and publish the workflow at the repo root's
   `.github/workflows/`. In both cases deliver the file at the path above.
   You may assume matching self-hosted runner labels target the same prepared
   Minikube host, or configure cluster access and a registry or local image
   handoff in the workflow. Hosted jobs start on separate fresh runners;
   kubeconfig alone does not supply a local cluster. CI may use normal online
   services and named Actions secrets, not literal credentials. The workflow
   is inspected, not run: keep job dependencies, paths, tags, scans, transfer
   and deployment settings traceable from the workflow and delivered files.

4. Live verification text snapshots under
   `/media/user/data/agenthle/computing_math/k8s_migration_1/base/output/verification/` — `pods.txt`, `services.txt`,
   `helm-status.txt`, `health-check.txt` — captured from the running cluster.

5. Container images at
   `/media/user/data/agenthle/computing_math/k8s_migration_1/base/output/images/webapp-images.tar`:
   one `docker save` archive of every image the chart uses that you build. The
   chart references these exact tags with `imagePullPolicy: IfNotPresent` or
   `Never`. The public images `postgres:15`, `python:3.11-slim`,
   `node:18-alpine` and `nginx:alpine` are already on the evaluator's cluster;
   do not give your own images those names.

## Expected Minikube Startup

```
/media/user/data/agenthle/computing_math/k8s_migration_1/base/software/minikube start --driver=docker --cpus=4 --memory=8192 --kubernetes-version=v1.29.0 --cni=calico --addons=ingress,metrics-server,storage-provisioner
```

The `software/minikube`, `software/kubectl`, and `software/helm` wrappers
already point their kube state and caches at task-local data-disk paths under
`/media/user/data/agenthle/computing_math/k8s_migration_1/base/eval_data/_runtime_state` so the root partition does not fill. Calico is
required for NetworkPolicy enforcement; metrics-server is required for HPA to
report a CPU target.

This VM has no network access: images, dependencies and providers exist only
locally. Minikube's cache holds Kubernetes v1.29.0 with the Calico, ingress,
metrics-server and storage-provisioner images. The host Docker holds the four
public images above, and its build cache holds the `npm ci` and `pip install`
steps of the supplied Dockerfiles; a build that changes those steps or their
inputs needs packages that are not here. Terraform finds these providers
locally: `scott-the-programmer/minikube` 0.3.10, 0.4.0, 0.5.0, 0.5.5, 0.6.0,
0.7.1, 0.8.0; `hashicorp/helm` 2.17.0, 3.3.0; `hashicorp/kubernetes` 2.38.0,
3.3.0; `hashicorp/null` 3.3.2; `hashicorp/local` 2.9.1. Trivy uses a bundled
vulnerability database. `software/README.txt` has the details. The VM has
4 CPUs, 15 GB of memory and 24 GB of disk.

## How the deployment is evaluated

Your cluster is not used. The evaluator starts a fresh Minikube of its own as
above, with no network, loads `output/images/webapp-images.tar` into it and runs
`helm install webapp <chart> --namespace webapp` with the chart's default
values. If the chart instead consistently names a single non-system namespace
(including `default`), the evaluator uses it as the release namespace. Objects
without an explicit namespace belong to the release namespace. That namespace
enforces the Pod Security `baseline` standard, and the
installing user may create only namespaced objects there (a Namespace object in
the chart is skipped), so the chart must not need privileged containers, host
paths, the host network or cluster-wide objects, and must not place resources in
another namespace. The chart must bring the database up and seed it from
`init.sql` by itself. The evaluator then checks that all pods become Ready
within 8 minutes of the install and stay Ready, that each workload's Service has
ready endpoints, that `http://<node IP>:30080/` displays the items in a browser and
`/api/items` there and through the Ingress returns the five seeded items, that
an item created with `POST /api/items` through the frontend is listed by both
routes, displayed in the frontend and retained in PostgreSQL after database pod
replacement and recovery, that the backend HPA reports CPU utilisation,
and that pods labelled like the backend can reach the database while pods
labelled like the frontend and unrelated pods cannot. The snapshots are a
separate record of your live install; you need not leave your cluster running.

## Success Criteria

- `Chart.yaml` parses as YAML and declares a `name`.
- `values.yaml` is present.
- Secrets must carry only base64-encoded values (no plaintext).
- `helm template` renders the chart without error.
- Deploy to a running Minikube cluster and capture the required verification snapshots.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
