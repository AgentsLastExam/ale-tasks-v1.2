"""Active HCL and Terraform JSON structure, gated by native offline init and validate."""

import json
import re
import shlex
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


def _json_blocks(kind, value, depth, labels=()):
    if isinstance(value, list):
        for entry in value:
            yield from _json_blocks(kind, entry, depth, labels)
    elif isinstance(value, dict):
        if not depth:
            yield kind, labels, value
        else:
            for label, nested in value.items():
                yield from _json_blocks(kind, nested, depth - 1, (*labels, label))


def _blocks(path):
    text = _read(path)
    if path.suffix == '.tf':
        yield from hcl.blocks(text)
        return
    try:
        document = json.loads(text)
    except ValueError:
        return
    depths = {'terraform': 0, 'locals': 0, 'variable': 1, 'module': 1, 'output': 1, 'resource': 2, 'data': 2}
    if isinstance(document, dict):
        for kind, depth in depths.items():
            yield from _json_blocks(kind, document.get(kind), depth)


def _attrs(body):
    if isinstance(body, dict):
        return {key: value if isinstance(value, str) else json.dumps(value) for key, value in body.items()}
    return {item[1]: hcl.unquote(item[2]) for item in hcl.items(body) if item[0] == 'attr'}


def _nested(body, kind, depth):
    if isinstance(body, dict):
        yield from _json_blocks(kind, body.get(kind), depth)
    else:
        yield from (item[1:] for item in hcl.items(body) if item[:2] == ('block', kind))


def _resolve(text, values):
    for _ in range(6):
        resolved = re.sub(r'(?:\$\{\s*)?\b((?:var|local)\.[\w-]+)(?:\s*\})?',
                          lambda match: values.get(match[1], match[0]), text)
        if resolved == text or len(resolved) > 65536:
            break
        text = resolved
    return re.sub(r'\$\{\s*join\(\s*","\s*,\s*\[(.*?)\]\s*\)\s*\}',
                  lambda match: ','.join(re.findall(r'"([\w-]+)"', match[1])), text, flags=re.S)


def _active(output_dir, files):
    root = output_dir.resolve()
    directory = root / 'terraform'
    defaults = {}
    auto = sorted([*directory.glob('*.auto.tfvars'), *directory.glob('*.auto.tfvars.json')])
    for path in [directory / 'terraform.tfvars', directory / 'terraform.tfvars.json', *auto]:
        if not path.is_file() or not path.resolve().is_relative_to(root):
            continue
        text = _read(path)
        if path.suffix == '.json':
            try:
                text = json.loads(text)
            except ValueError:
                continue
            if not isinstance(text, dict):
                continue
        else:
            text = hcl.strip_comments(text)
        defaults.update(_attrs(text))
        files.add(str(path.relative_to(root)))
    queue = [(directory, defaults, ())]
    while queue:
        directory, inputs, ancestors = queue.pop()
        directory = directory.resolve()
        if (directory in ancestors or not directory.is_relative_to(root) or not directory.is_dir()
                or len(ancestors) > 32):
            continue
        blocks = []
        for path in sorted(directory.iterdir()):
            if (not path.name.startswith('.') and path.name.endswith(('.tf', '.tf.json'))
                    and path.is_file() and path.resolve().is_relative_to(root)):
                files.add(str(path.relative_to(root)))
                blocks.extend(_blocks(path))
        values = {}
        for kind, labels, body in blocks:
            if kind == 'variable' and labels:
                values['var.' + labels[0]] = inputs.get(labels[0], _attrs(body).get('default', ''))
            if kind == 'locals':
                values.update({'local.' + key: value for key, value in _attrs(body).items()})
        for kind, labels, body in blocks:
            attrs = {key: _resolve(value, values) for key, value in _attrs(body).items()}
            if kind in ('resource', 'module') and (attrs.get('count') == '0' or attrs.get('for_each') == '{}'):
                continue
            if kind == 'module' and attrs.get('source', '').startswith(('./', '../')):
                queue.append((directory / attrs['source'], attrs, (*ancestors, directory)))
            yield kind, labels, body, attrs, values


def _provisions(command):
    for line in re.split(r'[\n;]|&&', hcl.unquote(command).replace('\\\n', ' ').replace('\\"', '"')):
        try:
            words = shlex.split(line, comments=True)
        except ValueError:
            continue
        if not words or Path(words[0]).name != 'minikube' or 'start' not in words:
            continue
        options = {}
        for index, word in enumerate(words):
            key, equals, value = word.partition('=')
            if key in ('--cni', '--addons'):
                options[key] = value if equals else next(iter(words[index + 1:]), '')
        if options.get('--cni') == 'calico' and set(ADDONS) <= set(options.get('--addons', '').split(',')):
            return True
    return False


def structure(output_dir):
    files, candidates, variables = set(), [], []
    required = outputs = resources = False
    for kind, labels, body, attrs, values in _active(output_dir, files):
        if kind == 'terraform':
            required |= any(_attrs(block) for _, _, block in _nested(body, 'required_providers', 0))
        if kind == 'variable':
            variables.append(bool(attrs.get('description', '').strip()))
        outputs |= kind == 'output'
        resources |= kind in ('resource', 'data', 'module')
        if kind != 'resource' or not labels:
            continue
        if labels[0] == 'minikube_cluster':
            addons = re.findall(r'"([\w-]+)"', attrs.get('addons', ''))
            valid = attrs.get('cni') == 'calico' and set(ADDONS) <= set(addons)
        elif labels[0] in ('null_resource', 'terraform_data'):
            valid = any(names and names[0] == 'local-exec' and _attrs(block).get('when') != 'destroy'
                        and _provisions(_resolve(_attrs(block).get('command', ''), values))
                        for _, names, block in _nested(body, 'provisioner', 1))
        else:
            continue
        candidates.append({'resource': '.'.join(labels), 'calico_and_addons': valid})
    checks = {'required_providers': required, 'variable_descriptions': all(variables) and bool(variables or resources),
              'output_blocks': outputs, 'minikube_config': any(item['calico_and_addons'] for item in candidates)}
    return checks, {'files': sorted(files), 'variables': len(variables), 'minikube_candidates': candidates}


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
