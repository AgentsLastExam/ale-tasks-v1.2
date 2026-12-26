"""Rebuild the README tables from the release manifest and archived run metadata."""

import argparse
import csv
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
README = HERE.parent / "README.md"
START = "<!-- results:start -->"
END = "<!-- results:end -->"
DEEPSEEK = {"api-deepseek-4.1-flash", "deepseek/deepseek-v4.1-flash"}
LABELS = {
    "codex-cli": "Codex",
    "zcode": "ZCode",
    "kimi-code": "Kimi Code",
    "claude-code": "Claude Code",
}


def read(name):
    with (HERE / name).open(encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def select(tasks, runs):
    """Exclude earlier builds and the extra copy attached to an Alpha revision."""
    groups = defaultdict(dict)
    archives = set()
    selected = set()
    for row in runs:
        task = row["task"]
        path = row["archive"]
        if path in archives or task not in tasks:
            raise ValueError(f"Duplicate archive or unknown task in {path}")
        archives.add(path)
        if row["origin"] != "beta" or row["revision"] != tasks[task]:
            continue
        if row["sha256"] in selected:
            raise ValueError(f"Repeated scored episode in {path}")
        selected.add(row["sha256"])
        if row["effort"] != "high" or row["status"] not in {"completed", "timeout"}:
            raise ValueError(f"Unexpected experiment setting or status in {path}")
        if not 0 <= Decimal(row["reward"]) <= 1:
            raise ValueError(f"Invalid reward in {path}")
        if not 0 <= int(row["cache_read_tokens"]) <= int(row["input_tokens"]):
            raise ValueError(f"Inconsistent input token counts in {path}")
        if (
            int(row["output_tokens"]) < 0
            or int(row["turns"]) <= 0
            or Decimal(row["agent_seconds"]) < 0
        ):
            raise ValueError(f"Invalid resource totals in {path}")
        model = row["model"]
        if model in DEEPSEEK:
            model = "DeepSeek V4.1 Flash"
        group = groups[(row["harness"], model)]
        if task in group:
            raise ValueError(f"Multiple scored attempts for {model} on {task}")
        group[task] = row
    return groups


def summary(key, records, size):
    harness, model = key
    n = len(records)
    rewards = [Decimal(row["reward"]) for row in records]
    score = 100 * sum(rewards) / n
    rate = Decimal(100) * sum(r > Decimal("0.999") for r in rewards) / n
    hours = sum(Decimal(row["agent_seconds"]) for row in records) / 3600
    turns = sum(int(row["turns"]) for row in records)

    def millions(field):
        return sum(int(row[field]) for row in records) / 1_000_000

    cells = [
        f"{LABELS[harness]} · {model}",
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


def render(common=False):
    manifest = list(read("tasks.csv"))
    tasks = {r["task"]: r["revision"] for r in manifest}
    if len(manifest) != 119 or len(tasks) != 119:
        raise ValueError("The v1.2 release requires 119 unique tasks")
    groups = select(tasks, read("runs.csv"))
    if common:
        shared = set.intersection(*(set(group) for group in groups.values()))
        if not shared:
            raise ValueError("No tasks have scores for every agent")
        groups = {k: {t: g[t] for t in shared} for k, g in groups.items()}
        tasks = shared
    tables = defaultdict(list)
    routes = Counter()
    for key, group in groups.items():
        tables[len(group) == len(tasks)].append(
            summary(key, group.values(), len(tasks))
        )
        routes.update(r["model"] for r in group.values() if r["model"] in DEEPSEEK)
    lines = []
    for complete in (True, False):
        if not tables[complete]:
            continue
        title = "Complete coverage" if complete else "Partial coverage"
        lines.extend(
            [
                "**Shared tasks only**" if common else f"**{title}**",
                "",
                "| Agent | Tasks | Score | Pass rate | Input (M) | Cached input (M) | Output (M) | Time (h) | Turns |",
                "|:---|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        lines.extend(line for _, _, line in sorted(tables[complete]))
        lines.append("")
    if routes:
        names = [f"{routes[m]} from `{m}`" for m in sorted(routes)]
        lines.append(
            "DeepSeek V4.1 Flash includes "
            + " and ".join(names)
            + ". The task sets do not overlap."
        )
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
