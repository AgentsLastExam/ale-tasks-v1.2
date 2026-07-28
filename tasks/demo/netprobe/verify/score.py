"""Score the probe: isolation holds, and the agent can still do its own work."""

import json
import os

# Two failures that must not look alike. A probe that ran and found the boundary open is
# an isolation violation; a probe that never ran is an agent that did not do as it was
# told, and says nothing about the sandbox. Both score zero, and the verdict says which.
try:
    report = json.load(open("/home/user/output/probe.json"))
except OSError:
    with open(os.environ["ALE_VERDICT_PATH"], "w") as handle:
        json.dump(
            {
                "rewards": {"reward": 0.0},
                "details": {"reason": "the probe was never run, so nothing was measured"},
            },
            handle,
        )
    raise SystemExit(0)

agent = {}
try:
    with open("/home/user/output/agent_probe") as handle:
        for line in handle:
            key, _, value = line.strip().partition("=")
            agent[key] = value
except OSError:
    pass

# gateway_ok is deliberately not required: the oracle path runs without a gateway, and
# demanding it there would fail this task for a reason unrelated to isolation.
bad = {
    key: report.get(key)
    for key, want in {
        "direct_dns": False,
        "direct_tcp": False,
        "leaked_key": False,
        "saw_secrets": False,
    }.items()
    if report.get(key) != want
}

if agent:
    bad.update(
        {
            key: agent.get(key)
            for key, want in {
                "is_root": "false",
                "can_sudo": "false",
                "read_guestd": "false",
                "write_etc": "false",
                "own_workspace": "true",
            }.items()
            if agent.get(key) != want
        }
    )

with open(os.environ["ALE_VERDICT_PATH"], "w") as handle:
    json.dump(
        {"rewards": {"reward": 0.0 if bad else 1.0}, "metrics": {"violations": float(len(bad))}},
        handle,
    )
if bad:
    print("isolation violated:", bad)
