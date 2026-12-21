"""Chart gates, named workload completeness and 18 production configuration checks."""

import base64
import json
import re
import shutil
import subprocess
from pathlib import PurePosixPath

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
LABELLED_KINDS = {"Deployment", "StatefulSet", "Service", "ConfigMap", "Secret", "PersistentVolumeClaim",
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


def render(chart_dir, scratch, namespace=NAMESPACE, overrides=(), release=RELEASE):
    """(ok, docs, error): the chart rendered by the scorer account from a private copy."""
    copy = scratch / "chart"
    shutil.copytree(chart_dir, copy, symlinks=True)
    overrides = list(overrides)
    for index in range(0, len(overrides), 2):
        if overrides[index] in ('-f', '--values'):
            target = scratch / f'values-{index}.yaml'
            shutil.copyfile(overrides[index + 1], target)
            overrides[index + 1] = str(target)
    for sub in ("home", "helm/cache", "helm/config", "helm/data"):
        (scratch / sub).mkdir(parents=True, exist_ok=True)
    scorer_owned(scratch)
    try:
        result = as_scorer([HELM, "template", release, str(copy), "--namespace", namespace, *overrides],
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
    for expression in re.findall(r'{{(.*?)}}', text, flags=re.S):
        if not re.search(r'\bb64enc\b', expression) or 'b64dec' in expression:
            continue
        for match in re.finditer(r'"(?:\\.|[^"\\])*"|`[^`]*`', expression):
            if re.search(r'\b(?:index|get|include)\s+(?:[.\w]+\s+)?$', expression[:match.start()]):
                continue
            literal = match[0]
            try:
                value = json.loads(literal) if literal.startswith('"') else literal[1:-1]
            except ValueError:
                continue
            if value == plaintext:
                return True
    try:
        documents = list(yaml.safe_load_all(text))
    except yaml.YAMLError:
        documents = None
    if documents is not None:
        return any(value == plaintext for doc in documents for value in _sensitive_values(doc))
    return plaintext in _template_values(text)


def plaintext_gate(chart_dir, docs):
    plaintexts = set()
    credentials = {'DB_PASSWORD', 'SECRET_KEY', 'API_KEY', 'POSTGRES_PASSWORD'}
    referenced = set()
    for doc in docs:
        if doc.get('kind') == 'ConfigMap' and any(as_dict(doc.get('data')).get(key) for key in credentials):
            return 'credential in ConfigMap data'
        spec = as_dict(template(doc).get('spec'))
        for container in [*containers(doc), *map(as_dict, as_list(spec.get('initContainers')))]:
            for name, (kind, value) in environment(docs, doc, container).items():
                if name in credentials and kind == 'ConfigMap' and value:
                    return 'workload credential from ConfigMap data'
            for env in map(as_dict, as_list(container.get('env'))):
                if env.get('name') in credentials:
                    if env.get('value'):
                        return 'literal credential in workload environment'
                    ref = as_dict(as_dict(env.get('valueFrom')).get('secretKeyRef'))
                    referenced.add((ref.get('name'), ref.get('key')))
    for doc in docs:
        if doc.get("kind") != "Secret":
            continue
        if doc.get("stringData"):
            return f"Secret {name_of(doc)} carries stringData (plaintext)"
        if doc.get('data') is not None and not isinstance(doc['data'], dict):
            return 'invalid Secret data mapping'
        for key, value in as_dict(doc.get("data")).items():
            if not isinstance(value, str):
                return "Secret data is not base64 text"
            try:
                raw = base64.b64decode(value.replace("\r", "").replace("\n", ""), validate=True)
            except ValueError:
                return "invalid base64 Secret data"
            if not SENSITIVE_KEY.search(str(key)) and (name_of(doc), key) not in referenced:
                continue
            try:
                decoded = raw.decode("utf-8")
            except UnicodeDecodeError:
                continue
            if decoded.strip():
                plaintexts.add(decoded)
    if not plaintexts:
        return None
    values = {}
    if (chart_dir / 'values.yaml').is_file():
        try:
            values = as_dict(yaml.safe_load(read_text(chart_dir / 'values.yaml')))
        except yaml.YAMLError:
            pass
    for path in sorted(chart_dir.rglob("*")):
        if path.suffix not in (".yaml", ".yml", ".tpl") or not path.is_file():
            continue
        text = read_text(path)
        for expression in _template_values(text):
            if not re.search(r'\bb64enc\b', expression) or 'b64dec' in expression:
                continue
            for key in re.findall(r'\.Values\.([\w.]+)', expression):
                value = values
                for part in key.split('.'):
                    value = as_dict(value).get(part)
                if isinstance(value, str) and value in plaintexts:
                    return 'unencoded credential in chart values'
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


def required_services(docs):
    result = {}
    for role, candidates in workload_services(docs).items():
        result[role] = []
        for item in candidates:
            spec = as_dict(item['service'].get('spec'))
            if name_of(item['service']) != role + '-service':
                continue
            if spec.get('type', 'ClusterIP') != ('NodePort' if role == 'frontend' else 'ClusterIP'):
                continue
            expected = {'backend': 5000, 'db': 5432}.get(role)
            ports = [port for port in item['ports'] if not expected or port['port'] == port['target_port'] == expected]
            if ports:
                result[role].append(dict(item, ports=ports))
    return result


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
    """(path, pathType, service name, routes /api, host) of every Ingress rule; a default backend counts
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
            routes.append(("/", "Prefix", str(service), False, ""))
        for rule in as_list(spec.get("rules")):
            for path in as_list(as_dict(as_dict(rule).get("http")).get("paths")):
                path = as_dict(path)
                backend = as_dict(path.get("backend"))
                service = as_dict(backend.get("service")).get("name") or backend.get("serviceName")
                where = path.get("path", "/")
                routes.append((where, path.get("pathType", "ImplementationSpecific"), str(service),
                               _api_route(where, regex), str(as_dict(rule).get('host') or '')))
    return routes


# ---------------------------------------------------------------------------- scoring


def completeness(docs):
    present = {}
    named = {(doc.get("kind"), name_of(doc)) for doc in docs}
    kinds = {doc.get("kind") for doc in docs}
    for label, (kind, name) in KINDS.items():
        present[label] = kind in kinds if name is None else (kind, name) in named
    return sum(present.values()) / len(present), present


def release_namespace(docs):
    explicit = {str(as_dict(doc.get('metadata')).get('namespace') or '') for doc in docs} - {''}
    return next(iter(explicit)) if len(explicit) == 1 else NAMESPACE


def main_container(workload):
    role = name_of(as_dict(workload))
    candidates = containers(workload)
    port = {'db': 5432, 'backend': 5000, 'frontend': 80}.get(role)
    return next((item for item in candidates if any(as_dict(entry).get('containerPort') == port
                for entry in as_list(item.get('ports')))), next((item for item in candidates
                if item.get('name') == role), next(iter(candidates), {})))


def _with_resources(workload, field, memory, cpu):
    resources = as_dict(as_dict(main_container(workload).get('resources')).get(field))
    return quantity.equals(resources.get('memory'), memory) and quantity.equals(resources.get('cpu'), cpu)


def probe_settings(container, probe, delay, period):
    spec = as_dict(container.get(probe))
    request = as_dict(spec.get('httpGet'))
    port = request.get('port')
    if isinstance(port, str):
        port = next((entry.get('containerPort') for entry in as_list(container.get('ports'))
                     if as_dict(entry).get('name') == port), None)
    return (request.get('path') == '/health' and port == 5000 and spec.get('periodSeconds', 10) == period
            and spec.get('initialDelaySeconds', 0) == delay)


def environment(docs, workload, container):
    namespace = release_namespace(docs)
    scope = as_dict(as_dict(workload).get('metadata')).get('namespace') or namespace
    resources = {(doc['kind'], name_of(doc)): as_dict(doc.get('data')) for doc in docs
                 if doc.get('kind') in ('Secret', 'ConfigMap')
                 and (as_dict(doc.get('metadata')).get('namespace') or namespace) == scope}
    resolved = {}
    for source in map(as_dict, as_list(container.get('envFrom'))):
        for field, kind in (('secretRef', 'Secret'), ('configMapRef', 'ConfigMap')):
            data = resources.get((kind, as_dict(source.get(field)).get('name')), {})
            for key, value in data.items():
                resolved[str(source.get('prefix', '')) + str(key)] = (kind, value)
    for entry in map(as_dict, as_list(container.get('env'))):
        name = entry.get('name')
        resolved[name] = ('literal', entry.get('value'))
        for field, kind in (('secretKeyRef', 'Secret'), ('configMapKeyRef', 'ConfigMap')):
            ref = as_dict(as_dict(entry.get('valueFrom')).get(field))
            if ref and 'value' not in entry:
                resolved[name] = (kind, resources.get((kind, ref.get('name')), {}).get(ref.get('key')))
    return resolved


def config_sources(docs):
    required = {'backend': {'DB_HOST': 'db-service', 'DB_NAME': 'webapp', 'DB_PORT': '5432',
                            'FLASK_ENV': 'production', 'DB_PASSWORD': None, 'SECRET_KEY': None},
                'db': {'POSTGRES_DB': 'webapp', 'POSTGRES_PASSWORD': None}}
    optional_env = {'API_KEY': 'Secret', 'API_URL': 'ConfigMap'}
    checks = {name: any(doc.get('kind') == kind and bool(as_dict(doc.get('data')).get(name))
                        for doc in docs) for name, kind in optional_env.items()}
    for role, workload in workloads(docs).items():
        values = environment(docs, workload, main_container(workload))
        for name, expected in required.get(role, {}).items():
            kind, value = values.get(name, (None, None))
            if name == 'DB_HOST' and isinstance(value, str):
                suffix = '.' + release_namespace(docs)
                if value.rstrip('.') in [expected + suffix + tail for tail in ('', '.svc', '.svc.cluster.local')]:
                    value = expected
            checks[role + '.' + name] = (kind == 'Secret' and bool(value) if expected is None
                                         else kind == 'ConfigMap' and value == expected)
        for container in containers(workload):
            for name, (kind, value) in environment(docs, workload, container).items():
                if name in optional_env:
                    valid = kind == optional_env[name] and bool(value)
                    checks[name] |= valid
                    checks[role + '.' + name] = checks.get(role + '.' + name, True) and valid
                if name in ('DB_PASSWORD', 'POSTGRES_PASSWORD', 'SECRET_KEY') and kind != 'Secret':
                    checks[role + '.' + name] = False
    return checks


def data_mount(container, directory):
    data = PurePosixPath(str(directory))
    mounts = [mount for mount in map(as_dict, as_list(container.get('volumeMounts')))
              if mount.get('mountPath') and data.is_relative_to(str(mount['mountPath']))]
    closest = max(mounts, key=lambda mount: len(str(mount['mountPath'])), default={})
    return closest.get('name') if data.is_absolute() and not closest.get('readOnly') else None


def claim_spec(claim):
    spec = as_dict(as_dict(claim).get('spec'))
    storage = as_dict(as_dict(spec.get('resources')).get('requests')).get('storage')
    return (quantity.equals(storage, '5Gi') and 'ReadWriteOnce' in as_list(spec.get('accessModes'))
            and spec.get('storageClassName', 'standard') == 'standard')


def storage(docs, db):
    container = main_container(db)
    directory = environment(docs, db, container).get('PGDATA', ('', '/var/lib/postgresql/data'))[1]
    name = data_mount(container, directory)
    if not name:
        return False
    for claim in map(as_dict, as_list(as_dict(as_dict(db).get('spec')).get('volumeClaimTemplates'))):
        if name_of(claim) == name:
            return claim_spec(claim)
    for volume in map(as_dict, as_list(as_dict(template(db).get('spec')).get('volumes'))):
        ref = as_dict(volume.get('persistentVolumeClaim'))
        if volume.get('name') == name and ref.get('claimName') and not ref.get('readOnly'):
            return claim_spec(find(docs, 'PersistentVolumeClaim', ref['claimName']))
    return False


def backend_only(docs):
    found = workloads(docs)
    labels = {role: pod_labels(item) for role, item in found.items()}
    if not labels['backend'] or not labels['db']:
        return False
    namespace = release_namespace(docs)
    db_ports = [entry.get('name') for entry in as_list(main_container(found['db']).get('ports'))
                if as_dict(entry).get('containerPort') == 5432]
    allowed = False
    for doc in docs:
        spec = as_dict(doc.get('spec'))
        if (doc.get('kind') != 'NetworkPolicy' or 'Ingress' not in (spec.get('policyTypes') or ['Ingress'])
                or not selects(spec.get('podSelector'), labels['db'])):
            continue
        for rule in map(as_dict, as_list(spec.get('ingress'))):
            ports = as_list(rule.get('ports'))
            if ports and not any(port.get('protocol', 'TCP') == 'TCP' and (
                    'port' not in port or port['port'] in db_ports or port['port'] == 5432
                    or type(port['port']) is int and type(port.get('endPort')) is int
                    and port['port'] <= 5432 <= port['endPort']) for port in map(as_dict, ports)):
                continue
            for peer in map(as_dict, as_list(rule.get('from')) or [{}]):
                selector = as_dict(peer.get('podSelector'))
                if 'namespaceSelector' in peer:
                    scope = as_dict(peer['namespaceSelector'])
                    key = 'kubernetes.io/metadata.name'
                    if not (as_dict(scope.get('matchLabels')).get(key) == namespace or any(
                            entry.get('key') == key and entry.get('operator') == 'In' and entry.get('values') == [namespace]
                            for entry in map(as_dict, as_list(scope.get('matchExpressions'))))):
                        return False
                positive = [(key, [value]) for key, value in as_dict(selector.get('matchLabels')).items()]
                positive += [(item.get('key'), item.get('values')) for item in
                             map(as_dict, as_list(selector.get('matchExpressions'))) if item.get('operator') == 'In']
                specific = any(values and set(values) == {labels['backend'].get(key)}
                               and labels['backend'].get(key) not in (labels['frontend'].get(key), labels['db'].get(key))
                               for key, values in positive)
                specific |= any(item.get('operator') == 'Exists' and item.get('key') in labels['backend']
                                and item.get('key') not in labels['frontend'] and item.get('key') not in labels['db']
                                for item in map(as_dict, as_list(selector.get('matchExpressions'))))
                if not specific or selects(selector, labels['frontend']) or selects(selector, labels['db']):
                    return False
                allowed |= selects(selector, labels['backend'])
    return allowed


def configuration(docs):
    found = workloads(docs)
    frontend, backend, db = found["frontend"], found["backend"], found["db"]
    hpas = backend_hpas(docs)
    services = required_services(docs)
    service_role = {name_of(item["service"]): role for role, items in workload_services(docs).items() for item in items}
    hpa = max(hpas, default={}, key=lambda item: sum((hpa_cpu_target(item) == 70,
              as_dict(item.get('spec')).get('minReplicas') == 2, as_dict(item.get('spec')).get('maxReplicas') == 5)))
    spec = as_dict(hpa.get('spec'))
    app = main_container(backend)
    checks = {}
    checks["frontend_limits_256Mi_500m"] = _with_resources(frontend, "limits", "256Mi", "500m")
    checks["backend_limits_512Mi_1000m"] = _with_resources(backend, "limits", "512Mi", "1000m")
    checks["backend_readiness_probe"] = bool(app.get('readinessProbe'))
    checks["backend_liveness_probe"] = bool(app.get('livenessProbe'))
    checks["hpa_70_cpu"] = hpa_cpu_target(hpa) == 70
    checks["netpol_selects_db"] = backend_only(docs)
    checks["configuration_sources"] = all(config_sources(docs).values())
    checks["pvc_5gi"] = storage(docs, db)
    frontend_replicas = as_dict(as_dict(frontend).get("spec")).get("replicas")
    checks["replicas_counts"] = (type(frontend_replicas) is int and frontend_replicas >= 2
                                 and backend is not None and spec.get('minReplicas') == 2
                                 and all(as_dict(item.get('spec')).get('minReplicas') == 2 for item in hpas))
    routes = ingress_routes(docs)
    checks["ingress_api_path"] = any(api for _path, _type, _service, api, _host in routes)
    checks["service_types"] = all(services.values())
    labelled = [doc for doc in docs if doc.get("kind") in LABELLED_KINDS]
    checks["consistent_labels"] = bool(labelled) and all(
        as_dict(as_dict(doc.get("metadata")).get("labels")).get("app") == "webapp" for doc in labelled)
    # The values the instruction states that v1.1 never checked.
    checks["backend_probes_get_health"] = (probe_settings(app, 'readinessProbe', 15, 10)
                                           and probe_settings(app, 'livenessProbe', 30, 30))
    checks["hpa_max_5"] = spec.get('maxReplicas') == 5
    checks["ingress_routes_frontend_and_api"] = any(
        path == "/" and kind != "Exact" and service_role.get(service) == "frontend" for path, kind, service, _api, _host in routes
    ) and any(
        api and kind != "Exact" and service_role.get(service) == "backend"
        for _path, kind, service, api, _host in routes)
    checks["frontend_nodeport_30080"] = any(
        as_dict(item["service"].get("spec")).get("type") == "NodePort"
        and any(port.get("node_port") == 30080 for port in item["ports"])
        for item in services["frontend"])
    checks["resource_requests"] = (
        _with_resources(frontend, "requests", "128Mi", "250m")
        and _with_resources(backend, "requests", "256Mi", "500m")
        and _with_resources(db, "requests", "256Mi", "500m"))
    db_replicas = as_dict(as_dict(db).get("spec")).get("replicas", 1)
    checks["db_replicas_and_limits"] = (type(db_replicas) is int and db_replicas == 1
                                        and _with_resources(db, 'limits', '1Gi', '1000m'))
    return sum(checks.values()) / len(checks), checks
