"""Check exact game prefixes, independent of SGF formatting and agent logs."""

import json
from pathlib import Path

from verify_sgf import parse_vertex

SAVES = Path("/run/ale-go/saves.jsonl")


def encoded(move):
    color, coordinate = move.split(":")
    row, col = parse_vertex(coordinate)
    return color + chr(97 + col) + chr(97 + 18 - row)


def check_method(main_line):
    target = "".join(map(encoded, main_line))
    covered = set()
    exported = False
    with SAVES.open() as stream:
        if json.loads(stream.readline()) != {"ready": True}:
            raise RuntimeError("Sabaki recorder did not start")
        for row in stream:
            event = json.loads(row)
            if event.get("ready"):
                continue
            if event.get("error"):
                raise RuntimeError("Sabaki event collection failed")
            line = event["line"]
            for index in event["entered"]:
                end = 3 * index
                if 0 < end <= len(line) and line[:end] == target[:end]:
                    covered.add(index)
            if line == target:
                exported = True
                if len(covered) == len(main_line):
                    return {
                        "status": "verified",
                        "moves": len(covered),
                        "exported": True,
                    }
    return {
        "status": "violation",
        "moves": len(covered),
        "exported": exported,
        "missing": sorted(set(range(1, len(main_line) + 1)) - covered),
    }
