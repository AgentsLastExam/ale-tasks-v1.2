"""Score the per-user registry state using the original v1.1 gate."""
import winreg
from ale_verify import CheckResult, Verification

REGISTRY_PATH = (
    r"Software\Classes\VirtualStore\MACHINE\SOFTWARE\WOW6432Node"
    r"\Stefan Pettersson\YourTris"
)


def generate_password(name: str) -> str:
    tmp = "".join(str(ord(ch) * (idx + 1) + idx) for idx, ch in enumerate(name))
    n = len(name)
    start_idx = max(0, n - 7)
    end_idx = max(start_idx + 6, n - 1)
    return tmp[start_idx:end_idx]


def registry_text(value) -> str:
    # PowerShell's [string] cast preserves numeric zero as "0".
    return '' if value is None else str(value)


def main():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGISTRY_PATH) as key:
            name = registry_text(winreg.QueryValueEx(key, "RegName")[0])
            code = registry_text(winreg.QueryValueEx(key, "RegCode")[0])
        score = float(bool(name) and code == generate_password(name))
    except Exception:
        score = 0.0
    verification = Verification()
    verification.check("v1_1_score", CheckResult(score))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
