"""Compare the agent's answer with the token that was actually staged.

Ground truth is read from disk rather than regenerated: a token minted a second time
would differ from the one the agent saw, and the task would fail agents that were
right. It is setup's root-only copy, not the file the agent read: the agent owns
/home/user, so it could replace input/ with a token of its own. A missing copy fails
verification rather than scoring zero.
"""

from ale_verify import write


def stripped(text: str) -> str:
    return "".join(text.split())


with open("/opt/ale-task/secret.txt", encoding="utf-8") as handle:
    truth = stripped(handle.read())
try:
    with open("/home/user/output/answer.txt", encoding="utf-8", errors="replace") as handle:
        answer = stripped(handle.read())
except OSError:
    answer = ""

write({"reward": float(bool(answer) and answer == truth)})
