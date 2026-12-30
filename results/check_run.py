"""Compare downloaded Orbit archives with the public index, without writing their contents to disk."""

import argparse
import csv
import hashlib
import json
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOKENS = ("input_tokens", "cache_read_tokens", "output_tokens")


def index(name, key):
    with (HERE / name).open(encoding="utf-8", newline="") as stream:
        return {row[key]: row for row in csv.DictReader(stream)}


def measure(archive):
    facts = {key: 0 for key in (*TOKENS, "turns")}
    limits = set()
    replay = {}
    snapshots = {}
    for item in archive:
        name = item.name.removeprefix("./")
        if not item.isfile():
            continue
        if name in ("artifacts/snapshot.json", "regrade/artifacts/snapshot.json"):
            snapshots[name] = archive.extractfile(item).read()
        elif name in (
            "regrade/manifest.json",
            "regrade/result.json",
            "regrade/verification.json",
            "regrade/lock.json",
        ):
            replay[name.split("/")[-1]] = json.load(archive.extractfile(item))
        elif name == "trace.transport.jsonl":
            for line in archive.extractfile(item):
                call = json.loads(line)
                if call.get("kind") != "call" or call.get("purpose") == "judge":
                    continue
                facts["turns"] += call.get("disposition") == "forwarded"
                for key in TOKENS:
                    facts[key] += max(0, call.get(key) or 0)
        elif name == "lock.json":
            lock = json.load(archive.extractfile(item))
            agent = lock["agent"]
            effort = {
                "claude-code": "effort",
                "antigravity-cli": "effort",
                "kimi-code": "thinking_effort",
            }.get(agent["harness"], "reasoning_effort")
            facts.update(
                effort=agent["settings"][effort],
                model=lock["agent"]["model"],
                harness=lock["agent"]["harness"],
                harness_version=lock["agent"]["version"],
                digest=lock["task"]["content_digest"],
            )
            timeout = lock.get("timeouts", {}).get("agent")
            if timeout is not None:
                limits.add(timeout)
        elif name == "progress.json":
            limit = json.load(archive.extractfile(item)).get("agent_sec")
            if limit is not None:
                limits.add(limit)
        elif name == "result.json":
            result = json.load(archive.extractfile(item))
            seconds = sum(segment["agent_sec"] for segment in result["segments"])
            facts.update(
                status=result["status"],
                reward=result["rewards"]["reward"],
                agent_seconds=round(seconds, 6),
            )
        elif name == "verification.json":
            facts["verified"] = json.load(archive.extractfile(item))["reward"]
    if len(limits) > 1:
        raise ValueError("Agent time limits disagree in the archive")
    if limits:
        facts["agent_timeout_sec"] = limits.pop()
    if replay:
        manifest = replay["manifest.json"]
        grader = replay["lock.json"]
        outputs = {
            name: {
                entry["source"]: entry["content_identity"]
                for entry in json.loads(raw)["entries"]
                if entry["kind"] == "file"
            }
            for name, raw in snapshots.items()
        }
        files = outputs.get("artifacts/snapshot.json")
        if not files or files != outputs.get("regrade/artifacts/snapshot.json"):
            raise ValueError("Regraded output differs from the original submission")
        if (
            grader["agent"]["harness"] != "oracle"
            or replay["result.json"]["status"] != "completed"
            or grader["task"]["name"] != lock["task"]["name"]
            or grader["task"]["content_digest"] != manifest["replay_digest"]
            or facts["digest"] != manifest["original_digest"]
            or facts["reward"] != facts["verified"]
        ):
            raise ValueError("The original episode and its regrade disagree")
        facts.update(
            digest=manifest["task_digest"],
            release_digest=manifest["release_digest"],
            reward=replay["result.json"]["rewards"]["reward"],
            verified=replay["verification.json"]["reward"],
        )
    return facts


def check(path, runs, tasks):
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest not in runs:
            raise ValueError(f"{path} is not an archive in this snapshot")
        row = runs[digest]
        stream.seek(0)
        with tarfile.open(fileobj=stream, mode="r:gz") as archive:
            actual = measure(archive)
    task = tasks[row["task"]]
    expected = {
        key: row[key] for key in ("model", "harness", "harness_version", "status")
    }
    expected.update({key: int(row[key]) for key in (*TOKENS, "turns")})
    # An interrupted image request has a raw grade but no leaderboard score.
    reward = 0.0 if row["note"] == "image_size_limit" else float(row["reward"])
    expected.update(
        reward=reward,
        verified=reward,
        agent_seconds=float(row["agent_seconds"]),
    )
    if "release_digest" in actual:
        expected["release_digest"] = task["release_digest"]
        expected["digest"] = task["digest"]
    elif actual.get("digest") not in {task["digest"], task["release_digest"]}:
        raise ValueError(f"{path} does not match the evaluated or published task")
    expected["agent_timeout_sec"] = int(task["agent_timeout_sec"])
    expected["effort"] = row["effort"]
    for key, value in expected.items():
        if actual.get(key) != value:
            raise ValueError(
                f"{path} has {key}={actual.get(key)!r}, expected {value!r}"
            )
    return row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path, nargs="+")
    runs = index("runs.csv", "sha256")
    tasks = index("tasks.csv", "task")
    for path in parser.parse_args().archives:
        row = check(path, runs, tasks)
        print(
            row["task"],
            row["harness"],
            row["harness_version"],
            row["model"],
            row["reward"] or "unscored",
            "verified",
        )
