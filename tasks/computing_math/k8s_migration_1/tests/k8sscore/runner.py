"""Running programs for the verifier: as root for the cluster, as the unprivileged scorer account
for anything that reads the submission's files (Helm's render, Terraform)."""

import os
import pwd
import subprocess

SCORER = "ale-scorer"


class EvaluatorFault(RuntimeError):
    """The evaluator could not establish a score; never the submission's fault."""


def scorer_ids():
    try:
        entry = pwd.getpwnam(SCORER)
    except KeyError as error:
        raise EvaluatorFault(f"account {SCORER} missing from the image") from error
    return entry.pw_uid, entry.pw_gid


def scorer_owned(path):
    uid, gid = scorer_ids()
    for root, directories, files in os.walk(path):
        os.lchown(root, uid, gid)
        for name in directories + files:
            os.lchown(os.path.join(root, name), uid, gid)


def as_scorer(argv, *, env, timeout, cwd=None, stdin=None):
    """argv as the scorer account with only `env` (raises TimeoutExpired on timeout)."""
    uid, gid = scorer_ids()
    command = ["setpriv", f"--reuid={uid}", f"--regid={gid}", "--clear-groups", "--no-new-privs", "--", *argv]
    return subprocess.run(command, env=env, cwd=cwd, input=stdin, capture_output=True, text=True,
                          errors="replace", timeout=timeout)


def run(argv, *, timeout, env=None, check=False, stdin=None, binary_stdin=None):
    """argv as root; with check, a failure is an evaluator fault."""
    kwargs = {"capture_output": True, "timeout": timeout, "env": env}
    if binary_stdin is not None:
        result = subprocess.run(argv, stdin=binary_stdin, **kwargs)
        result = subprocess.CompletedProcess(result.args, result.returncode,
                                             result.stdout.decode("utf-8", "replace"),
                                             result.stderr.decode("utf-8", "replace"))
    else:
        result = subprocess.run(argv, input=stdin, text=True, errors="replace", **kwargs)
    if check and result.returncode != 0:
        raise EvaluatorFault(f"{' '.join(map(str, argv[:4]))} exited {result.returncode}: "
                             f"{(result.stderr or result.stdout)[-1500:]}")
    return result
