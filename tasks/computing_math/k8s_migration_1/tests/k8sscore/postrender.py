"""Helm post-renderer for the evaluator's install: passes the rendered manifests through
unchanged except that Namespace objects are dropped (the evaluator creates the release's
namespace itself, with Pod Security baseline enforced)."""

import re
import sys

import yaml


def main():
    text = sys.stdin.read()
    kept = []
    for document in re.split(r"(?m)^---[ \t]*$", text):
        try:
            parsed = yaml.safe_load(document)
        except yaml.YAMLError:
            parsed = None
        if isinstance(parsed, dict) and parsed.get("kind") == "Namespace" and \
                str(parsed.get("apiVersion", "v1")) == "v1":
            continue
        if document.strip():
            kept.append(document.strip("\n"))
    sys.stdout.write("---\n" + "\n---\n".join(kept) + "\n" if kept else "")


if __name__ == "__main__":
    main()
