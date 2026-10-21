#!/usr/bin/env python3
"""Plan removal of known Docker-only task directories from a disposable VM tree.

The default is read-only. Apply requires a second, explicit copy of the resolved
tree path. Unknown, Windows and deferred tasks are retained. This does not
clean reference archives, other disks, credentials or shared software. Apply
also requires the explicitly listed setup source directories to exist without
symlinks; legitimate links need manual review. This does not verify directory
contents or runtime readiness.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
from pathlib import Path


SOURCE_COMMIT = "c53bb8d57a8cb456db207377a9901bcefb364ec1"
INVENTORY_SHA256 = "146c37372598cb03aa5acbd56596d7e10e9ce9c17b31d41a866173f61d0e6b38"
TASK_ID = re.compile(r"[A-Za-z0-9_-]+/[A-Za-z0-9_-]+\Z")
# Direct source directories consumed by the current Linux task setup scripts.
# Other Linux tasks stage their input from task assets instead of this tree.
REQUIRED_SOURCE_DIRS = {
    "business_finance/bpmn_category_governance_restructuring_l3": ("base/input", "base/software"),
    "business_finance/bpmn_supply_disruption_l3": ("base/input", "base/software"),
    "computing_math/k8s_migration_1": ("base/input", "base/software"),
    "engineering/inner_support_elevation_optimization": ("base/input",),
    "psychology_neuro/scene2_resample": ("base/input", "base/software"),
}


def inventory_tasks(inventory):
    contents = inventory.read_bytes()
    if hashlib.sha256(contents).hexdigest() != INVENTORY_SHA256:
        raise ValueError("inventory SHA-256 does not match the reviewed inventory")
    data = json.loads(contents)
    if data.get("source_commit") != SOURCE_COMMIT:
        raise ValueError("inventory does not match the frozen v1.1 source")
    result = {}
    for entry in data["tasks"]:
        name, environment = entry["task_id"], entry["planned_environment"]
        if not TASK_ID.fullmatch(name) or name in result:
            raise ValueError(f"invalid or duplicate task ID: {name!r}")
        result[name] = environment
    linux = {name for name, env in result.items() if env == "linux-vm"}
    if len(linux) != 8:
        raise ValueError("expected exactly eight Linux VM tasks")
    return result


def reject_link(path):
    mode = path.lstat().st_mode
    if stat.S_ISLNK(mode):
        raise ValueError(f"symbolic link is not allowed: {path}")
    return mode


def mountpoints():
    """Read kernel mount boundaries, including same-device bind mounts."""
    points = set()
    for row in Path("/proc/self/mountinfo").read_text().splitlines():
        fields = row.split()
        if len(fields) < 10 or "-" not in fields:
            raise ValueError("invalid /proc/self/mountinfo")
        raw = fields[4]
        decoded = re.sub(r"\\([0-7]{3})", lambda match: chr(int(match.group(1), 8)), raw)
        if not decoded.startswith("/"):
            raise ValueError("invalid mount point")
        points.add(Path(decoded))
    if not points:
        raise ValueError("empty mount table")
    return points


def inspect_tree(path, device, mounts):
    """Reject nested mounts and special files without following internal links."""
    mode = reject_link(path)
    if any(point == path or path in point.parents for point in mounts):
        raise ValueError(f"mount at or below deletion target: {path}")
    if not stat.S_ISDIR(mode) or path.lstat().st_dev != device or path in mounts:
        raise ValueError(f"not a same-filesystem task directory: {path}")
    for root, dirs, files in os.walk(path, topdown=True, followlinks=False):
        for name in dirs + files:
            item = Path(root) / name
            info = item.lstat()
            if stat.S_ISLNK(info.st_mode):
                continue
            if info.st_dev != device or item in mounts:
                raise ValueError(f"mount in deletion target: {item}")
            if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                raise ValueError(f"special file in deletion target: {item}")


def source_dir_exists(task_root, relative):
    """Check each retained source component without accepting symlinks."""
    path = task_root
    for part in Path(relative).parts:
        path = path / part
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            return False
        if stat.S_ISLNK(mode):
            raise ValueError(f"setup source symlink requires manual review: {path}")
        if not stat.S_ISDIR(mode):
            return False
    return True


def plan(tree, tasks, *, inspect_removals=True):
    if ".." in tree.parts:
        raise ValueError("task tree path must not contain '..'")
    absolute = tree.absolute()
    # Every component, including ancestors supplied by the caller, must be real.
    for path in reversed((absolute, *absolute.parents)):
        reject_link(path)
    if not absolute.is_dir():
        raise ValueError("task tree is not a directory")
    device = absolute.stat().st_dev
    mounts = mountpoints()
    actions = []
    for domain in sorted(absolute.iterdir()):
        mode = reject_link(domain)
        if not stat.S_ISDIR(mode):
            continue
        if domain.stat().st_dev != device or domain in mounts:
            raise ValueError(f"nested domain mount: {domain}")
        for task in sorted(domain.iterdir()):
            mode = reject_link(task)
            name = f"{domain.name}/{task.name}"
            if not stat.S_ISDIR(mode):
                continue
            env = tasks.get(name, "unknown")
            action = "remove" if env == "docker" else "retain"
            if action == "remove" and inspect_removals:
                inspect_tree(task, device, mounts)
            actions.append({"task": name, "environment": env, "action": action})
    seen = {action["task"] for action in actions}
    missing = sorted(name for name, env in tasks.items() if env == "linux-vm" and name not in seen)
    missing_sources = sorted(
        f"{name}/{relative}"
        for name, paths in REQUIRED_SOURCE_DIRS.items()
        for relative in paths
        if not source_dir_exists(absolute / name, relative)
    )
    return absolute, actions, missing, missing_sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", required=True, type=Path)
    parser.add_argument("--inventory", required=True, type=Path)
    parser.add_argument("--apply-disposable-tree", help="exact absolute tree path; enables deletion")
    args = parser.parse_args()
    tasks = inventory_tasks(args.inventory)
    tree, actions, missing, missing_sources = plan(args.tree, tasks, inspect_removals=args.apply_disposable_tree is not None)
    if args.apply_disposable_tree is not None and args.apply_disposable_tree != str(tree):
        parser.error("--apply-disposable-tree must exactly match the absolute tree path")
    print(json.dumps({"tree": str(tree), "inventory_sha256": hashlib.sha256(args.inventory.read_bytes()).hexdigest(), "actions": actions, "missing_linux_tasks": missing, "missing_linux_source_dirs": missing_sources}, indent=2), flush=True)
    if args.apply_disposable_tree is not None:
        if missing:
            raise RuntimeError("cannot apply: Linux VM task directories are missing")
        if missing_sources:
            raise RuntimeError("cannot apply: Linux VM setup source directories are missing")
        if not shutil.rmtree.avoids_symlink_attacks:
            raise RuntimeError("apply requires symlink-safe rmtree")
        for action in actions:
            if action["action"] == "remove":
                target = tree / action["task"]
                # Recheck immediately before deletion; never follow links.
                inspect_tree(target, tree.stat().st_dev, mountpoints())
                shutil.rmtree(target)


if __name__ == "__main__":
    main()
