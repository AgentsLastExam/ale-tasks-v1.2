"""The Helm chart: v1.1's hard gates, render, completeness (0.20) and configuration (0.25).

Hard gates (score 0): Chart.yaml missing, not YAML or without `name`; values.yaml missing;
`helm template` failing or rendering something that is not YAML; a plaintext Secret: a rendered
Secret with `stringData`, or a rendered Secret value under a sensitive-looking key (PASS, SECRET,
TOKEN, KEY or CREDENTIAL in its name) whose base64-decoded text is, whole, the value of a
sensitive-looking key, or of an env entry with such a name, in any .yaml/.yml file of the chart
(values.yaml included). A password that equals an ordinary setting elsewhere (an image repository
or tag, a label, a container name, a port) does not count, nor does a longer value that contains
it. v1.1 searched templates/**/*.yaml for `stringData:` only.

The chart is rendered as `helm template webapp <chart> --namespace webapp` with its default
values (the evaluator installs it the same way), by Helm 3.14.0 under the scorer account.

Completeness: the eight kinds, the workloads by their stated names (Deployment frontend,
Deployment backend, StatefulSet db).

Configuration: 18 equal checks, v1.1's twelve and the six values the instruction states that v1.1
never checked (backend probes GET /health, HPA maxReplicas 5, Ingress `/` to the frontend's
Service and `/api` to the backend's, frontend nodePort 30080, the three workloads' requests,
db replicas 1). Quantities compare by value (0.5 = 500m, 1 = 1000m); HPAs in autoscaling/v1 or
v2 are read; every NetworkPolicy and Ingress is searched, and the db policy is the one whose
podSelector selects the db pods and not the frontend's; label consistency needs at least one
object. v1.1 compared strings, read only the first HPA, NetworkPolicy and Ingress, required the
label key `tier`, and passed label consistency with no objects.
"""

import base64
import re
import shutil
import subprocess

import yaml

from . import quantity
from .runner import as_scorer, scorer_owned

HELM = "/opt/helm-3.14.0/bin/helm"
RELEASE = "webapp"
NAMESPACE = "webapp"
SENSITIVE_KEY = re.compile(r"PASS|SECRET|TOKEN|KEY|CREDENTIAL", re.IGNORECASE)
KINDS = {
    "frontend_deployment": ("Deployment", "frontend"),
    "backend_deployment": ("Deployment", "backend"),
    "db_statefulset": ("StatefulSet", "db"),
    "configmap": ("ConfigMap", None),
    "secret": ("Secret", None),
    "hpa": ("HorizontalPodAutoscaler", None),
    "networkpolicy": ("NetworkPolicy", None),
    "ingress": ("Ingress", None),
}
LABELLED_KINDS = {"Deployment", "StatefulSet", "Service", "ConfigMap", "Secret",
                  "HorizontalPodAutoscaler", "NetworkPolicy", "Ingress"}


def as_dict(value):
    return value if isinstance(value, dict) else {}


def as_list(value):
    return value if isinstance(value, list) else []


def name_of(doc):
    return as_dict(doc.get("metadata")).get("name")


def read_text(path):
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    return data.decode("utf-8-sig", errors="replace")


# ---------------------------------------------------------------------------- gates and render


def gate(chart_dir):
    chart_yaml = chart_dir / "Chart.yaml"
    if not chart_yaml.is_file():
        return "Chart.yaml missing"
    try:
        parsed = yaml.safe_load(read_text(chart_yaml))
    except yaml.YAMLError as error:
        return f"Chart.yaml invalid YAML ({error.__class__.__name__})"
    if not isinstance(parsed, dict) or not parsed.get("name"):
        return "Chart.yaml missing required fields"
    if not (chart_dir / "values.yaml").is_file():
        return "values.yaml missing"
    return None


def helm_env(scratch):
    return {
        "PATH": "/usr/bin:/bin", "HOME": str(scratch / "home"), "LANG": "C.UTF-8",
        "HELM_CACHE_HOME": str(scratch / "helm/cache"), "HELM_CONFIG_HOME": str(scratch / "helm/config"),
        "HELM_DATA_HOME": str(scratch / "helm/data"),
    }


def render(chart_dir, scratch, namespace=NAMESPACE):
    """(ok, docs, error): the chart rendered by the scorer account from a private copy."""
    copy = scratch / "chart"
    shutil.copytree(chart_dir, copy, symlinks=True)
    for sub in ("home", "helm/cache", "helm/config", "helm/data"):
        (scratch / sub).mkdir(parents=True, exist_ok=True)
    scorer_owned(scratch)
    try:
        result = as_scorer([HELM, "template", RELEASE, str(copy), "--namespace", namespace],
                           env=helm_env(scratch), timeout=180, cwd=str(scratch))
    except subprocess.TimeoutExpired:
        return False, [], "helm template timed out (180 s)"
    if result.returncode != 0:
        return False, [], result.stderr.strip()[-600:]
    try:
        parsed = list(yaml.safe_load_all(result.stdout))
    except yaml.YAMLError as error:
        return False, [], f"rendered manifests are not YAML ({error.__class__.__name__})"
    return True, [doc for doc in parsed if isinstance(doc, dict) and doc.get("kind")], ""


def sensitive(key):
    """A key or variable name that holds a secret. The bare `key` field (of secretKeyRef,
    configMapKeyRef and volume items) names a data key, so it does not."""
    key = str(key).strip().strip("\"'")
    return bool(SENSITIVE_KEY.search(key)) and key.lower() != "key"


def _text(value):
    return value if isinstance(value, str) else str(value).lower() if isinstance(value, bool) else str(value)


def _sensitive_values(node):
    """Scalars under a sensitive key, and the value of an env entry ({name, value}) whose name is
    sensitive."""
    if isinstance(node, dict):
        if sensitive(node.get("name", "")) and "value" in node and not isinstance(node["value"], (dict, list)):
            if node["value"] is not None:
                yield _text(node["value"])
        for key, value in node.items():
            if sensitive(key):
                for item in value if isinstance(value, list) else [value]:
                    if item is not None and not isinstance(item, (dict, list)):
                        yield _text(item)
            if isinstance(value, (dict, list)):
                yield from _sensitive_values(value)
    elif isinstance(node, list):
        for value in node:
            yield from _sensitive_values(value)


KEY_LINE = re.compile(r"^([ \t]*)(-[ \t]+)?([^\s#:\"'-][^#:\n]*?|\"[^\"\n]*\"|'[^'\n]*')[ \t]*:(?:[ \t]+(.*?))?[ \t]*(?:[ \t]#.*)?$")


def _unquote(value):
    value = (value or "").strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _template_values(text):
    """The same as _sensitive_values for a template that is not YAML until rendered, line by line:
    `<sensitive key>: <value>` lines, and `name:`/`value:` pairs of one list item."""
    found = []
    item, item_indent = None, None
    for line in text.splitlines():
        match = KEY_LINE.match(line)
        if not match:
            continue
        indent = len(match.group(1)) + len(match.group(2) or "")
        key, value = _unquote(match.group(3)), _unquote(match.group(4))
        if sensitive(key) and value:
            found.append(value)
        if match.group(2):
            item, item_indent = {}, indent
        elif item is not None and indent != item_indent:
            if indent < item_indent:
                item = None
            continue
        if item is not None and key in ("name", "value"):
            item[key] = value
            if sensitive(item.get("name", "")) and item.get("value"):
                found.append(item["value"])
    return found


def _file_has_secret(text, plaintext):
    try:
        documents = list(yaml.safe_load_all(text))
    except yaml.YAMLError:
        documents = None
    if documents is not None:
        return any(value == plaintext for doc in documents for value in _sensitive_values(doc))
    return plaintext in _template_values(text)


def plaintext_gate(chart_dir, docs):
    plaintexts = set()
    for doc in docs:
        if doc.get("kind") != "Secret":
            continue
        if as_dict(doc.get("stringData")):
            return f"Secret {name_of(doc)} carries stringData (plaintext)"
        for key, value in as_dict(doc.get("data")).items():
            if not (SENSITIVE_KEY.search(str(key)) and isinstance(value, str)):
                continue
            try:
                decoded = base64.b64decode(value.strip(), validate=True).decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                continue
            if decoded.strip():
                plaintexts.add(decoded)
    if not plaintexts:
        return None
    for path in sorted(chart_dir.rglob("*")):
        if path.suffix not in (".yaml", ".yml") or not path.is_file():
            continue
        text = read_text(path)
        for plaintext in sorted(plaintexts):
            if _file_has_secret(text, plaintext):
                return f"a Secret value appears in plaintext in {path.relative_to(chart_dir)}"
    return None


# ---------------------------------------------------------------------------- shared helpers


def find(docs, kind, name=None):
    for doc in docs:
        if doc.get("kind") == kind and (name is None or name_of(doc) == name):
            return doc
    return None


def template(workload):
    return as_dict(as_dict(as_dict(workload).get("spec")).get("template"))


def pod_labels(workload):
    labels = as_dict(as_dict(template(workload).get("metadata")).get("labels"))
    return {str(k): str(v) for k, v in labels.items()}


def containers(workload):
    return [c for c in as_list(as_dict(template(workload).get("spec")).get("containers")) if isinstance(c, dict)]


def workloads(docs):
    return {
        "frontend": find(docs, "Deployment", "frontend"),
        "backend": find(docs, "Deployment", "backend"),
        "db": find(docs, "StatefulSet", "db"),
    }


def selects(selector, labels):
    """LabelSelector semantics on a label map ({} selects everything)."""
    selector = as_dict(selector)
    for key, value in as_dict(selector.get("matchLabels")).items():
        if labels.get(str(key)) != str(value):
            return False
    for expression in as_list(selector.get("matchExpressions")):
        expression = as_dict(expression)
        key = str(expression.get("key"))
        values = [str(v) for v in as_list(expression.get("values"))]
        operator = expression.get("operator")
        if operator == "In" and labels.get(key) not in values:
            return False
        if operator == "NotIn" and key in labels and labels[key] in values:
            return False
        if operator == "Exists" and key not in labels:
            return False
        if operator == "DoesNotExist" and key in labels:
            return False
        if operator not in ("In", "NotIn", "Exists", "DoesNotExist"):
            return False
    return True


def workload_services(docs):
    """v1.1's matching of Services to the three workloads: a Service whose selector matches the
    pod template labels of exactly one of them, with valid TCP ports."""
    found = workloads(docs)
    labels = {role: pod_labels(workload) for role, workload in found.items()}
    matches = {role: [] for role in found}
    for service in docs:
        if service.get("kind") != "Service":
            continue
        spec = as_dict(service.get("spec"))
        selector = {str(k): str(v) for k, v in as_dict(spec.get("selector")).items()}
        if not selector:
            continue
        roles = [role for role in found if found[role] and all(labels[role].get(k) == v for k, v in selector.items())]
        if len(roles) != 1:
            continue
        role = roles[0]
        named_ports = {
            port.get("name"): port.get("containerPort")
            for container in containers(found[role])
            for port in as_list(container.get("ports")) if isinstance(port, dict)
            if port.get("name") and port.get("protocol", "TCP") == "TCP"
        }
        ports = []
        for port in as_list(spec.get("ports")):
            if not isinstance(port, dict):
                continue
            target = port.get("targetPort", port.get("port"))
            if isinstance(target, str):
                target = named_ports.get(target)
            if port.get("protocol", "TCP") == "TCP" and all(
                    type(number) is int and 0 < number < 65536 for number in (port.get("port"), target)):
                ports.append({"port": port["port"], "target_port": target, "name": port.get("name", ""),
                              "node_port": port.get("nodePort")})
        if ports and name_of(service):
            matches[role].append({"service": service, "ports": ports})
    return matches


def backend_hpas(docs):
    return [doc for doc in docs if doc.get("kind") == "HorizontalPodAutoscaler"
            and as_dict(as_dict(doc.get("spec")).get("scaleTargetRef")).get("kind") == "Deployment"
            and as_dict(as_dict(doc.get("spec")).get("scaleTargetRef")).get("name") == "backend"]


def hpa_cpu_target(hpa):
    spec = as_dict(hpa.get("spec"))
    value = spec.get("targetCPUUtilizationPercentage")  # autoscaling/v1
    if type(value) is int:
        return value
    for metric in as_list(spec.get("metrics")):
        metric = as_dict(metric)
        resource = as_dict(metric.get("resource"))
        if metric.get("type") != "Resource" or resource.get("name") != "cpu":
            continue
        value = as_dict(resource.get("target")).get("averageUtilization", resource.get("targetAverageUtilization"))
        if type(value) is int:
            return value
    return None


def _api_route(path, regex):
    """Whether an Ingress path routes /api: the literal "/api" or "/api/", or, on an Ingress that
    turns on ingress-nginx regex paths, a pattern whose matches (from the path's start, as
    ingress-nginx reads them) take /api and /api/items but not / (e.g. "/api(/|$)(.*)")."""
    if path in ("/api", "/api/"):
        return True
    if not regex:
        return False
    try:
        pattern = re.compile(str(path), re.IGNORECASE)
    except re.error:
        return False
    return bool(pattern.match("/api") and pattern.match("/api/items") and not pattern.match("/"))


def ingress_routes(docs):
    """(path, pathType, service name, routes /api) of every Ingress rule; a default backend counts
    as '/'."""
    routes = []
    for ingress in docs:
        if ingress.get("kind") != "Ingress":
            continue
        annotations = as_dict(as_dict(ingress.get("metadata")).get("annotations"))
        regex = str(annotations.get("nginx.ingress.kubernetes.io/use-regex", "")).lower() == "true"
        spec = as_dict(ingress.get("spec"))
        default = as_dict(spec.get("defaultBackend") or spec.get("backend"))
        service = as_dict(default.get("service")).get("name") or default.get("serviceName")
        if service:
            routes.append(("/", "Prefix", str(service), False))
        for rule in as_list(spec.get("rules")):
            for path in as_list(as_dict(as_dict(rule).get("http")).get("paths")):
                path = as_dict(path)
                backend = as_dict(path.get("backend"))
                service = as_dict(backend.get("service")).get("name") or backend.get("serviceName")
                where = path.get("path", "/")
                routes.append((where, path.get("pathType", "ImplementationSpecific"), str(service),
                               _api_route(where, regex)))
    return routes


# ---------------------------------------------------------------------------- scoring


def completeness(docs):
    present = {}
    named = {(doc.get("kind"), name_of(doc)) for doc in docs}
    kinds = {doc.get("kind") for doc in docs}
    for label, (kind, name) in KINDS.items():
        present[label] = kind in kinds if name is None else (kind, name) in named
    return sum(present.values()) / len(present), present


def _with_resources(workload, field, memory, cpu):
    return any(
        quantity.equals(as_dict(as_dict(c.get("resources")).get(field)).get("memory"), memory)
        and quantity.equals(as_dict(as_dict(c.get("resources")).get(field)).get("cpu"), cpu)
        for c in containers(workload))


def _probe_path(container, probe):
    return as_dict(as_dict(container.get(probe)).get("httpGet")).get("path")


def _sensitive_env_from_secrets(docs):
    """v1.1's check: sensitive variables come from Secret data (secretKeyRef or envFrom)."""
    sensitive = {"DB_PASSWORD", "SECRET_KEY", "API_KEY", "POSTGRES_PASSWORD"}
    resources = {
        (doc.get("kind"), as_dict(doc.get("metadata")).get("namespace", "default"), name_of(doc)): doc
        for doc in docs if doc.get("kind") in {"Secret", "ConfigMap"}
    }
    used, plain = set(), False
    for workload in docs:
        if workload.get("kind") not in {"Deployment", "StatefulSet"}:
            continue
        namespace = as_dict(workload.get("metadata")).get("namespace", "default")
        for container in containers(workload):
            resolved = {}
            for source in as_list(container.get("envFrom")):
                source = as_dict(source)
                for field, kind in (("secretRef", "Secret"), ("configMapRef", "ConfigMap")):
                    reference = as_dict(source.get(field))
                    resource = as_dict(resources.get((kind, namespace, reference.get("name"))))
                    for key, value in as_dict(resource.get("data")).items():
                        name = str(source.get("prefix", "")) + str(key)
                        if name in sensitive:
                            resolved[name] = kind == "Secret" and isinstance(value, str)
            for env in as_list(container.get("env")):
                env = as_dict(env)
                name = env.get("name")
                if name in sensitive:
                    reference = as_dict(as_dict(env.get("valueFrom")).get("secretKeyRef"))
                    secret = as_dict(resources.get(("Secret", namespace, reference.get("name"))))
                    resolved[name] = "value" not in env and isinstance(
                        as_dict(secret.get("data")).get(reference.get("key")), str)
            used.update(name for name, valid in resolved.items() if valid)
            plain = plain or any(not valid for valid in resolved.values())
    return bool(used and not plain)


def configuration(docs):
    found = workloads(docs)
    frontend, backend, db = found["frontend"], found["backend"], found["db"]
    hpas = backend_hpas(docs)
    labels = {role: pod_labels(workload) for role, workload in found.items()}
    services = workload_services(docs)
    service_role = {name_of(item["service"]): role for role, items in services.items() for item in items}
    checks = {}
    checks["frontend_limits_256Mi_500m"] = _with_resources(frontend, "limits", "256Mi", "500m")
    checks["backend_limits_512Mi_1000m"] = _with_resources(backend, "limits", "512Mi", "1000m")
    checks["backend_readiness_probe"] = any(bool(c.get("readinessProbe")) for c in containers(backend))
    checks["backend_liveness_probe"] = any(bool(c.get("livenessProbe")) for c in containers(backend))
    checks["hpa_70_cpu"] = any(hpa_cpu_target(hpa) == 70 for hpa in hpas)
    checks["netpol_selects_db"] = bool(labels["db"]) and any(
        doc.get("kind") == "NetworkPolicy"
        and selects(as_dict(doc.get("spec")).get("podSelector"), labels["db"])
        and not (labels["frontend"] and selects(as_dict(doc.get("spec")).get("podSelector"), labels["frontend"]))
        and "Ingress" in (as_list(as_dict(doc.get("spec")).get("policyTypes")) or ["Ingress"])
        for doc in docs)
    checks["secret_key_ref_for_sensitive"] = _sensitive_env_from_secrets(docs)
    checks["pvc_5gi"] = any(
        quantity.equals(as_dict(as_dict(as_dict(as_dict(vct).get("spec")).get("resources")).get("requests")).get("storage"),
                        "5Gi")
        for vct in as_list(as_dict(as_dict(db).get("spec")).get("volumeClaimTemplates")))
    frontend_replicas = as_dict(as_dict(frontend).get("spec")).get("replicas")
    backend_replicas = as_dict(as_dict(backend).get("spec")).get("replicas")
    checks["replicas_counts"] = frontend_replicas == 2 and type(frontend_replicas) is int and (
        (backend_replicas == 2 and type(backend_replicas) is int)
        or any(as_dict(hpa.get("spec")).get("minReplicas") == 2 for hpa in hpas))
    checks["ingress_api_path"] = any(api for _path, _type, _service, api in ingress_routes(docs))
    checks["service_types"] = all(
        any(as_dict(item["service"].get("spec")).get("type", "ClusterIP") == expected for item in services[role])
        for role, expected in (("frontend", "NodePort"), ("backend", "ClusterIP"), ("db", "ClusterIP")))
    labelled = [doc for doc in docs if doc.get("kind") in LABELLED_KINDS]
    checks["consistent_labels"] = bool(labelled) and all(
        as_dict(as_dict(doc.get("metadata")).get("labels")).get("app") == "webapp" for doc in labelled)
    # The values the instruction states that v1.1 never checked.
    checks["backend_probes_get_health"] = any(
        _probe_path(c, "readinessProbe") == "/health" and _probe_path(c, "livenessProbe") == "/health"
        for c in containers(backend))
    checks["hpa_max_5"] = any(as_dict(hpa.get("spec")).get("maxReplicas") == 5 for hpa in hpas)
    routes = ingress_routes(docs)
    checks["ingress_routes_frontend_and_api"] = any(
        path == "/" and kind != "Exact" and service_role.get(service) == "frontend" for path, kind, service, _api in routes
    ) and any(
        api and kind != "Exact" and service_role.get(service) == "backend"
        for _path, kind, service, api in routes)
    checks["frontend_nodeport_30080"] = any(
        as_dict(item["service"].get("spec")).get("type") == "NodePort"
        and any(port.get("node_port") == 30080 for port in item["ports"])
        for item in services["frontend"])
    checks["resource_requests"] = (
        _with_resources(frontend, "requests", "128Mi", "250m")
        and _with_resources(backend, "requests", "256Mi", "500m")
        and _with_resources(db, "requests", "256Mi", "500m"))
    db_replicas = as_dict(as_dict(db).get("spec")).get("replicas", 1)
    checks["db_replicas_1"] = db is not None and db_replicas == 1 and type(db_replicas) is int
    return sum(checks.values()) / len(checks), checks
