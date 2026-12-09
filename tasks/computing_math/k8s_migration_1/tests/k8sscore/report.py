"""The four verification snapshots (0.05, 0.0125 each): each must hold what it claims, in any
of the formats kubectl, helm and curl print (tables with or without a namespace column or
`kind/` prefixes, -o wide, JSON or YAML lists, curl -i). v1.1 checked only that the files exist.

  pods.txt         rows for frontend-*, backend-* and db-0, each Running with all containers ready
  services.txt     rows for frontend-service, backend-service and db-service with a cluster IP
  helm-status.txt  a release in status deployed (`STATUS: deployed`, a helm list row, or JSON)
  health-check.txt a JSON object whose status is "healthy" (the backend's /health body; no HTTP
                   status line is required, since the instruction asks only for a snapshot
                   captured from the running cluster)
"""

import ast
import ipaddress
import json
import re

import yaml

FILES = ("pods.txt", "services.txt", "helm-status.txt", "health-check.txt")
POD_ROW = re.compile(
    r"^(?:[a-z0-9][a-z0-9-]*\s+)?(?P<name>(?:pod/)?[a-z0-9][a-z0-9.-]*)\s+"
    r"(?P<ready>\d+)/(?P<total>\d+)\s+(?P<status>[A-Za-z][A-Za-z0-9_:/-]*)(?:\s+.*)?$")
SERVICE_ROW = re.compile(
    r"^(?:[a-z0-9][a-z0-9-]*\s+)?(?:service/)?(?P<name>[a-z0-9][a-z0-9.-]*)\s+"
    r"(?P<type>ClusterIP|NodePort|LoadBalancer|ExternalName)\s+(?P<ip>\S+)(?:\s+.*)?$")
ROLES = {"frontend": lambda n: n.startswith("frontend-"), "backend": lambda n: n.startswith("backend-"),
         "db": lambda n: n == "db-0"}
SERVICES = ("frontend-service", "backend-service", "db-service")


def read(path):
    data = path.read_bytes()[:4 * 1024 * 1024]
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16", errors="replace")
    else:
        text = data.decode("utf-8-sig", errors="replace")
    text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _structured(text):
    """A JSON or YAML document (a List or one object), else None."""
    stripped = text.strip()
    if not stripped.startswith(("{", "apiVersion:", "kind:", "items:")):
        return None
    try:
        return json.loads(stripped)
    except ValueError:
        pass
    try:
        return yaml.safe_load(stripped)
    except yaml.YAMLError:
        return None


def _items(document, kind):
    if not isinstance(document, dict):
        return []
    items = document.get("items") if isinstance(document.get("items"), list) else [document]
    return [item for item in items if isinstance(item, dict) and item.get("kind", kind) == kind]


def pods(text):
    rows = []
    document = _structured(text)
    if document is not None:
        for pod in _items(document, "Pod"):
            status = pod.get("status") if isinstance(pod.get("status"), dict) else {}
            statuses = [s for s in status.get("containerStatuses") or [] if isinstance(s, dict)]
            rows.append({"name": str((pod.get("metadata") or {}).get("name", "")),
                         "status": status.get("phase"),
                         "ready": bool(statuses) and all(s.get("ready") is True for s in statuses)})
    else:
        for line in text.splitlines():
            match = POD_ROW.fullmatch(line.strip())
            if match:
                rows.append({"name": match["name"].removeprefix("pod/"), "status": match["status"],
                             "ready": int(match["total"]) > 0 and match["ready"] == match["total"]})
    # A finished Job's pod (an init or migration job) is not one of the app's pods.
    rows = [row for row in rows if row["status"] not in ("Completed", "Succeeded")]
    by_role = {role: [row for row in rows if test(row["name"])] for role, test in ROLES.items()}
    ok = all(by_role.values()) and all(
        row["status"] == "Running" and row["ready"] for found in by_role.values() for row in found)
    return ok, {role: [row["name"] for row in found] for role, found in by_role.items()}


def _cluster_ip(value):
    if value == "None":  # a headless Service
        return True
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def services(text):
    found = {}
    document = _structured(text)
    if document is not None:
        for service in _items(document, "Service"):
            spec = service.get("spec") if isinstance(service.get("spec"), dict) else {}
            name = str((service.get("metadata") or {}).get("name", ""))
            found[name] = found.get(name, False) or _cluster_ip(str(spec.get("clusterIP", "")))
    else:
        for line in text.splitlines():
            match = SERVICE_ROW.fullmatch(line.strip())
            if match:
                found[match["name"]] = found.get(match["name"], False) or _cluster_ip(match["ip"])
    ok = all(found.get(name) for name in SERVICES)
    return ok, {name: found.get(name, False) for name in SERVICES}


def helm_status(text):
    if re.search(r"(?im)^\s*STATUS:\s*deployed\s*$", text):
        return True, "STATUS: deployed"
    if re.search(r"(?im)^\s*\S+\s+\S+\s+\d+\s+\d{4}-\d\d-\d\d\s.*\sdeployed\s+\S+", text):
        return True, "helm list row deployed"
    document = _structured(text)
    if isinstance(document, list):
        document = next((item for item in document if isinstance(item, dict)), None)
    if isinstance(document, dict):
        info = document.get("info") if isinstance(document.get("info"), dict) else {}
        if info.get("status") == "deployed" or document.get("status") == "deployed":
            return True, "JSON status deployed"
    return False, "no deployed release"


def _objects(text):
    """Every JSON object, or Python dict literal (a printed response.json()), in the text. Text
    that is neither is skipped, whatever the parser raises (`{[1, 2]}` raises TypeError)."""
    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", text):
        try:
            value, _end = decoder.raw_decode(text, match.start())
        except Exception:
            end = text.find("}", match.start())
            if end < 0:
                continue
            try:
                value = ast.literal_eval(text[match.start():end + 1])
            except Exception:
                continue
        if isinstance(value, dict):
            yield value


def health(text):
    healthy = any(value.get("status") == "healthy" for value in _objects(text))
    return healthy, {"healthy_json": healthy}


CHECKS = {"pods.txt": pods, "services.txt": services, "helm-status.txt": helm_status, "health-check.txt": health}


def score(verification_dir):
    detail = {}
    passed = 0
    for name in FILES:
        path = verification_dir / name
        if not path.is_file():
            detail[name] = {"present": False}
            continue
        ok, why = CHECKS[name](read(path))
        detail[name] = {"present": True, "ok": ok, "detail": why}
        passed += ok
    return passed / len(FILES), detail
