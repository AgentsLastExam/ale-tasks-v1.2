"""Check K8s setup with staged software and no VM software tree."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

TASK = Path(__file__).resolve().parents[3] / "tasks/computing_math/k8s_migration_1"
WRAPPERS = ("docker", "kubectl", "helm", "minikube", "terraform", "trivy")
REWRITTEN = {"kubectl", "helm", "minikube", "trivy"}
OLD_ROOT = "/media/user/data/agenthle/software_development/k8s_migration_1/base"
INPUTS = (
    "README.md", "requirements.md", "app/backend/Dockerfile", "app/backend/requirements.txt",
    "app/backend/tests/test_app.py", "app/db/init.sql", "app/frontend/Dockerfile",
    "app/frontend/nginx.conf", "app/frontend/src/index.js", "app/frontend/src/App.test.js",
    "app/frontend/src/App.js", "app/frontend/public/index.html",
)
VERIFIED_SOFTWARE = {
    "README.txt": "6975a24a7a9d9e86b46fa463258f22f7138e36269d9fa80c15bd80c36af911db",
    "docker": "50de8b2b477a2b012fc78ee96f4e56ad78e4ed6472e35029c2c8c00b676cf9ef",
    "helm": "1dbd2892825496592aff5d8fd73a5f976a35169ae525b406614e7649e10f159d",
    "kubectl": "6ab00d3d59b6cee19788e3ebcf4890f2ffc1e20e422f61de3647e88178260996",
    "minikube": "89b6d6b270763641c8957abfa242eb7614921f514f40131a63df4fce2bd889ef",
    "terraform": "099e0518d8d1254c42e8c35ce72e2ee17f065587d6280d214ec1b91bf6057b1d",
    "trivy": "16444cc833f54a1ecd7afe84df8df7d6fc2fc0cb45936ff3e2dbcfb32050e27b",
}


class K8sSetupTest(unittest.TestCase):
    def test_stages_software_and_keeps_vm_only_inputs(self):
        with tempfile.TemporaryDirectory(prefix="ale-k8s-software-test-") as temp:
            tmp = Path(temp)
            stage, source, target, bins = (tmp / name for name in ("stage", "fake-vm", "target", "bin"))
            source_input = source / "input"
            stage_input = stage / "assets/original_input"
            stage_software = stage / "assets/original_software"
            stage_software.mkdir(parents=True, mode=0o700)
            for name in INPUTS:
                for root, marker in ((source_input, b"vm input"), (stage_input, b"staged input")):
                    file = root / name
                    file.parent.mkdir(parents=True, exist_ok=True)
                    file.write_bytes(marker)
            untouched = ("app/frontend/package.json", "app/frontend/package-lock.json",
                         "app/docker-compose.yml", "app/backend/app.py")
            for name in untouched:
                file = source_input / name
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(b"fake VM-only input")

            original = {}
            asset_path = os.environ.get("ALE_K8S_TEST_SOFTWARE_DIR")
            for name in ("README.txt", *WRAPPERS):
                original[name] = f"fake software {name}: {OLD_ROOT}/item\n".encode()
                if asset_path:
                    original[name] = (Path(asset_path) / name).read_bytes()
                    self.assertEqual(hashlib.sha256(original[name]).hexdigest(), VERIFIED_SOFTWARE[name])
                file = stage_software / name
                file.write_bytes(original[name])
                file.chmod(0o600)
            bins.mkdir()
            install = bins / "install"
            install.write_text('#!/bin/sh\nif [ "$1" = -d ]; then shift; shift; shift; shift; shift; exec /usr/bin/install -d "$@"; fi\nexec /usr/bin/install "$@"\n')
            install.chmod(0o755)
            chown = bins / "chown"
            chown.write_text("#!/bin/sh\nexit 0\n")
            chown.chmod(0o755)

            script = (TASK / "setup/run.sh").read_text()
            replacements = (
                ("source_root=/media/user/data/agenthle/computing_math/k8s_migration_1/base", f"source_root={source}"),
                ("root=/home/user/k8s_migration_1/base", f"root={target}"),
            )
            for before, after in replacements:
                self.assertEqual(script.count(before), 1)
                script = script.replace(before, after)
            script_path = tmp / "run.sh"
            script_path.write_text(script)
            env = dict(os.environ, ALE_STAGE_DIR=str(stage), PATH=f"{bins}:/usr/bin:/bin")
            subprocess.run(["bash", str(script_path)], env=env, check=True, timeout=30)

            self.assertFalse((source / "software").exists())
            software = target / "software"
            self.assertEqual({p.name for p in software.iterdir()}, {"README.txt", *WRAPPERS})
            self.assertEqual(software.stat().st_mode & 0o777, 0o755)
            for name in ("README.txt", *WRAPPERS):
                expected = original[name]
                if name in REWRITTEN:
                    expected = expected.replace(OLD_ROOT.encode(), str(target).encode())
                self.assertEqual((software / name).read_bytes(), expected, name)
                self.assertEqual((software / name).stat().st_mode & 0o777,
                                 0o644 if name == "README.txt" else 0o755, name)
                self.assertEqual((stage_software / name).read_bytes(), original[name])
            for name in INPUTS:
                self.assertEqual((target / "input" / name).read_bytes(), b"staged input")
            for name in untouched:
                self.assertEqual((target / "input" / name).read_bytes(), b"fake VM-only input")
            self.assertTrue((target / "output").is_dir())
            self.assertTrue((target / "eval_data/_runtime_state").is_dir())


if __name__ == "__main__":
    unittest.main()
