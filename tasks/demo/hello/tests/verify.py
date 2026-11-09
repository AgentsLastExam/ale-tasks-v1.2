"""Full marks for exactly the requested word, ignoring surrounding whitespace."""

from ale_verify import write

try:
    with open("/home/user/output/result.txt", encoding="utf-8", errors="replace") as handle:
        actual = "".join(handle.read().split())
except OSError:
    actual = ""

write({"reward": float(actual == "hello")})
