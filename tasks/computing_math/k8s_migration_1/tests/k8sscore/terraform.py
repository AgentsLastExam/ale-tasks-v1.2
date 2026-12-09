"""Terraform: v1.1's four structural checks (0.025 each) and its native gate, both rebuilt.

Structure, read with hcl.py from output/terraform/ and the local modules it calls (inside
output/), comments ignored:
  required_providers  a terraform block with a required_providers block;
  variables           every variable block has a description; a configuration with no
                      variables passes when it declares a resource, data source or module;
  outputs             at least one output block;
  minikube            a minikube_cluster resource, or a null_resource / terraform_data whose
                      local-exec runs `minikube ... start`, whose own text (var.* and local.*
                      references replaced by their defaults, local values and module inputs)
                      names calico and the ingress, metrics-server and storage-provisioner
                      addons. v1.1 counted these words anywhere, comments included.
Native gate: `terraform init -backend=false` and `terraform validate` in a copy of the whole
output/ tree (so ../helm/... and ../modules references resolve), offline, from the image's
provider mirror only, as the unprivileged scorer account with a scratch HOME and a root-owned CLI
configuration. A failure the configuration causes makes the Terraform component 0; v1.1 raised an
evaluation error for most init failures and validated output/terraform alone.
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import hcl
from .runner import EvaluatorFault, as_scorer, scorer_owned

TERRAFORM = "/opt/terraform-1.7.0/bin/terraform"
MIRROR = "/usr/share/terraform/plugins"
ADDONS = ("ingress", "metrics-server", "storage-provisioner")
COPY_IGNORE = shutil.ignore_patterns(".terraform", "*.tfstate", "*.tfstate.*", "node_modules", ".git", "images")


def _read(path):
    try:
        return path.read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return ""


def _module_files(output_dir):
    """The .tf files under output/terraform/ and under local module directories they call."""
    root = output_dir / "terraform"
    seen, files, queue = set(), [], [root]
    while queue and len(seen) < 32:
        directory = queue.pop(0)
        try:
            real = directory.resolve()
        except OSError:
            continue
        if real in seen or not real.is_dir() or not real.is_relative_to(output_dir.resolve()):
            continue
        seen.add(real)
        tree = sorted(p for p in real.rglob("*.tf") if ".terraform" not in p.parts and p.is_file())
        for path in tree:
            files.append(path)
            for _kind, _labels, body in hcl.blocks(_read(path), "module"):
                for item in hcl.items(body):
                    if item[0] == "attr" and item[1] == "source":
                        source = hcl.unquote(item[2])
                        if source.startswith(("./", "../")):
                            queue.append(path.parent / source)
    return files


def _substitute(text, values, depth=0):
    """Replace var.X / local.X with the text of their known values (twice, for chains)."""
    def replace(match):
        found = values.get((match.group(1), match.group(2)))
        return " ".join(found) if found else match.group(0)
    result = re.sub(r"\b(var|local)\.([A-Za-z_][A-Za-z0-9_-]*)", replace, text)
    return _substitute(result, values, depth + 1) if depth < 2 and result != text else result


def structure(output_dir):
    """The four structural checks, each True or False, with what was found."""
    files = _module_files(output_dir)
    parsed = [(path, hcl.blocks(_read(path))) for path in files]
    every = [block for _path, blocks in parsed for block in blocks]
    values = {}
    variables, resources = [], []
    for kind, labels, body in every:
        if kind == "variable" and labels:
            attributes = {item[1]: item[2] for item in hcl.items(body) if item[0] == "attr"}
            variables.append((labels[0], attributes))
            if "default" in attributes:
                values.setdefault(("var", labels[0]), []).append(attributes["default"])
        elif kind == "locals":
            for item in hcl.items(body):
                if item[0] == "attr":
                    values.setdefault(("local", item[1]), []).append(item[2])
        elif kind == "module":
            for item in hcl.items(body):
                if item[0] == "attr":
                    values.setdefault(("var", item[1]), []).append(item[2])
        if kind in ("resource", "data", "module"):
            resources.append((kind, labels, body))
    required = any(
        kind == "terraform" and any(item[0] == "block" and item[1] == "required_providers" for item in hcl.items(body))
        for kind, _labels, body in every
    )
    described = all("description" in attributes for _name, attributes in variables)
    variables_ok = described and bool(variables or resources)
    outputs = any(kind == "output" for kind, _labels, _body in every)
    minikube, candidates = False, []
    for kind, labels, body in resources:
        if kind != "resource" or not labels:
            continue
        text = _substitute(body, values).lower()
        if labels[0] == "minikube_cluster":
            runs_minikube = True
        elif labels[0] in ("null_resource", "terraform_data"):
            runs_minikube = any(
                item[0] == "block" and item[1] == "provisioner" and item[2][:1] == ["local-exec"]
                and re.search(r"minikube\S*\s+start\b", _substitute(item[3], values).lower())
                for item in hcl.items(body)
            )
        else:
            continue
        names = "calico" in text and all(addon in text for addon in ADDONS)
        candidates.append({"resource": ".".join(labels[:2]), "runs_minikube": runs_minikube, "calico_and_addons": names})
        minikube = minikube or (runs_minikube and names)
    return {
        "required_providers": required,
        "variable_descriptions": variables_ok,
        "output_blocks": outputs,
        "minikube_config": minikube,
    }, {"files": [str(p.relative_to(output_dir)) if p.is_relative_to(output_dir) else str(p) for p in files],
        "variables": len(variables), "minikube_candidates": candidates}


def _cli_config(directory):
    path = directory / "terraform.rc"
    path.write_text(
        'provider_installation {\n  filesystem_mirror {\n    path    = "%s"\n    include = ["*/*/*"]\n  }\n}\n'
        "disable_checkpoint = true\n" % MIRROR,
        encoding="utf-8",
    )
    path.chmod(0o644)
    return path


def _run_terraform(chdir, arguments, scratch, rc, timeout):
    home = scratch / "home"
    env = {
        "PATH": "/usr/bin:/bin", "HOME": str(home), "LANG": "C.UTF-8",
        "TF_CLI_CONFIG_FILE": str(rc), "CHECKPOINT_DISABLE": "1", "TF_IN_AUTOMATION": "1",
        "TF_INPUT": "0",
    }
    return as_scorer([TERRAFORM, f"-chdir={chdir}", *arguments], env=env, timeout=timeout, cwd=str(scratch))


def preflight(scratch):
    """Terraform and the mirror work: a configuration the mirror serves initialises. The CLI
    configuration sits beside the scorer's scratch directory, root-owned."""
    rc = _cli_config(scratch.parent)
    probe = scratch / "preflight"
    probe.mkdir()
    (probe / "main.tf").write_text(
        'terraform {\n  required_providers {\n    null = {\n      source  = "hashicorp/null"\n'
        '      version = "3.3.2"\n    }\n  }\n}\n', encoding="utf-8")
    scorer_owned(scratch)
    result = _run_terraform(probe, ["init", "-backend=false", "-input=false", "-no-color"], scratch, rc, 300)
    if result.returncode != 0:
        raise EvaluatorFault("Terraform preflight failed: " + (result.stdout + result.stderr)[-1500:])
    shutil.rmtree(probe / ".terraform", ignore_errors=True)
    return rc


def validate(output_dir, scratch):
    """Native init + validate of output/terraform in a copy of output/; never raises for the
    configuration's own failures."""
    if not (output_dir / "terraform").is_dir():
        return {"valid": False, "reason": "output/terraform missing"}
    rc = preflight(scratch)
    copy = scratch / "output"
    shutil.copytree(output_dir, copy, symlinks=True, ignore=COPY_IGNORE)
    scorer_owned(scratch)
    chdir = copy / "terraform"
    try:
        init = _run_terraform(chdir, ["init", "-backend=false", "-input=false", "-no-color"], scratch, rc, 600)
    except subprocess.TimeoutExpired:
        return {"valid": False, "phase": "init", "reason": "terraform init timed out (600 s)"}
    if init.returncode != 0:
        return {"valid": False, "phase": "init", "diagnostic": (init.stdout + init.stderr)[-4000:]}
    try:
        checked = _run_terraform(chdir, ["validate", "-json", "-no-color"], scratch, rc, 300)
    except subprocess.TimeoutExpired:
        return {"valid": False, "phase": "validate", "reason": "terraform validate timed out (300 s)"}
    try:
        payload = json.loads(checked.stdout)
    except ValueError:
        payload = None
    if not isinstance(payload, dict) or type(payload.get("valid")) is not bool:
        return {"valid": False, "phase": "validate", "diagnostic": (checked.stdout + checked.stderr)[-4000:]}
    diagnostics = payload.get("diagnostics") if isinstance(payload.get("diagnostics"), list) else []
    return {"valid": payload["valid"] and checked.returncode == 0, "phase": "validate", "diagnostics": diagnostics[:20]}


def score(output_dir, scratch):
    checks, detail = structure(output_dir)
    native = validate(output_dir, scratch)
    detail["native_validation"] = native
    value = sum(checks.values()) / len(checks) if native["valid"] else 0.0
    return value, {**checks, **detail}
