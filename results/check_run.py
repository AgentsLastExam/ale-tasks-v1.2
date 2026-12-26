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
    for item in archive:
        name = item.name.removeprefix("./")
        if not item.isfile():
            continue
        if name == "trace.transport.jsonl":
            for line in archive.extractfile(item):
                call = json.loads(line)
                if call.get("kind") != "call" or call.get("purpose") == "judge":
                    continue
                facts["turns"] += call.get("disposition") == "forwarded"
                for key in TOKENS:
                    facts[key] += max(0, call.get(key) or 0)
        elif name == "lock.json":
            lock = json.load(archive.extractfile(item))
            facts.update(
                model=lock["agent"]["model"],
                harness=lock["agent"]["harness"],
                digest=lock["task"]["content_digest"],
            )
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
    expected = {key: row[key] for key in ("model", "harness", "status")}
    expected.update({key: int(row[key]) for key in (*TOKENS, "turns")})
    expected.update(
        reward=float(row["reward"]),
        verified=float(row["reward"]),
        agent_seconds=float(row["agent_seconds"]),
    )
    if row["revision"] == task["revision"]:
        expected["digest"] = task["digest"]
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
        print(row["task"], row["model"], row["reward"], "verified")
