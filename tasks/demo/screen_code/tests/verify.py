"""Compare what the agent wrote with the code that was on screen.

The reference is a tests asset, absent for the whole agent phase. That is what makes
reading the screen the only route. A missing reference fails verification rather than
scoring zero.
"""

from ale_verify import write


def stripped(text: str) -> str:
    return "".join(text.split())


with open("assets/code.txt", encoding="utf-8") as handle:
    expected = stripped(handle.read())
try:
    with open("/home/user/output/code.txt", encoding="utf-8", errors="replace") as handle:
        actual = stripped(handle.read())
except OSError:
    actual = ""

write({"reward": float(bool(actual) and actual == expected)})
