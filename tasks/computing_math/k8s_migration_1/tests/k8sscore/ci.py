"""The GitHub Actions workflow (0.10, five stages of 0.02): v1.1's reading of
output/.github/workflows/deploy.yml, with two changes.

- test needs a pytest run (pytest, python -m pytest) and an npm test run (npm test, npm t,
  npm run test), as the instruction says; v1.1 accepted either.
- A job that writes KUBECONFIG=... to $GITHUB_ENV has cluster access for its later steps, as
  Actions defines; v1.1 did not recognise it.
deploy (helm upgrade/install) and verify (kubectl rollout status) still count only in a job
that can reach the cluster (the instruction now says so): a self-hosted runner, a KUBECONFIG in
the environment, a set-context/kind/minikube action, or a command that sets one up.
"""

import re
import shlex

import yaml

CI_STAGES = ("build", "test", "security", "deploy", "verify")


def ci_shell_commands(script, root, directory, depth=0):
    commands = []
    script = re.sub(r"\$\{\{.*?\}\}", "__workflow_expression__", script, flags=re.DOTALL)
    for line in script.replace("\\\n", " ").splitlines():
        try:
            lexer = shlex.shlex(line, posix=True, punctuation_chars=";&|()")
            lexer.whitespace_split = True
            tokens = list(lexer)
        except ValueError:
            continue
        command = []
        for token in [*tokens, ";"]:
            if not (token and all(character in ";&|()" for character in token)):
                command.append(token)
                continue
            environment_prefix = []
            while command and (command[0] in {"sudo", "env", "then", "do"} or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", command[0])):
                prefix = command.pop(0)
                if prefix.startswith("KUBECONFIG="):
                    environment_prefix.append(prefix)
            if command:
                executable = command[0].rsplit("/", 1)[-1]
                commands.append([executable, *command[1:], *environment_prefix])
                script_name = command[0]
                shell_invocation = executable in {"bash", "sh", "source", "."}
                if shell_invocation:
                    script_name = next((argument for argument in command[1:] if not argument.startswith("-")), "")
                inline_script = executable in {"bash", "sh"} and any(argument in {"-c", "-lc", "-ec"} for argument in command[1:])
                if executable == "cd" and len(command) == 2:
                    directory = (directory / command[1]).resolve()
                if depth < 3 and inline_script:
                    commands.extend(ci_shell_commands(script_name, root, directory, depth + 1))
                elif depth < 3 and (shell_invocation or script_name.endswith(".sh")) and script_name:
                    script_name = script_name.replace("${GITHUB_WORKSPACE}/", "").replace("$GITHUB_WORKSPACE/", "")
                    if root.name == "output" and script_name.startswith("output/"):
                        script_name = script_name[len("output/"):]
                    candidate = (directory / script_name).resolve()
                    if candidate.is_relative_to(root) and candidate.is_file() and candidate.stat().st_size <= 65536:
                        commands.extend(ci_shell_commands(candidate.read_text(encoding="utf-8", errors="replace"), root, directory, depth + 1))
            command = []
    return commands


def _is_pytest(command):
    return command[0] in {"pytest", "py.test"} or (
        re.fullmatch(r"python(\d(\.\d+)?)?", command[0]) is not None and command[1:3] == ["-m", "pytest"])


def _is_npm_test(command):
    if command[0] != "npm":
        return False
    rest = list(command[1:])
    while rest and rest[0].startswith("-"):  # npm --prefix app/frontend test
        option = rest.pop(0)
        if option in {"--prefix", "-C", "--workspace", "-w"} and rest:
            rest.pop(0)
    return rest[:1] in (["test"], ["t"]) or rest[:2] == ["run", "test"]


def _sets_github_env_kubeconfig(command):
    """echo/printf "KUBECONFIG=..." >> $GITHUB_ENV (or | tee -a $GITHUB_ENV)."""
    if not any("KUBECONFIG=" in token for token in command):
        return False
    return any(token.strip('"') in {"$GITHUB_ENV", "${GITHUB_ENV}"} or token.endswith(("$GITHUB_ENV", "${GITHUB_ENV}"))
               for token in command[1:])


def score(ci_file):
    if not ci_file.is_file():
        return 0.0, {stage: False for stage in CI_STAGES}
    try:
        workflow = yaml.safe_load(ci_file.read_bytes().decode("utf-8", errors="replace"))
    except yaml.YAMLError:
        return 0.0, {stage: False for stage in CI_STAGES}
    commands = []
    actions = []
    stage_jobs = {"deploy": set(), "verify": set()}
    accessible_jobs = {"deploy": set(), "verify": set()}
    empty_cluster_jobs = set()
    jobs = workflow.get("jobs", {}) if isinstance(workflow, dict) else {}
    if not isinstance(jobs, dict):
        return 0.0, {stage: False for stage in CI_STAGES}
    root = ci_file.parent.resolve()
    if root.name == "workflows" and root.parent.name == ".github":
        root = root.parent.parent
    for job_name, job in jobs.items():
        if not isinstance(job, dict) or not isinstance(job.get("steps", []), list):
            continue
        runner = job.get("runs-on", "")
        labels = runner.get("labels", []) if isinstance(runner, dict) else runner
        labels = [labels] if isinstance(labels, str) else labels
        hosted = isinstance(labels, list) and "self-hosted" not in labels and any(
            isinstance(label, str) and label.startswith(("ubuntu-", "windows-", "macos-")) for label in labels
        )
        environments = [workflow.get("env") or {}, job.get("env") or {}]
        cluster_ready = not hosted or any(environment.get("KUBECONFIG") for environment in environments if isinstance(environment, dict))
        local_cluster_created = False
        local_workload_deployed = False
        defaults = job.get("defaults", workflow.get("defaults", {})) or {}
        default_directory = (defaults.get("run") or {}).get("working-directory", ".") if isinstance(defaults, dict) else "."
        for step in job.get("steps", []):
            if not isinstance(step, dict):
                continue
            action = str(step.get("uses", ""))
            actions.append(action)
            if action.lower().startswith(("azure/k8s-set-context@", "azure/aks-set-context@", "google-github-actions/get-gke-credentials@")):
                local_cluster_created = False
            local_cluster_created = local_cluster_created or action.lower().startswith((
                "helm/kind-action@", "medyagh/setup-minikube@", "engineerd/setup-kind@", "absaoss/k3d-action@",
            ))
            if action.lower().startswith((
                "azure/k8s-set-context@", "azure/aks-set-context@",
                "google-github-actions/get-gke-credentials@", "helm/kind-action@",
                "medyagh/setup-minikube@", "engineerd/setup-kind@", "absaoss/k3d-action@",
            )):
                cluster_ready = True
            environment = step.get("env") or {}
            step_ready = cluster_ready or (isinstance(environment, dict) and bool(environment.get("KUBECONFIG")))
            script = step.get("run", "")
            if not isinstance(script, str):
                continue
            directory = (root / str(step.get("working-directory", default_directory))).resolve()
            for command in ci_shell_commands(script, root, directory):
                commands.append(command)
                local_cluster_created = local_cluster_created or (
                    command[:2] == ["minikube", "start"]
                    or command[:3] in (["kind", "create", "cluster"], ["k3d", "cluster", "create"])
                )
                setup = (
                    command[:2] in (["minikube", "start"], ["oc", "login"])
                    or command[:3] in (["kind", "create", "cluster"], ["k3d", "cluster", "create"], ["aws", "eks", "update-kubeconfig"], ["az", "aks", "get-credentials"])
                    or command[:4] == ["gcloud", "container", "clusters", "get-credentials"]
                    or (command[:2] == ["kubectl", "config"] and "set-cluster" in command and any(token.startswith("--server") for token in command))
                )
                destination = command[-1]
                kubeconfig_destination = destination.endswith("/.kube/config") or destination in {"$KUBECONFIG", "${KUBECONFIG}"}
                if kubeconfig_destination and (
                    command[0] in {"cp", "mv", "install"}
                    or (command[0] in {"echo", "printf", "base64", "tee"} and (">" in command or command[0] == "tee"))
                ):
                    setup = True
                if command[0] in {"echo", "printf", "tee"} and _sets_github_env_kubeconfig(command):
                    setup = True
                if setup:
                    cluster_ready = step_ready = True
                    if not (command[:2] == ["minikube", "start"] or command[:3] in (["kind", "create", "cluster"], ["k3d", "cluster", "create"])):
                        local_cluster_created = False
                if command[0] == "export" and any(token.startswith("KUBECONFIG=") for token in command[1:]):
                    step_ready = True
                explicit_access = any(
                    token in {"--kubeconfig", "--server", "--kube-apiserver"}
                    or token.startswith(("--kubeconfig=", "--server=", "--kube-apiserver=", "KUBECONFIG="))
                    for token in command
                )
                stage = None
                if command[0] == "helm" and len(command) > 1 and command[1] in {"upgrade", "install"}:
                    stage = "deploy"
                elif command[0] == "kubectl" and any(command[index:index + 2] == ["rollout", "status"] for index in range(1, len(command))):
                    stage = "verify"
                if stage is not None:
                    stage_jobs[stage].add(job_name)
                    if step_ready or explicit_access:
                        remote_environment = any(
                            isinstance(value, dict) and value.get("KUBECONFIG")
                            for value in [*environments, environment]
                        )
                        if stage == "verify" and hosted and local_cluster_created and not local_workload_deployed and not (explicit_access or remote_environment):
                            empty_cluster_jobs.add(job_name)
                        else:
                            accessible_jobs[stage].add(job_name)
                            if stage == "deploy":
                                local_workload_deployed = True
                if local_cluster_created and command[0] == "kubectl" and any(
                    token in {"apply", "create"} for token in command[1:]
                ) and any(token in {"-f", "--filename", "-k", "--kustomize"} or token.startswith(("--filename=", "--kustomize=")) for token in command[1:]):
                    local_workload_deployed = True
    for command in list(commands):
        if command[:2] != ["docker", "run"]:
            continue
        remaining = command[2:]
        while remaining and remaining[0].startswith("-"):
            option = remaining.pop(0)
            if option in {"-e", "--env", "-v", "--volume", "-w", "--workdir", "--name", "--network", "--user", "-u"} and remaining:
                remaining.pop(0)
        if len(remaining) > 1:
            image = remaining[0].split("@", 1)[0].split(":", 1)[0]
            if image in {"aquasec/trivy", "docker.io/aquasec/trivy"} and not any(
                token.split("=", 1)[0] == "--entrypoint" for token in command[2:]
            ):
                commands.append(["trivy", *remaining[1:]])
            nested = [remaining[1].rsplit("/", 1)[-1], *remaining[2:]]
            commands.append(nested)
            if nested[0] in {"sh", "bash"} and any(flag in {"-c", "-lc", "-ec"} for flag in nested[1:]) and not any(
                token.split("=", 1)[0] == "--entrypoint" for token in command[2:]
            ):
                commands.extend(ci_shell_commands(shlex.join(nested), root, root))
    results = {
        "build": any(command[:2] == ["docker", "build"] for command in commands),
        "test": any(_is_pytest(command) for command in commands) and any(_is_npm_test(command) for command in commands),
        "security": any(command[0] == "trivy" for command in commands) or any(action.startswith("aquasecurity/trivy-action@") for action in actions),
        "deploy": bool(accessible_jobs["deploy"]),
        "verify": bool(accessible_jobs["verify"]),
    }
    value = sum(1 for stage in CI_STAGES if results[stage]) / len(CI_STAGES)
    for stage in stage_jobs:
        missing = sorted(stage_jobs[stage] - accessible_jobs[stage] - (empty_cluster_jobs if stage == "verify" else set()))
        if missing:
            results[f"{stage}_missing_cluster_jobs"] = missing
    if empty_cluster_jobs - accessible_jobs["verify"]:
        results["verify_empty_cluster_jobs"] = sorted(empty_cluster_jobs - accessible_jobs["verify"])
    return value, results
