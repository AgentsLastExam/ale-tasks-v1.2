"""Fresh offline deployment: readiness, required endpoints, application and persistence, metrics and isolation."""

import base64
import gzip
import json
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

from . import chart
from .browser import REPLY_PREFIX
from .runner import EvaluatorFault, as_scorer, browser_profile, run, scorer_owned

MINIKUBE = "/opt/minikube-1.32.0/bin/minikube"
KUBECTL = "/opt/kubectl-1.29.0/bin/kubectl"
DOCKER = "/usr/bin/docker"
HELM = chart.HELM
IMAGE_CACHE = Path("/media/user/data/agenthle/computing_math/k8s_migration_1/base/eval_data/_runtime_state/.minikube/cache")
BUNDLE = "images/webapp-images.tar"
# The probe image: the node's postgres:15, checked to be the preloaded image by its ID (the
# config digest of postgres@sha256:c961aa28...'s linux/amd64 manifest, v1.1's host image). An
# archive that would retag it is refused before it is loaded.
PROBE_IMAGE = "postgres:15"
PROBE_IMAGE_ID = "sha256:59eb02d644f8b1279cf0c268f171817a3ba86b8c358821aedc217ac496fefffb"
SEED = ("Widget Alpha", "Widget Beta", "Gadget Gamma", "Component Delta", "Module Epsilon")
NODE_SUBNET = "192.168.49.0/24"
INSTALLER = "ale-chart-installer"
RELEASE = chart.RELEASE
SYSTEM_NAMESPACES = {"kube-system", "kube-public", "kube-node-lease", "ingress-nginx"}
CLUSTER_SCOPED = {"Namespace", "ClusterRole", "ClusterRoleBinding", "PersistentVolume", "StorageClass",
                  "IngressClass", "CustomResourceDefinition", "PriorityClass", "MutatingWebhookConfiguration",
                  "ValidatingWebhookConfiguration", "APIService", "RuntimeClass", "CSIDriver",
                  "ValidatingAdmissionPolicy", "ValidatingAdmissionPolicyBinding"}
WEIGHTS = {"pods": 0.12, "endpoints": 0.045, "app": 0.045, "hpa": 0.045, "netpol": 0.045}
START = ["start", "--force", "--driver=docker", "--cpus=4", "--memory=8192", "--kubernetes-version=v1.29.0",
         "--cni=calico", "--addons=ingress,metrics-server,storage-provisioner"]
as_dict, as_list = chart.as_dict, chart.as_list


def zero(reason, **detail):
    return {name: 0.0 for name in WEIGHTS}, {"reason": reason, **detail}


def normalize(reference):
    """docker's reference normalisation: postgres:15 -> docker.io/library/postgres:15."""
    name, tag = reference, "latest"
    last = reference.rsplit("/", 1)[-1]
    if ":" in last:
        name, tag = reference.rsplit(":", 1)
    first = name.split("/", 1)[0]
    if "/" not in name:
        name = "docker.io/library/" + name
    elif not ("." in first or ":" in first or first == "localhost"):
        name = "docker.io/" + name
    return f"{name}:{tag}"


def inspect_bundle(path):
    """(images {normalised tag: image id}, reason): what `docker load` will tag."""
    try:
        if path.stat().st_size > 12 * 1024 ** 3:
            return None, "image archive larger than 12 GiB"
        with tarfile.open(path, "r:*") as archive:
            member = archive.getmember("manifest.json")
            if member.size > 4 * 1024 * 1024:
                return None, "manifest.json too large"
            manifest = json.loads(archive.extractfile(member).read().decode("utf-8"))
    except KeyError:
        return None, "not a `docker save` archive (no manifest.json)"
    except (tarfile.TarError, OSError, EOFError, ValueError, UnicodeDecodeError, gzip.BadGzipFile) as error:
        return None, f"unreadable image archive ({error.__class__.__name__})"
    if not isinstance(manifest, list):
        return None, "manifest.json is not a list"
    images = {}
    for entry in manifest:
        if not isinstance(entry, dict) or not isinstance(entry.get("Config"), str):
            return None, "manifest.json entry without Config"
        image_id = "sha256:" + entry["Config"].rsplit("/", 1)[-1].removesuffix(".json")
        for tag in entry.get("RepoTags") or []:
            if isinstance(tag, str):
                images[normalize(tag)] = image_id
    if not images:
        return None, "the archive holds no tagged image"
    return images, ""


class Cluster:
    def __init__(self, work):
        self.work = work
        # Minikube appends .minikube to a MINIKUBE_HOME that does not already end in it.
        self.home = work / ".minikube"
        self.kubeconfig = work / "kubeconfig"
        self.env = {
            "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "HOME": str(work / "home"), "LANG": "C.UTF-8", "MINIKUBE_HOME": str(self.home),
            "KUBECONFIG": str(self.kubeconfig), "MINIKUBE_IN_STYLE": "false",
            "HELM_CACHE_HOME": str(work / "helm/cache"), "HELM_CONFIG_HOME": str(work / "helm/config"),
            "HELM_DATA_HOME": str(work / "helm/data"),
        }
        self.namespace = chart.NAMESPACE
        self.node_ip = None
        self.log = []

    def _note(self, argv, result):
        self.log.append({"argv": [str(a) for a in argv][:12], "rc": result.returncode,
                         "out": "" if "json" in argv else (result.stdout or "")[-600:],
                         "err": (result.stderr or "")[-600:]})
        if len(self.log) > 400:
            del self.log[:100]

    def minikube(self, *arguments, timeout=600):
        result = run([MINIKUBE, *arguments], env=self.env, timeout=timeout)
        self._note([MINIKUBE, *arguments], result)
        return result

    def kubectl(self, *arguments, timeout=60, stdin=None):
        result = run([KUBECTL, *arguments], env=self.env, timeout=timeout, stdin=stdin)
        self._note([KUBECTL, *arguments], result)
        return result

    def get(self, *arguments, namespaced=True):
        scope = ["-n", self.namespace] if namespaced else []
        result = self.kubectl("get", *arguments, *scope, "-o", "json")
        if result.returncode != 0:
            raise EvaluatorFault(f"kubectl get {' '.join(arguments)} failed: {result.stderr[-400:]}")
        return json.loads(result.stdout)

    # ------------------------------------------------------------------ the cluster

    def start(self):
        for sub in ("home", "helm/cache", "helm/config", "helm/data", ".minikube/config"):
            (self.work / sub).mkdir(parents=True, exist_ok=True)
        if not (self.home / "cache").exists():
            (self.home / "cache").symlink_to(IMAGE_CACHE)
        (self.home / "config" / "config.json").write_text('{"WantUpdateNotification": false}\n')
        self.offline()
        for attempt in range(2):
            result = self.minikube(*START, timeout=1500)
            if result.returncode == 0:
                break
            self.minikube("delete", timeout=300)
        else:
            raise EvaluatorFault("the evaluator's Minikube did not start: " + (result.stderr or result.stdout)[-1500:])
        ip = self.minikube("ip", timeout=60).stdout.strip()
        if not ip.startswith("192.168.49."):
            raise EvaluatorFault(f"the evaluator's Minikube node is at {ip!r}, outside {NODE_SUBNET}")
        self.node_ip = ip
        if not self.probe_image_intact():
            images = run([DOCKER, "exec", "minikube", "docker", "images", "--digests"], timeout=60).stdout
            raise EvaluatorFault("the probe image is not the preloaded postgres:15 in the evaluator's node:\n" + images[:3000])
        deadline = time.monotonic() + 900
        while time.monotonic() < deadline:
            pods = self.get("pods", "-A", namespaced=False)["items"]
            names = {as_dict(p.get("metadata")).get("name", "") for p in pods}
            needed = ("calico-node", "calico-kube-controllers", "coredns", "ingress-nginx-controller",
                      "metrics-server", "kube-apiserver")
            if all(any(n.startswith(prefix) for n in names) for prefix in needed) and all(
                    _ready(p) for p in pods if as_dict(p.get("status")).get("phase") != "Succeeded"):
                return
            time.sleep(10)
        raise EvaluatorFault("the evaluator's cluster add-ons did not become ready in 900 s")

    def offline(self):
        """Cut this VM and the node off from the internet, as the agent's VM is: only the guest's
        own link (172.30.0.0/24), loopback and the Docker networks stay. Minikube can then use
        nothing the image does not hold, and no pod can pull an image."""
        iptables = "/usr/sbin/iptables"
        if run([iptables, "-n", "-L", "ALE-OFFLINE"], timeout=30).returncode == 0:
            return
        rules = [["-N", "ALE-OFFLINE"], ["-A", "ALE-OFFLINE", "-o", "lo", "-j", "RETURN"],
                 ["-A", "ALE-OFFLINE", "-m", "conntrack", "--ctstate", "ESTABLISHED,RELATED", "-j", "RETURN"]]
        rules += [["-A", "ALE-OFFLINE", "-d", net, "-j", "RETURN"] for net in ("172.30.0.0/24", NODE_SUBNET, "172.17.0.0/16")]
        rules += [["-A", "ALE-OFFLINE", "-j", "REJECT"], ["-I", "OUTPUT", "-j", "ALE-OFFLINE"],
                  ["-I", "DOCKER-USER", "-s", NODE_SUBNET, "!", "-d", NODE_SUBNET, "-j", "REJECT"]]
        for rule in rules:
            run([iptables, *rule], timeout=30, check=True)

    def probe_image_intact(self):
        result = run([DOCKER, "exec", "minikube", "docker", "image", "inspect", "--format", "{{.Id}}", PROBE_IMAGE],
                     timeout=60)
        return result.returncode == 0 and result.stdout.strip() == PROBE_IMAGE_ID

    def node_images(self):
        result = run([DOCKER, "exec", "minikube", "docker", "images", "--no-trunc",
                      "--format", "{{.Repository}}:{{.Tag}} {{.ID}}"], timeout=120, check=True)
        images = {}
        for line in result.stdout.splitlines():
            reference, _, image_id = line.rpartition(" ")
            if "<none>" not in reference:
                images[normalize(reference)] = image_id
        return images

    def load(self, bundle):
        images, reason = inspect_bundle(bundle)
        if images is None:
            return False, reason
        present = self.node_images()
        clashes = sorted(tag for tag, image_id in images.items() if tag in present and present[tag] != image_id)
        if clashes:
            return False, "the archive retags images the cluster holds: " + ", ".join(clashes[:5])
        with open(bundle, "rb") as stream:
            result = run([DOCKER, "exec", "-i", "minikube", "docker", "load"], timeout=1200, binary_stdin=stream)
        if result.returncode != 0:
            return False, "docker load failed: " + (result.stderr or result.stdout)[-400:]
        if not self.probe_image_intact():
            return False, "loading the archive changed the probe image postgres:15"
        return True, sorted(images)

    def install(self, chart_dir, docs, stage):
        namespaces = {as_dict(d.get("metadata")).get("namespace") for d in docs if d.get("kind") not in CLUSTER_SCOPED}
        namespaces.discard(None)
        namespaces = {str(n) for n in namespaces if n != ""}
        if len(namespaces) > 1:
            return False, 'multiple installation namespaces'
        self.namespace = chart.release_namespace(docs)
        if not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', self.namespace):
            return False, 'invalid installation namespace'
        if self.namespace in SYSTEM_NAMESPACES:
            return False, f"the chart places its resources in {self.namespace}"
        if self.namespace != "default":
            created = self.kubectl("create", "namespace", self.namespace)
            if created.returncode != 0:
                raise EvaluatorFault("could not create the namespace: " + created.stderr[-400:])
        self.kubectl("label", "--overwrite", "namespace", self.namespace,
                     "pod-security.kubernetes.io/enforce=baseline", "pod-security.kubernetes.io/enforce-version=v1.29",
                     "pod-security.kubernetes.io/warn=baseline")
        binding = self.kubectl("-n", self.namespace, "create", "rolebinding", "ale-chart-installer",
                               "--clusterrole=admin", f"--user={INSTALLER}")
        if binding.returncode != 0:
            raise EvaluatorFault("could not bind the installer: " + binding.stderr[-400:])
        copy = self.work / "chart"
        shutil.copytree(chart_dir, copy, symlinks=True)
        renderer = self.work / "postrender.sh"
        renderer.write_text(f"#!/bin/sh\nexec {chart_python()} -I {stage / 'k8sscore' / 'postrender.py'}\n")
        renderer.chmod(0o755)
        result = run([HELM, "install", RELEASE, str(copy), "--namespace", self.namespace,
                      "--kube-as-user", INSTALLER, "--post-renderer", str(renderer), "--timeout", "10m0s"],
                     env=self.env, timeout=900)
        self._note(["helm", "install"], result)
        if result.returncode != 0:
            return False, "helm install failed: " + (result.stderr or result.stdout)[-800:]
        return True, (result.stdout or "")[-400:]

    # ------------------------------------------------------------------ observations

    def selector_of(self, kind, name):
        result = self.kubectl("get", kind, name, "-n", self.namespace, "-o", "json")
        if result.returncode != 0:
            return None, {}
        workload = json.loads(result.stdout)
        selector = as_dict(as_dict(workload.get("spec")).get("selector"))
        return selector, chart.pod_labels(workload)

    def pod_security_refusals(self):
        events = self.get("events")["items"]
        return sorted({as_dict(e.get("involvedObject")).get("name", "") for e in events
                       if "violates PodSecurity" in str(e.get("message", ""))})

    def pods_state(self):
        pods = [p for p in self.get("pods")["items"]
                if not as_dict(as_dict(p.get("metadata")).get("labels")).get("ale-verify-probe")
                and not as_dict(p.get("metadata")).get("deletionTimestamp")]
        active = [p for p in pods if not (
            as_dict(p.get("status")).get("phase") in ("Succeeded", "Failed")
            and any(o.get("kind") == "Job" for o in as_list(as_dict(p.get("metadata")).get("ownerReferences"))
                    if isinstance(o, dict)))]
        roles = {}
        for role, kind in (("frontend", "deployment"), ("backend", "deployment"), ("db", "statefulset")):
            selector, _labels = self.selector_of(kind, role)
            roles[role] = [] if selector is None else [
                as_dict(p.get("metadata")).get("name") for p in active
                if chart.selects(selector, {str(k): str(v) for k, v in as_dict(as_dict(p.get("metadata")).get("labels")).items()})]
        unready = [as_dict(p.get("metadata")).get("name") for p in active if not _ready(p)]
        restarts = {as_dict(p.get("metadata")).get("name"): sum(
            as_dict(c).get("restartCount", 0) for c in as_list(as_dict(p.get("status")).get("containerStatuses")))
            for p in active}
        ok = len(roles['frontend']) >= 2 and len(roles['backend']) >= 2 and len(roles['db']) == 1 and not unready
        return ok, {"roles": roles, "unready": unready, "restarts": restarts}

    def wait_ready(self, seconds):
        """All pods Ready and still Ready 30 s later with no container restarted in between, so a
        crash-looping pod caught in a Ready moment does not count."""
        deadline = time.monotonic() + seconds
        state = (False, {})
        while time.monotonic() < deadline:
            refused = self.pod_security_refusals()
            if refused:
                return None, {"refused_by_pod_security": refused}
            state = self.pods_state()
            if state[0]:
                time.sleep(30)
                again = self.pods_state()
                if again[0] and again[1]["restarts"] == state[1]["restarts"]:
                    return True, again[1]
                state = again
            time.sleep(10)
        return False, state[1]

    def endpoints(self):
        objects = self.get("deployments,statefulsets,services")["items"]
        services = chart.required_services(objects)
        endpoints = {as_dict(item.get("metadata")).get("name"): item for item in self.get("endpoints")["items"]}
        populated = {role: [] for role in services}
        for role, candidates in services.items():
            for candidate in candidates:
                name = chart.name_of(candidate["service"])
                subsets = as_list(as_dict(endpoints.get(name)).get("subsets"))
                if any((role != 'frontend' or port['node_port'] == 30080) and any(
                    as_dict(subset).get("addresses") and any(
                        as_dict(endpoint_port).get("port") == port["target_port"]
                        and as_dict(endpoint_port).get("protocol", "TCP") == "TCP"
                        and as_dict(endpoint_port).get("name", "") == port["name"]
                        for endpoint_port in as_list(as_dict(subset).get("ports"))
                    ) for subset in subsets
                ) for port in candidate["ports"]):
                    populated[role].append(name)
        return all(populated.values()), {"populated": populated}

    def backend_connection(self):
        """The backend's own database settings (app.py's defaults where it sets none). `users`:
        the user its DB_USER or POSTGRES_USER names, then postgres, the user the supplied app.py
        connects as whatever those say."""
        result = self.kubectl("get", "deployment", "backend", "-n", self.namespace, "-o", "json")
        if result.returncode != 0:
            return None
        container = chart.main_container(json.loads(result.stdout))
        values = {}
        for source in as_list(container.get("envFrom")):
            source = as_dict(source)
            for field, kind in (("secretRef", "secret"), ("configMapRef", "configmap")):
                reference = as_dict(source.get(field))
                if reference.get("name"):
                    for key, value in self._data(kind, reference["name"]).items():
                        values[str(source.get("prefix", "")) + key] = value
        for env in as_list(container.get("env")):
            env = as_dict(env)
            name = env.get("name")
            if not name:
                continue
            if "value" in env:
                values[name] = str(env["value"])
                continue
            value_from = as_dict(env.get("valueFrom"))
            for field, kind in (("secretKeyRef", "secret"), ("configMapKeyRef", "configmap")):
                reference = as_dict(value_from.get(field))
                if reference.get("name"):
                    found = self._data(kind, reference["name"]).get(str(reference.get("key")))
                    if found is not None:
                        values[name] = found
        port = values.get("DB_PORT", "5432")
        named = values.get("DB_USER") or values.get("POSTGRES_USER") or "postgres"
        return {
            "host": values.get("DB_HOST", "db"),
            "port": port if port.isdigit() else "5432",
            "dbname": values.get("DB_NAME", "webapp"),
            "users": list(dict.fromkeys([named, "postgres"])),
            "password": values.get("DB_PASSWORD", ""),
        }

    def _data(self, kind, name):
        result = self.kubectl("get", kind, name, "-n", self.namespace, "-o", "json")
        if result.returncode != 0:
            return {}
        item = json.loads(result.stdout)
        data = {}
        for key, value in as_dict(item.get("data")).items():
            if kind == "secret":
                try:
                    value = base64.b64decode(str(value)).decode("utf-8")
                except (ValueError, UnicodeDecodeError):
                    continue
            data[str(key)] = str(value)
        return data

    def probe(self, labels, command, env=(), timeout=150):
        """Run a probe pod and return (exit code or None, output)."""
        name = "ale-probe-" + uuid.uuid4().hex[:10]
        pod = {
            "apiVersion": "v1", "kind": "Pod",
            "metadata": {"name": name, "namespace": self.namespace,
                         "labels": {**labels, "ale-verify-probe": "true"}},
            "spec": {
                "restartPolicy": "Never",
                "automountServiceAccountToken": False,
                "terminationGracePeriodSeconds": 0,
                "securityContext": {"runAsNonRoot": True, "runAsUser": 999, "runAsGroup": 999,
                                    "seccompProfile": {"type": "RuntimeDefault"}},
                "containers": [{
                    "name": "probe", "image": PROBE_IMAGE, "imagePullPolicy": "Never",
                    "command": command,
                    "env": [{"name": key, "value": value} for key, value in env],
                    "securityContext": {"allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}},
                    "resources": {"requests": {"cpu": "50m", "memory": "32Mi"},
                                  "limits": {"cpu": "250m", "memory": "128Mi"}},
                }],
            },
        }
        created = self.kubectl("create", "-f", "-", stdin=json.dumps(pod))
        if created.returncode != 0:
            return None, "probe pod refused: " + created.stderr[-300:]
        try:
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                result = self.kubectl("get", "pod", name, "-n", self.namespace, "-o", "json")
                if result.returncode == 0:
                    status = as_dict(json.loads(result.stdout).get("status"))
                    if status.get("phase") in ("Succeeded", "Failed"):
                        statuses = as_list(status.get("containerStatuses"))
                        first = as_dict(statuses[0]) if statuses else {}
                        code = as_dict(as_dict(first.get("state")).get("terminated")).get("exitCode")
                        logs = self.kubectl("logs", name, "-n", self.namespace).stdout
                        return (code if type(code) is int else None), logs[-2000:]
                time.sleep(2)
            return None, "probe pod did not finish"
        finally:
            self.kubectl("delete", "pod", name, "-n", self.namespace, "--ignore-not-found", "--wait=false")


def chart_python():
    return sys.executable


def _ready(pod):
    status = as_dict(pod.get("status"))
    return status.get("phase") == "Running" and any(
        as_dict(c).get("type") == "Ready" and as_dict(c).get("status") == "True" for c in as_list(status.get("conditions")))


def http(url, method="GET", body=None, host=None, timeout=10):
    headers = {"Accept": "application/json, text/html"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if host:
        headers["Host"] = host
    request = urllib.request.Request(url, data=body, method=method, headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as response:
            return response.status, response.read(4 * 1024 * 1024)
    except urllib.error.HTTPError as error:
        return error.code, error.read(65536)
    except (urllib.error.URLError, OSError, ValueError) as error:
        return None, str(error).encode()


def _names(payload):
    try:
        value = json.loads(payload.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(value, list):
        return None
    return {str(item.get("name")) for item in value if isinstance(item, dict) and "name" in item}


def _until(check, seconds, interval=5):
    deadline = time.monotonic() + seconds
    outcome = check()
    while not outcome[0] and time.monotonic() < deadline:
        time.sleep(interval)
        outcome = check()
    return outcome


def browser_diagnostic(phase, result, log):
    def tail(text, limit):
        if isinstance(text, bytes):
            text = text.decode('utf-8', 'replace')
        text = re.sub(r'https?://\S+', '[URL]', text or '', flags=re.I)
        return ' '.join(text.split())[-limit:] or '(empty)'

    status = 'timeout'
    if not isinstance(result, subprocess.TimeoutExpired):
        code = result.returncode
        status = f'exit={code}'
        number = -code if code < 0 else code - 128
        if number in signal.valid_signals() and number < signal.SIGRTMIN:
            status += f' ({signal.Signals(number).name})'
    log.seek(0, 2)
    status += f', stdout length={len(result.stdout or "")}'
    if phase != 'preflight':
        return f'{status}, stderr length={len(result.stderr or "")}, Xvfb bytes={log.tell()}'
    log.seek(max(0, log.tell() - 1024))
    return (f'{status}, stdout: {tail(result.stdout, 1000)}; '
            f'stderr: {tail(result.stderr, 1000)}; Xvfb: {tail(log.read(1024), 500)}')


def frontend_display(work, url, expected):
    with TemporaryDirectory(dir='/run', prefix=f'{work.parent.name}-browser-') as directory:
        parent = Path(directory)
        parent.chmod(0o755)
        return _display_in(parent, url, expected)


def _display_in(parent, url, expected):
    home = parent / 'browser'
    home.mkdir(mode=0o700)
    runtime = home / 'run'
    runtime.mkdir(mode=0o700)
    program = parent / 'browser.py'
    shutil.copyfile(Path(__file__).with_name('browser.py'), program)
    program.chmod(0o644)
    env = {'PATH': '/usr/bin:/bin', 'HOME': str(home), 'LANG': 'C.UTF-8',
           'XDG_RUNTIME_DIR': str(runtime), 'GDK_BACKEND': 'x11', 'NO_AT_BRIDGE': '1',
           'LIBGL_ALWAYS_SOFTWARE': '1', 'WEBKIT_DISABLE_DMABUF_RENDERER': '1'}
    smoke = 'data:text/html,' + urllib.parse.quote('<body><script>document.body.append(6 * 7)</script>')
    with (home / 'xvfb.log').open('x+b') as log, browser_profile() as profile:
        scorer_owned(home)
        command = ['/usr/bin/xvfb-run', '-a', '-e', log.name, '/usr/bin/dbus-run-session', '--',
                   '/usr/bin/python3', '-I', '-X', 'faulthandler', str(program)]
        for phase, address, names in [('preflight', smoke, ['42']), ('frontend', url, list(expected))]:
            try:
                result = as_scorer([*command, address, *names], env=env, cwd=str(home), timeout=45, profile=profile)
            except OSError as error:
                raise EvaluatorFault(f'WebKit {phase}: cannot launch {error.filename}: {error.strerror}') from None
            except subprocess.TimeoutExpired as error:
                diagnostic = f'WebKit {phase}: {browser_diagnostic(phase, error, log)}'
                if phase == 'frontend':
                    return False, diagnostic
                raise EvaluatorFault(diagnostic) from None
            if result.returncode:
                raise EvaluatorFault(f'WebKit {phase}: {browser_diagnostic(phase, result, log)}')
            try:
                reply, = (line[len(REPLY_PREFIX):] for line in result.stdout.splitlines()
                          if line.startswith(REPLY_PREFIX))
                seen = json.loads(reply)
            except ValueError:
                seen = None
            if not isinstance(seen, list) or any(name not in names for name in seen):
                raise EvaluatorFault(f'WebKit {phase}: invalid browser reply; {browser_diagnostic(phase, result, log)}')
            if phase == 'preflight' and seen != names:
                raise EvaluatorFault(f'WebKit preflight: JS text not rendered; {browser_diagnostic(phase, result, log)}')
    return seen == names, seen


def api_hosts(ingresses):
    return sorted({host.replace('*.', 'probe.', 1) for _, kind, _, api, host in chart.ingress_routes(ingresses)
                   if api and kind != 'Exact'}) or ['']


def db_pod(cluster):
    pods = [pod for pod in cluster.get('pods')['items'] if any(
        owner.get('kind') == 'StatefulSet' and owner.get('name') == 'db'
        for owner in pod['metadata'].get('ownerReferences', []))]
    return pods[0] if len(pods) == 1 else {}


def bound_storage(cluster, pod, directory):
    spec = as_dict(pod.get('spec'))
    workload = {'metadata': {'name': 'db'}, 'spec': {'template': pod}}
    container = chart.main_container(workload)
    if not directory:
        values = chart.environment(cluster.get('configmaps')['items'], workload, container)
        directory = values.get('PGDATA', ('', '/var/lib/postgresql/data'))[1]
    mount = chart.data_mount(container, directory)
    ref = next((volume.get('persistentVolumeClaim', {}) for volume in spec.get('volumes', [])
                if mount and volume.get('name') == mount), {})
    claim = next((item for item in cluster.get('pvc')['items'] if chart.name_of(item) == ref.get('claimName')), None)
    bound = (claim and not ref.get('readOnly') and claim.get('status', {}).get('phase') == 'Bound'
             and chart.claim_spec(claim))
    return bool(bound), ref.get('claimName')


def replace_db(cluster, pod):
    uid = as_dict(pod.get('metadata')).get('uid')
    if not uid:
        return False, 'no single database pod'
    result = cluster.kubectl('delete', 'pod', chart.name_of(pod), '-n', cluster.namespace, '--wait=false')
    if result.returncode:
        return False, 'database pod not deleted'

    def recovered():
        current = db_pod(cluster)
        new_uid = as_dict(current.get('metadata')).get('uid')
        return bool(new_uid and new_uid != uid and _ready(current)), new_uid

    return _until(recovered, 180)


def application(cluster, patience):
    """The app check: frontend page, seeded items through NodePort and Ingress, a POST that
    lands in PostgreSQL. `patience` is how long each route may take to answer (shorter when the
    pods never became ready)."""
    ip = cluster.node_ip
    detail = {}
    ingresses = [dict(item, kind='Ingress') for item in cluster.get("ingress")["items"]]
    hosts = api_hosts(ingresses)

    def page():
        status, body = http(f"http://{ip}:30080/")
        return status == 200 and bool(body), status

    def items_via(url, host, wanted):
        def check():
            status, body = http(url, host=host)
            names = _names(body) if status == 200 else None
            return names is not None and set(wanted) <= names, {"status": status,
                                                                "names": sorted(names)[:20] if names else None}
        return check

    detail["frontend_page"] = _until(page, patience)
    detail["nodeport_items"] = _until(items_via(f"http://{ip}:30080/api/items", None, SEED), patience)
    detail["ingress_items"] = {}
    ingress_ok, ingress_host = False, None
    for host in hosts:
        outcome = _until(items_via(f"http://{ip}/api/items", host or None, SEED), patience)
        detail["ingress_items"][host or "*"] = outcome
        if outcome[0]:
            ingress_ok, ingress_host = True, host or None
            break
    probe_name = "ale-probe-" + uuid.uuid4().hex[:8]
    status, body = http(f"http://{ip}:30080/api/items", method="POST",
                        body=json.dumps({"name": probe_name, "description": "evaluator probe"}).encode())
    try:
        created = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        created = None
    posted = status in (200, 201) and isinstance(created, dict) and created.get("name") == probe_name
    detail["post"] = {"status": status, "ok": posted}
    listed = stored = bound = retained = None
    if posted:
        detail['nodeport_readback'] = _until(items_via(f'http://{ip}:30080/api/items', None, (probe_name,)), 30)
        if ingress_ok:
            detail['ingress_readback'] = _until(items_via(f'http://{ip}/api/items', ingress_host, (probe_name,)), 30)
            listed = detail['nodeport_readback'][0] and detail['ingress_readback'][0]
    detail['post_listed'] = listed
    detail['frontend_display'] = (frontend_display(cluster.work, f'http://{ip}:30080/',
                                 (*SEED, probe_name) if posted else SEED) if detail['frontend_page'][0]
                                 else (False, 'page unavailable'))
    connection = cluster.backend_connection()
    if posted and connection is None:
        stored = False
        detail['database'] = {'reason': 'backend database connection unavailable'}
    elif posted:
        _selector, labels = cluster.selector_of("deployment", "backend")
        attempts = []
        def query(user, statement):
            return cluster.probe(labels, [
                "psql", "-X", "-At", "-v", "ON_ERROR_STOP=1",
                f"host={connection['host']} port={connection['port']} dbname={connection['dbname']} "
                f"user={user} connect_timeout=10",
                "-c", statement], env=[("PGPASSWORD", connection["password"]), ("HOME", "/tmp")])

        for user in connection["users"]:
            code, output = query(user, 'SELECT name FROM items')
            attempts.append({"user": user, "exit": code, "output": output[-300:] if code != 0 else ""})
            if code == 0:
                break
        rows = set(output.splitlines()) if code == 0 else set()
        stored = set(SEED) <= rows and probe_name in rows
        detail["database"] = {"exit": code, "seeded": sorted(set(SEED) & rows), "probe_row": probe_name in rows,
                              "attempts": attempts}
        if stored:
            pod = db_pod(cluster)
            code, directory = query(user, 'SHOW data_directory')
            bound, detail['data_claim'] = bound_storage(cluster, pod, directory.strip() if code == 0 else '')
            detail['replacement'] = replace_db(cluster, pod)
            retained = detail['replacement'][0]
            if retained:
                def readback():
                    code, output = query(user, 'SELECT name FROM items')
                    return code == 0 and {*SEED, probe_name} <= set(output.splitlines()), code

                retained, detail['readback_exit'] = _until(readback, 60)
                _until(cluster.pods_state, 90)
    milestones = {'rendered_items': detail['frontend_display'][0], 'nodeport_seed': detail['nodeport_items'][0],
                  'ingress_seed': ingress_ok, 'post': posted, 'both_routes_list_post': listed,
                  'sql_rows': stored, 'bound_storage': bound, 'survived_replacement': retained}
    detail['milestones'] = milestones
    return all(milestones.values()), detail


def hpa(cluster, seconds=240):
    readings = []

    def check():
        for item in cluster.get("hpa")["items"]:
            target = as_dict(as_dict(item.get("spec")).get("scaleTargetRef"))
            if target.get("kind") != "Deployment" or target.get("name") != "backend":
                continue
            for metric in as_list(as_dict(item.get("status")).get("currentMetrics")):
                resource = as_dict(as_dict(metric).get("resource"))
                value = as_dict(resource.get("current")).get("averageUtilization")
                if as_dict(metric).get("type") == "Resource" and resource.get("name") == "cpu" and type(value) is int and value >= 0:
                    readings.append(value)
        return bool(readings), readings

    return _until(check, seconds, interval=10)


def network_policy(cluster):
    connection = cluster.backend_connection()
    if connection is None:
        return False, {"reason": "no Deployment backend"}
    outcomes = {}
    for role in ("backend", "frontend", "unrelated"):
        labels = ({'app': 'webapp', 'tier': 'unrelated'} if role == 'unrelated'
                  else cluster.selector_of('deployment', role)[1])
        if not labels:
            outcomes[role] = "NO_WORKLOAD"
            continue
        code, output = cluster.probe(labels, ["pg_isready", "-h", connection["host"], "-p", connection["port"], "-t", "6"])
        outcomes[role] = {0: "REACHED", 1: "REACHED", 2: "BLOCKED"}.get(code, f"PROBE_FAILED:{code}")
        outcomes[role + "_output"] = output[-200:]
    return (outcomes.get('backend') == 'REACHED' and outcomes.get('frontend') == outcomes.get('unrelated') == 'BLOCKED'), outcomes


def score(output_dir, docs, work, stage):
    """Item scores (0 or 1 each) and the evidence."""
    bundle = output_dir / BUNDLE
    if not bundle.is_file():
        return zero(f"output/{BUNDLE} missing")
    cluster = Cluster(work)
    cluster.start()
    loaded, loaded_detail = cluster.load(bundle)
    if not loaded:
        return zero(loaded_detail, log=cluster.log[-20:])
    installed, install_detail = cluster.install(output_dir / "helm" / "webapp-chart", docs, stage)
    if not installed:
        return zero(install_detail, namespace=cluster.namespace, log=cluster.log[-20:])
    ready, ready_detail = cluster.wait_ready(480)
    if ready is None:
        return zero("pods refused by Pod Security baseline", **ready_detail)
    detail = {"namespace": cluster.namespace, "images": loaded_detail, "ready": ready_detail}
    items = {}
    endpoints_first, detail["endpoints"] = cluster.endpoints()
    items["app"], detail["app"] = application(cluster, 120 if ready else 20)
    items["hpa"], detail["hpa"] = hpa(cluster, 240 if ready else 30)
    items["netpol"], detail["netpol"] = network_policy(cluster)
    detail['netpol']['backend_only_rules'] = chart.backend_only(docs)
    items['netpol'] = items['netpol'] and detail['netpol']['backend_only_rules']
    still_ready, detail["ready_at_end"] = cluster.pods_state()
    items["pods"] = bool(ready and still_ready)
    # Endpoints must be ready at the start and at the end of the checks, minutes apart.
    endpoints_last, detail["endpoints_at_end"] = cluster.endpoints()
    items["endpoints"] = endpoints_first and endpoints_last
    detail["log"] = cluster.log[-30:]
    return {name: float(bool(items[name])) for name in WEIGHTS}, detail
