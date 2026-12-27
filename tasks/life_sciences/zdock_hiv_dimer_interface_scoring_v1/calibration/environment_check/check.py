"""Environment check run by the oracle, as the agent, under no-network: it writes no deliverable.

Checks the one Python and its packages at their versions, the thread variables, the programs a
normal route calls on PATH, that nothing under the home directory but the framework's own
.cua-driver belongs to another account, that the inputs share one modification time and output/
starts empty, that no reference or scoring code is in the image, and that an outside address is
unreachable. Exits non-zero on the first failure, so the case fails.
"""

import getpass
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import Bio
import numpy
import pandas
import scipy

BASE = Path("/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base")
checks = []


def check(name, ok, detail=""):
    checks.append(name)
    print(f"{'ok  ' if ok else 'FAIL'} {name} {detail}".rstrip(), flush=True)
    if not ok:
        sys.exit(1)


check("agent account", getpass.getuser() == "user", getpass.getuser())
check("python", sys.version_info[:2] == (3, 12) and sys.executable.startswith(("/opt/python", "/usr/local/bin")), sys.version.split()[0])
check("versions", (Bio.__version__, numpy.__version__, scipy.__version__, pandas.__version__) == ("1.88", "2.5.4", "1.18.1", "3.1.1"),
      f"Biopython {Bio.__version__}, NumPy {numpy.__version__}, SciPy {scipy.__version__}, pandas {pandas.__version__}")
check("threads", all(os.environ.get(v) == "4" for v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS")))
for program in ("python", "python3", "pip", "tar", "gzip", "7z", "f2py", "time"):
    check(f"on PATH: {program}", shutil.which(program) is not None, shutil.which(program) or "")
check("python3 is the one Python", Path(shutil.which("python3")).resolve() == Path(sys.executable).resolve())
# The framework's Cua Driver keeps its state in /home/user/.cua-driver, created as root when the
# Sandbox starts; it is not part of the image (whose build checks the whole home directory).
foreign = subprocess.run(["find", "/home/user", "-path", "/home/user/.cua-driver", "-prune", "-o", "!", "-user", "user", "-print"],
                         capture_output=True, text=True).stdout.split()
check("home owned by the agent (the framework's .cua-driver aside)", not foreign, " ".join(foreign[:5]))
times = {p.lstat().st_mtime for p in [BASE, *BASE.rglob("*")] if p != BASE / "output"}
check("inputs share one mtime", len(times) == 1, str(times))
check("output/ empty", not any((BASE / "output").iterdir()))
leaks = subprocess.run(["find", "/", "-xdev", "(", "-iname", "*zdock_v4_reference*", "-o", "-iname", "reference.7z", "-o",
                        "-iname", "score_zdock*", "-o", "-iname", "*dockq*", ")"], capture_output=True, text=True).stdout.split()
check("no reference or scorer in the image", not leaks, " ".join(leaks[:5]))
try:
    socket.create_connection(("1.1.1.1", 443), timeout=5).close()
    reachable = True
except OSError:
    reachable = False
check("no network", not reachable)
print(f"{len(checks)} checks passed")
