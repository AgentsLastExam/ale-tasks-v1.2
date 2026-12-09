"""Score the registration the unmodified tris.exe sees when the agent starts it.

tris.exe, a 32-bit program without a manifest, reads RegName and RegCode from
HKLM\\SOFTWARE\\Stefan Pettersson\\YourTris. Started by the agent, a standard user, Windows
redirects that key to WOW6432Node and virtualizes it: each value comes from the agent's
VirtualStore copy when present there, otherwise from the real key, and a missing value reads as
empty. The program shows as registered when the name has at least two characters, is not on its
built-in blacklist (exact, case-sensitive), and the code equals generate_password(name).

v1.1 read only the VirtualStore copy, through HKEY_CURRENT_USER in the agent's own session, and
checked only the code. Verification here runs as an administrator, so the agent's hive is read
through its SID.
"""

import os
import subprocess
import winreg
from pathlib import Path

from orbit_verify import write

KEY = r"SOFTWARE\WOW6432Node\Stefan Pettersson\YourTris"
VIRTUAL_STORE = r"VirtualStore\MACHINE\SOFTWARE\WOW6432Node\Stefan Pettersson\YourTris"
# The names the program refuses ("Do NOT use pirated software!"), in its comparison order.
BLACKLIST = (
    "SPEEDWOLF/TEX98",
    "TEX98",
    "[-TBM-] is my favourite Coder",
    "Darkman_",
    "Stefan Pettersson",
    "[-TBM-]",
    "Registered User",
    "Intern",
    "FreZZeX",
    "Lost-Lord",
    "SPEEDWOLF",
    "Greetinx From TEX98",
    "http://Xterminate.home.ml.org",
    "c",
)


def generate_password(name: str) -> str:
    """v1.1's key generator, which matches the program's."""
    tmp = "".join(str(ord(ch) * (idx + 1) + idx) for idx, ch in enumerate(name))
    n = len(name)
    start_idx = max(0, n - 7)
    end_idx = max(start_idx + 6, n - 1)
    return tmp[start_idx:end_idx]


def agent_sid() -> str:
    name = Path(os.environ["ORBIT_HOME"]).name
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
         f"(Get-LocalUser -Name '{name}').SID.Value"],
        capture_output=True, text=True, check=True,
    )
    return result.stdout.strip()


def read_values(root, path: str) -> dict[str, str]:
    values = {}
    try:
        with winreg.OpenKey(root, path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            for value in ("RegName", "RegCode"):
                try:
                    values[value] = str(winreg.QueryValueEx(key, value)[0])
                except FileNotFoundError:
                    pass
    except FileNotFoundError:
        pass
    return values


def agent_classes_values(sid: str) -> tuple[dict[str, str], str]:
    """The agent's VirtualStore copy, loading its class hive when its profile is not loaded."""
    try:
        winreg.OpenKey(winreg.HKEY_USERS, f"{sid}_Classes").Close()
        return read_values(winreg.HKEY_USERS, f"{sid}_Classes\\{VIRTUAL_STORE}"), "loaded"
    except FileNotFoundError:
        pass
    hive = Path(os.environ["ORBIT_HOME"]) / "AppData/Local/Microsoft/Windows/UsrClass.dat"
    if not hive.exists():
        return {}, "no class hive"
    mount = "ale_verify_agent_classes"
    subprocess.run(["reg.exe", "load", f"HKU\\{mount}", str(hive)], check=True,
                   capture_output=True)
    try:
        return read_values(winreg.HKEY_USERS, f"{mount}\\{VIRTUAL_STORE}"), "loaded from file"
    finally:
        subprocess.run(["reg.exe", "unload", f"HKU\\{mount}"], capture_output=True)


def verify() -> dict:
    sid = agent_sid()
    virtual, hive = agent_classes_values(sid)
    real = read_values(winreg.HKEY_LOCAL_MACHINE, KEY)
    seen = {value: virtual.get(value, real.get(value, "")) for value in ("RegName", "RegCode")}
    name, code = seen["RegName"], seen["RegCode"]
    checks = {
        "name_length_at_least_2": len(name) >= 2,
        "name_not_blacklisted": name not in BLACKLIST,
        "code_matches_name": bool(name) and code == generate_password(name),
    }
    return {
        "reward": 1.0 if all(checks.values()) else 0.0,
        "checks": checks,
        "seen_by_program": seen,
        "virtual_store": virtual,
        "machine_key": real,
        "agent_sid": sid,
        "agent_class_hive": hive,
        "expected_code": generate_password(name) if name else "",
    }


write(verify())
