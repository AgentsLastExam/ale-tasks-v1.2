"""Read tables out of the SQL script that H2's org.h2.tools.Recover writes for an MVStore file.

Recover copies the stored pages into a script without evaluating anything the database
defines (views, aliases, triggers, constraints): each table's rows are written as
`INSERT INTO O_<id> VALUES(...)` under a numbered placeholder table, large text values as
`READ_CLOB_MAP(<lob id>, <length>)` over `INFORMATION_SCHEMA.LOB_BLOCKS`, and the
`---- Schema ----` section then gives each real table's columns and the placeholder holding
its rows (`INSERT INTO "PUBLIC"."T" SELECT * FROM O_<id>`). This module parses that text in
Python; it never runs the script. A line it cannot parse is skipped.

Sections. Recover writes the script in a fixed order of sections (SECTIONS). Between the LOB rows
and the table data it prints the store's layout, metadata and types as `-- key = value`
comments without escaping newlines, so a metadata entry of a crafted file can put lines that
look like rows, table definitions or section markers into the script. A line is therefore read
only inside its own section: LOB rows in `-- LOB`, placeholder rows in `---- Table Data ----`,
table definitions and mappings in `---- Schema ----`; and a script in which a section marker is
missing, repeated or out of order is rejected (ScriptError), since its sections are ambiguous.
"""

from __future__ import annotations

import re

_NUMBER = re.compile(r"-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_PLACEHOLDER_ROW = re.compile(r"INSERT INTO (O_-?\d+) VALUES\(")
_LOB_ROW = re.compile(r"INSERT INTO INFORMATION_SCHEMA\.LOB_BLOCKS VALUES\((\d+), (\d+), X'([0-9a-fA-F]*)'\);$")
_CREATE = re.compile(r'CREATE (?:CACHED |MEMORY )?TABLE "PUBLIC"\."([^"]+)"')
_MAPPING = re.compile(r'INSERT INTO "PUBLIC"\."([^"]+)" SELECT \* FROM (O_-?\d+);$')
SECTIONS = ("-- MVStore", "-- LOB", "-- Layout", "-- Meta", "-- Types", "-- Tables",
            "---- Schema SET ----", "---- Table Data ----", "---- Schema ----")
LOB_SECTION, DATA_SECTION, SCHEMA_SECTION = "-- LOB", "---- Table Data ----", "---- Schema ----"


class ScriptError(ValueError):
    """The script's sections are not Recover's: a marker missing, repeated or out of order."""


class _Lob:
    def __init__(self, lob_id: int, kind: str):
        self.lob_id, self.kind = lob_id, kind


class _Parser:
    def __init__(self, text: str):
        self.s, self.i = text, 0

    def ws(self) -> None:
        while self.i < len(self.s) and self.s[self.i] in " \t":
            self.i += 1

    def quoted(self, unicode_escapes: bool) -> str:
        assert self.s[self.i] == "'"
        self.i += 1
        out = []
        while True:
            j = self.s.index("'", self.i)
            out.append(self.s[self.i:j])
            self.i = j + 1
            if self.i < len(self.s) and self.s[self.i] == "'":
                out.append("'")
                self.i += 1
                continue
            break
        text = "".join(out)
        return _unescape(text) if unicode_escapes else text

    def value(self):
        self.ws()
        s, i = self.s, self.i
        if s.startswith("U&'", i):
            self.i += 2
            return self.quoted(True)
        if s[i] == "'":
            return self.quoted(False)
        if s.startswith("X'", i):
            self.i += 1
            return bytes.fromhex(self.quoted(False))
        m = _NUMBER.match(s, i)
        if m:
            self.i = m.end()
            token = m.group(0)
            return float(token) if any(c in token for c in ".eE") else int(token)
        if s[i] == "[":
            return self.sequence("[", "]")
        m = _WORD.match(s, i)
        if not m:
            raise ValueError(f"unexpected {s[i:i + 20]!r}")
        word = m.group(0).upper()
        self.i = m.end()
        if word in ("NULL", "UNKNOWN"):
            return None
        if word in ("TRUE", "FALSE"):
            return word == "TRUE"
        if word == "ARRAY":
            self.ws()
            return self.sequence("[", "]")
        self.ws()
        if self.i < len(s) and s[self.i] == "(":
            args = self.call_args(word)
            if word in ("READ_CLOB_MAP", "READ_BLOB_MAP"):
                return _Lob(int(args[0]), "clob" if word == "READ_CLOB_MAP" else "blob")
            return args[0] if args else None
        # a typed literal such as TIMESTAMP WITH TIME ZONE '...' or JSON '...': keep the text
        while self.i < len(s) and s[self.i] != "'":
            m = _WORD.match(s, self.i)
            if not m:
                raise ValueError(f"unexpected {s[self.i:self.i + 20]!r}")
            self.i = m.end()
            self.ws()
        return self.value()

    def call_args(self, word: str) -> list:
        self.i += 1
        args = []
        while True:
            self.ws()
            if self.s[self.i] == ")":
                self.i += 1
                return args
            args.append(self.value())
            self.ws()
            if word == "CAST" and self.s.startswith("AS ", self.i):
                depth = 0  # skip the target type, which may hold parentheses
                while depth or self.s[self.i] != ")":
                    depth += {"(": 1, ")": -1}.get(self.s[self.i], 0)
                    self.i += 1
            if self.s[self.i] == ",":
                self.i += 1

    def sequence(self, open_: str, close: str) -> list:
        assert self.s[self.i] == open_
        self.i += 1
        items = []
        while True:
            self.ws()
            if self.s[self.i] == close:
                self.i += 1
                return items
            items.append(self.value())
            self.ws()
            if self.s[self.i] == ",":
                self.i += 1

    def row(self) -> list:
        values = []
        while True:
            values.append(self.value())
            self.ws()
            c = self.s[self.i]
            self.i += 1
            if c == ")":
                return values
            if c != ",":
                raise ValueError(f"unexpected {c!r}")


def _unescape(text: str) -> str:
    out, i = [], 0
    while i < len(text):
        c = text[i]
        if c != "\\":
            out.append(c)
            i += 1
        elif text.startswith("\\\\", i):
            out.append("\\")
            i += 2
        elif text.startswith("\\+", i):
            out.append(chr(int(text[i + 2:i + 8], 16)))
            i += 8
        else:
            out.append(chr(int(text[i + 1:i + 5], 16)))
            i += 5
    return "".join(out)


def _columns(statement: str) -> list[str]:
    """The column names of a CREATE TABLE statement from the schema section."""
    head = _Parser(statement)
    head.i = _CREATE.match(statement).end()
    head.ws()
    if statement.startswith("COMMENT ", head.i):
        head.i += len("COMMENT ")
        head.quoted(False)
        head.ws()
    if statement[head.i] != "(":
        raise ValueError("no column list")
    body = statement[head.i + 1:]
    names, depth, quote, start = [], 0, None, 0
    pieces = []
    for k, c in enumerate(body):
        if quote:
            if c == quote:
                quote = None
            continue
        if c in "'\"":
            quote = c
        elif c == "(":
            depth += 1
        elif c == ")":
            if depth == 0:
                pieces.append(body[start:k])
                break
            depth -= 1
        elif c == "," and depth == 0:
            pieces.append(body[start:k])
            start = k + 1
    for piece in pieces:
        m = re.match(r'\s*"([^"]+)"', piece)
        if m:
            names.append(m.group(1))
    return names


def read_tables(script, wanted: set[str], max_bytes: int = 1 << 30) -> dict[str, list[dict]]:
    """Rows of the `wanted` PUBLIC tables, as dicts keyed by column name. `script` is a text file
    object (read as it is) or a path."""
    if isinstance(script, (str, bytes)) or hasattr(script, "__fspath__"):
        with open(script, encoding="utf-8", errors="replace") as fh:
            return read_tables(fh, wanted, max_bytes)
    placeholder_rows: dict[str, list[str]] = {}
    lobs: dict[int, dict[int, bytes]] = {}
    columns: dict[str, list[str]] = {}
    mapping: dict[str, str] = {}
    seen: list[str] = []
    pending: list[str] | None = None
    size = 0
    for line in script:
        size += len(line)
        if size > max_bytes:
            raise ValueError("Recover script too large")
        line = line.rstrip("\n")
        if line in SECTIONS:
            if len(seen) >= len(SECTIONS) or line != SECTIONS[len(seen)] or pending is not None:
                raise ScriptError(f"section marker {line!r} repeated or out of order")
            seen.append(line)
            continue
        section = seen[-1] if seen else None
        if section == LOB_SECTION:
            m = _LOB_ROW.match(line)
            if m:
                lobs.setdefault(int(m.group(1)), {})[int(m.group(2))] = bytes.fromhex(m.group(3))
            continue
        if section == DATA_SECTION:
            m = _PLACEHOLDER_ROW.match(line)
            if m:
                placeholder_rows.setdefault(m.group(1), []).append(line[m.end():])
            continue
        if section != SCHEMA_SECTION:
            continue
        if pending is not None:
            pending.append(line)
            if line.endswith(";") and line.lstrip().startswith(")"):
                statement = "\n".join(pending)
                name = _CREATE.match(statement).group(1)
                if name in wanted:
                    columns[name] = _columns(statement)
                pending = None
            continue
        m = _CREATE.match(line)
        if m:
            pending = [line]
            if line.endswith(");"):
                statement, pending = line, None
                if m.group(1) in wanted:
                    columns[m.group(1)] = _columns(statement)
            continue
        m = _MAPPING.match(line)
        if m and m.group(1) in wanted:
            mapping[m.group(1)] = m.group(2)
    if len(seen) != len(SECTIONS):
        raise ScriptError(f"script ends after section {seen[-1] if seen else None!r}")

    def resolve(value):
        if isinstance(value, _Lob):
            blocks = lobs.get(value.lob_id, {})
            data = b"".join(blocks[k] for k in sorted(blocks))
            return data.decode("utf-8", errors="replace") if value.kind == "clob" else data
        return value

    tables: dict[str, list[dict]] = {}
    for name in wanted:
        if name not in columns or name not in mapping:
            continue
        names = columns[name]
        rows = []
        for text in placeholder_rows.get(mapping[name], []):
            try:
                values = _Parser(text).row()
            except (ValueError, IndexError, AssertionError):
                continue
            if len(values) != len(names):
                continue
            rows.append({n: resolve(v) for n, v in zip(names, values)})
        tables[name] = rows
    return tables
