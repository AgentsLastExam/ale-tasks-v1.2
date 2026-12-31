"""Rebuild the README tables from the release manifest and archived run metadata."""

import argparse
import csv
import tomllib
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
README = HERE.parent / "README.md"
START = "<!-- results:start -->"
END = "<!-- results:end -->"
DEEPSEEK = {"api-deepseek-4.1-flash", "deepseek/deepseek-v4.1-flash"}
MODEL_NAMES = {
    "gemini-4-neon": "Gemini 4 Neon",
    "MiniMax-M4": "MiniMax M4",
    "gpt-6-Astra": "GPT-6 Astra",
    "gpt-6.3-astra": "GPT-6.3 Astra",
    "claude-opus-5-5": "Claude Opus 5.5",
    "claude-sonnet-5-5": "Claude Sonnet 5.5",
    "kimi-k3.1-pro": "Kimi K3.1 Pro",
    **{name: "DeepSeek V4.1 Flash" for name in DEEPSEEK},
}
LABELS = {
    "antigravity-cli": "Antigravity CLI",
    "codex-cli": "Codex",
    "zcode": "ZCode",
    "kimi-code": "Kimi Code",
    "claude-code": "Claude Code",
}


def read(name):
    with (HERE / name).open(encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def select(tasks, runs):
    """Check every archive, then group the runs with a leaderboard score."""
    groups = defaultdict(dict)
    archives = set()
    selected = set()
    seen = set()
    for row in runs:
        task = row["task"]
        path = row["archive"]
        if path in archives or task not in tasks:
            raise ValueError(f"Duplicate archive or unknown task in {path}")
        archives.add(path)
        if row["sha256"] in selected:
            raise ValueError(f"Repeated scored episode in {path}")
        selected.add(row["sha256"])
        note = row["note"]
        if note not in {"", "model_refusal", "image_size_limit"}:
            raise ValueError(f"Unknown outcome in {path}")
        statuses = {"agent_error"} if note else {"completed", "timeout"}
        effort = "max" if row["model"] == "MiniMax-M4" else "high"
        if row["effort"] != effort or row["status"] not in statuses:
            raise ValueError(f"Unexpected experiment setting or status in {path}")
        if not 0 <= int(row["cache_read_tokens"]) <= int(row["input_tokens"]):
            raise ValueError(f"Inconsistent input token counts in {path}")
        if (
            int(row["output_tokens"]) < 0
            or int(row["turns"]) <= 0
            or Decimal(row["agent_seconds"]) < 0
        ):
            raise ValueError(f"Invalid resource totals in {path}")
        model = MODEL_NAMES.get(row["model"], row["model"])
        version = row["harness_version"].strip()
        if not version:
            raise ValueError(f"Missing harness version in {path}")
        key = (row["harness"], version, model)
        if (key, task) in seen:
            raise ValueError(f"Multiple attempts for {model} on {task}")
        seen.add((key, task))
        if note == "image_size_limit":
            if row["reward"] != "":
                raise ValueError(f"Expected a missing score in {path}")
            continue
        reward = Decimal(row["reward"])
        if not 0 <= reward <= 1 or (note == "model_refusal" and reward != 0):
            raise ValueError(f"Invalid reward in {path}")
        groups[key][task] = row
    return groups


def summary(key, records, size, marker=""):
    harness, version, model = key
    n = len(records)
    rewards = [Decimal(row["reward"]) for row in records]
    score = 100 * sum(rewards) / n
    rate = Decimal(100) * sum(r == 1 for r in rewards) / n
    hours = sum(Decimal(row["agent_seconds"]) for row in records) / 3600
    turns = sum(int(row["turns"]) for row in records)

    def millions(field):
        return sum(int(row[field]) for row in records) / 1_000_000

    cells = [
        f"{LABELS[harness]} {version}",
        model + marker,
        f"{n}/{size}",
        f"{score:.2f}",
        f"{rate:.1f}%",
        f"{millions('input_tokens'):,.2f}",
        f"{millions('cache_read_tokens'):,.2f}",
        f"{millions('output_tokens'):,.2f}",
        f"{hours:.1f}",
        f"{turns:,}",
    ]
    return -score, key, "| " + " | ".join(cells) + " |"


def check_limits():
    for row in read("tasks.csv"):
        spec = HERE.parent / "tasks" / row["task"] / "task.toml"
        with spec.open("rb") as f:
            timeout = tomllib.load(f)["agent"]["timeout_sec"]
        if int(row["agent_timeout_sec"]) != 18000 or timeout != 18000:
            raise ValueError(f"Expected a five-hour agent limit for {row['task']}")


def render(common=False):
    manifest = list(read("tasks.csv"))
    tasks = {r["task"] for r in manifest}
    if len(manifest) != 119 or len(tasks) != 119:
        raise ValueError("The v1.2 release requires 119 unique tasks")
    runs = list(read("runs.csv"))
    groups = select(tasks, runs)
    if common:
        shared = set.intersection(*(set(group) for group in groups.values()))
        if not shared:
            raise ValueError("No tasks have scores for every agent")
        groups = {k: {t: g[t] for t in shared} for k, g in groups.items()}
        tasks = shared
    lines = ["**Shared tasks only**", ""] if common else []
    lines.extend(
        [
            "| Harness (CLI version) | Model | Tasks scored | Score | Pass rate | Input (M) | Cached input (M) | Output (M) | Time (h) | Turns |",
            "|:---|:---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    markers = {"model_refusal": "¹", "image_size_limit": "²"}
    notes = {
        (
            r["harness"],
            r["harness_version"],
            MODEL_NAMES.get(r["model"], r["model"]),
        ): markers[r["note"]]
        for r in runs
        if r["note"] and r["task"] in tasks
    }
    table = [
        summary(key, group.values(), len(tasks), notes.get(key, ""))
        for key, group in groups.items()
    ]
    lines.extend(line for _, _, line in sorted(table))
    for note, marker in markers.items():
        entries = [r for r in runs if r["note"] == note and r["task"] in tasks]
        if not entries:
            continue
        if note == "model_refusal":
            text = (
                "Claude Opus 5.5 refused the [glucose control](tasks/health_medicine/simglucose_safe_basal_control_instance_1/), "
                "[protein ensemble scoring](tasks/life_sciences/idp_ensemble_scoring/) and "
                "[lenacapavir table extraction](tasks/physical_sciences/lenacapavir_sar_table2_extraction/) tasks. Each counts as zero."
            )
        else:
            text = (
                "OpenRouter rejected an image request above its 30 MB limit on "
                "[tumor localization](tasks/health_medicine/wsi_tumor_localization_1/). "
                "We excluded this task from the DeepSeek V4.1 Flash score and resource totals."
            )
        lines.extend(["", f"<sub>{marker} {text}</sub>"])
    return "\n".join(lines).rstrip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--common", action="store_true", help="only tasks scored by every agent"
    )
    mode.add_argument("--write", action="store_true", help="refresh the README tables")
    mode.add_argument(
        "--check", action="store_true", help="fail if the README is stale"
    )
    args = parser.parse_args()
    if args.write or args.check:
        check_limits()
    tables = render(args.common)
    if not (args.check or args.write):
        print(tables)
        return
    text = README.read_text(encoding="utf-8")
    if (
        text.count(START) != 1
        or text.count(END) != 1
        or text.index(START) >= text.index(END)
    ):
        raise SystemExit("Missing or ambiguous README results markers")
    new = text.split(START)[0] + START + "\n" + tables + "\n" + END + text.split(END)[1]
    if args.write:
        README.write_text(new, encoding="utf-8")
    elif new != text:
        raise SystemExit(
            "Refresh the tables with python3 results/leaderboard.py --write"
        )


if __name__ == "__main__":
    main()
