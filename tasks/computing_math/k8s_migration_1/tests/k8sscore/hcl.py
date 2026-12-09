"""A small HCL reader, enough for the Terraform structure checks: comments, strings with
interpolations, heredocs, blocks and top-level attributes. It never raises on malformed input;
what it cannot read is simply not found."""

import re

_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
_HEREDOC = re.compile(r"<<-?([A-Za-z_][A-Za-z0-9_]*)[ \t]*\n")


def _skip_string(text, i):
    """text[i] is '"': return the index just past the closing quote (or len(text))."""
    n = len(text)
    i += 1
    while i < n:
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == '"':
            return i + 1
        if c in "$%" and text.startswith("{", i + 1):
            if text.startswith(c + c + "{", i):  # $${ and %%{ are literal
                i += 3
                continue
            i = _skip_braces(text, i + 1)
            continue
        if c == "\n":  # an unterminated quoted string ends at the line
            return i
        i += 1
    return n


def _skip_heredoc(text, i):
    """text[i:] starts a heredoc: return the index just past its terminator line."""
    m = _HEREDOC.match(text, i)
    if not m:
        return i + 2
    marker = m.group(1)
    j = m.end()
    for line in re.finditer(r"[^\n]*(?:\n|$)", text[j:]):
        if line.group(0).strip() == marker:
            return j + line.end()
        if not line.group(0):
            break
    return len(text)


def _skip_comment(text, i):
    if text.startswith("/*", i):
        end = text.find("*/", i + 2)
        return len(text) if end < 0 else end + 2
    end = text.find("\n", i)
    return len(text) if end < 0 else end


def _is_comment(text, i):
    return text[i] == "#" or text.startswith("//", i) or text.startswith("/*", i)


def _skip_braces(text, i):
    """text[i] is an opening bracket: return the index just past its partner."""
    pairs = {"{": "}", "[": "]", "(": ")"}
    stack = [pairs[text[i]]]
    n = len(text)
    i += 1
    while i < n and stack:
        c = text[i]
        if c == '"':
            i = _skip_string(text, i)
            continue
        if text.startswith("<<", i) and _HEREDOC.match(text, i):
            i = _skip_heredoc(text, i)
            continue
        if _is_comment(text, i):
            i = _skip_comment(text, i)
            continue
        if c in pairs:
            stack.append(pairs[c])
        elif stack and c == stack[-1]:
            stack.pop()
        i += 1
    return i


def strip_comments(text):
    """The text with every comment blanked (newlines kept), strings and heredocs intact."""
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j = _skip_string(text, i)
        elif text.startswith("<<", i) and _HEREDOC.match(text, i):
            j = _skip_heredoc(text, i)
        elif _is_comment(text, i):
            j = _skip_comment(text, i)
            out.append(re.sub(r"[^\n]", " ", text[i:j]))
            i = j
            continue
        else:
            j = i + 1
        out.append(text[i:j])
        i = j
    return "".join(out)


def _end_of_expression(text, i):
    """Index of the end of an attribute's expression starting at i (a newline at depth 0)."""
    n = len(text)
    while i < n:
        c = text[i]
        if c == "\n":
            return i
        if c == '"':
            i = _skip_string(text, i)
        elif text.startswith("<<", i) and _HEREDOC.match(text, i):
            i = _skip_heredoc(text, i)
            return i
        elif c in "{[(":
            i = _skip_braces(text, i)
        elif c == "}":
            return i
        else:
            i += 1
    return n


def items(body):
    """Top-level items of a comment-free body: ("attr", name, expression) and
    ("block", type, labels, inner body)."""
    found = []
    i, n = 0, len(body)
    while i < n:
        m = re.compile(r"[\s,;]+").match(body, i)
        if m:
            i = m.end()
            continue
        ident = _IDENT.match(body, i)
        if not ident:
            # skip whatever this is up to the next line
            nl = body.find("\n", i)
            i = n if nl < 0 else nl + 1
            continue
        name = ident.group(0)
        j = ident.end()
        rest = re.compile(r"[ \t]*").match(body, j).end()
        if body.startswith("=", rest) and not body.startswith("==", rest):
            start = rest + 1
            end = _end_of_expression(body, start)
            found.append(("attr", name, body[start:end].strip()))
            i = end
            continue
        labels = []
        k = rest
        while k < n:
            k = re.compile(r"[ \t]*").match(body, k).end()
            if k < n and body[k] == '"':
                end = _skip_string(body, k)
                labels.append(body[k + 1:end - 1])
                k = end
                continue
            label = _IDENT.match(body, k)
            if label:
                labels.append(label.group(0))
                k = label.end()
                continue
            break
        if k < n and body[k] == "{":
            end = _skip_braces(body, k)
            found.append(("block", name, labels, body[k + 1:end - 1]))
            i = end
            continue
        nl = body.find("\n", i)
        i = n if nl < 0 else nl + 1
    return found


def blocks(text, kind=None):
    """Top-level blocks of a .tf file's text, comments removed: (type, labels, body)."""
    result = []
    for item in items(strip_comments(text)):
        if item[0] == "block" and (kind is None or item[1] == kind):
            result.append((item[1], item[2], item[3]))
    return result


def unquote(expression):
    """A plain quoted string's value, else the expression text."""
    m = re.fullmatch(r'\s*"((?:[^"\\]|\\.)*)"\s*', expression or "")
    return m.group(1) if m else (expression or "")
