"""Replay the candidate against a fresh copy using the v1.1 verifier."""

import json
import os
import shutil
import subprocess
import tempfile
import pwd
from pathlib import Path
from ale_verify import write

OUTPUT = Path("/home/user/ranking_node_feature_parity_recovery_instance_1/base/output")
INPUT = Path("/home/user/ranking_node_feature_parity_recovery_instance_1/base/input")


def _parse_json_stdout(raw: str) -> dict:
    text = (raw or '').strip()
    if not text:
        raise ValueError('verifier returned empty stdout')
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for line in reversed([line.strip() for line in text.splitlines() if line.strip()]):
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            continue
    raise ValueError(f'unable to parse verifier JSON from stdout: {text[:1000]}')


def main():
    result = {"score": 0.0, "error": "missing candidate or input directory"}
    if (OUTPUT / "safe_recover.py").is_file() and INPUT.is_dir():
        user = pwd.getpwnam("user")
        with tempfile.TemporaryDirectory(prefix="ranking-replay-") as directory:
            scratch = Path(directory)
            shutil.copytree(INPUT, scratch / "input")
            (scratch / "output").mkdir()
            shutil.copy2(OUTPUT / "safe_recover.py", scratch / "output" / "safe_recover.py")
            shutil.copy2("verify_safe_recover.py", scratch / "verify_safe_recover.py")
            for root, dirs, files in os.walk(scratch):
                os.chown(root, user.pw_uid, user.pw_gid)
                for name in dirs + files:
                    os.chown(Path(root) / name, user.pw_uid, user.pw_gid, follow_symlinks=False)
            completed = subprocess.run(
                [
                    "sudo",
                    "-n",
                    "-H",
                    "-u",
                    "user",
                    "--",
                    "env",
                    "PATH=/opt/cua-server/.venv/bin:/home/user/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
                    "python3",
                    "verify_safe_recover.py",
                    "--input-workspace",
                    "input/workspace_seed.tar.gz",
                    "--instruction-file",
                    "input/instruction.md",
                    "--runtime-env-dir",
                    "input/runtime_env",
                    "--reference-dir",
                    "input/unused_reference",
                    "--remote-output-dir",
                    "output",
                ],
                cwd=scratch,
                capture_output=True,
                text=True,
                timeout=480,
                check=False,
            )
        try:
            payload = _parse_json_stdout(completed.stdout + "\n" + completed.stderr)
        except ValueError:
            result = {
                "score": 0.0,
                "error": "invalid verifier response",
                "stdout_tail": completed.stdout[-2000:],
                "stderr_tail": completed.stderr[-2000:],
            }
        else:
            result = (
                payload
                if not completed.returncode
                else {
                    "score": 0.0,
                    "error": "verifier command failed",
                    "returncode": completed.returncode,
                    "stderr_tail": completed.stderr[-2000:],
                }
            )
    verification = {}
    verification["v1_1_score"] = {"score": float(result.get("score", 0.0)), "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
