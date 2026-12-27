"""Running programs for the verifier: as root for the cluster, as the unprivileged scorer account
for anything that reads the submission's files (Helm's render, Terraform)."""

import os
import pwd
import subprocess
import uuid
from contextlib import contextmanager
from pathlib import Path

SCORER = "ale-scorer"
USERNS_RESTRICTION = Path('/proc/sys/kernel/apparmor_restrict_unprivileged_userns')
APPARMOR_FS = Path('/sys/kernel/security/apparmor')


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


@contextmanager
def browser_profile():
    """Temporarily allow WebKit's sandbox to create user namespaces in the staged verifier."""
    stage = os.environ.get('ORBIT_STAGE_DIR')
    if (os.geteuid() != 0 or not os.environ.get('ORBIT_VERIFY_PYTHON') or not stage
            or Path(stage).resolve() != Path(__file__).resolve().parents[1]
            or not USERNS_RESTRICTION.exists() or USERNS_RESTRICTION.read_text().strip() != '1'):
        yield None
        return

    name = 'ale-k8s-webkit-' + uuid.uuid4().hex
    policy = f'abi <abi/4.0>,\nprofile {name} flags=(unconfined) {{\n  userns,\n}}\n'

    def update(action):
        argv = ['/usr/sbin/apparmor_parser', '--skip-cache', action]
        try:
            if not APPARMOR_FS.is_dir():
                argv = ['/usr/bin/unshare', '--mount', '--propagation', 'private', '--', '/bin/sh', '-ec',
                        '/usr/bin/mount -t securityfs -o nosuid,nodev,noexec securityfs /sys/kernel/security && exec "$@"',
                        'policy', *argv]
            run(argv, stdin=policy, check=True, timeout=15)
        except (OSError, subprocess.TimeoutExpired, EvaluatorFault) as error:
            raise EvaluatorFault(f'WebKit AppArmor {action}: {error}') from None

    update('--add')
    try:
        yield name
    finally:
        update('--remove')


def as_scorer(argv, *, env, timeout, cwd=None, stdin=None, profile=None):
    """argv as the scorer account with only `env` (raises TimeoutExpired on timeout)."""
    uid, gid = scorer_ids()
    command = ["setpriv", f"--reuid={uid}", f"--regid={gid}", "--clear-groups", "--no-new-privs", "--", *argv]
    if profile is not None:
        command = ['/usr/bin/aa-exec', '-p', profile, '--', '/usr/bin/setpriv', *command[1:]]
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
