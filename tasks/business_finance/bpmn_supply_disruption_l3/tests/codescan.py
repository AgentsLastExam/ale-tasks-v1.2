"""Executable content the verifier will not deploy (decision F9).

v1.1 only parsed the BPMN, so code in it never ran. The rebuilt verifier runs the model in its
own Flowable, which executes scripts, Java classes and EL method calls inside its JVM, so the
model may hold no code:

- no service, script, business-rule, send or receive tasks, call activities, scripts, field
  injections or <flowable:eventListener> elements, and no class, delegateExpression or
  scriptFormat attribute (execution and task listeners with expressions are allowed, their
  expressions scanned as below);
- every ${...} / #{...} expression, in any attribute or element text (documentation included:
  Flowable evaluates a user task's documentation), may only read process variables, use
  literals and operators, call the variable methods getVariable, getVariableLocal,
  setVariable, setVariableLocal, hasVariable, hasVariableLocal, removeVariable and
  removeVariableLocal on execution or task (the sibling Task's list), Flowable's variables: /
  vars: / var: functions, and the side-effect-free String methods equals, equalsIgnoreCase,
  contains, startsWith, endsWith, isEmpty, trim, toLowerCase, toUpperCase, length, toString,
  concat and substring on a variable, on a string literal or on the result of another of these
  String methods (a getClass chained on any of them is rejected like every other member). Any
  other member, a String method on anything else, property access (a.b), indexing or other
  call makes the model score 0. An expression ends at its closing brace outside string literals;
  text around XML comments and child elements is joined as Flowable reads it; an expression
  that never closes counts as code;
- no DOCTYPE (Flowable's XML reader would expand its entities).
"""

from __future__ import annotations

import re

import scoring

FORBIDDEN_TAGS = {
    "serviceTask", "scriptTask", "businessRuleTask", "sendTask", "receiveTask", "callActivity",
    "script", "field", "eventListener",
}
FORBIDDEN_ATTRIBUTES = {"class", "delegateExpression", "scriptFormat"}
VARIABLE_METHODS = {
    "getVariable", "getVariableLocal", "setVariable", "setVariableLocal",
    "hasVariable", "hasVariableLocal", "removeVariable", "removeVariableLocal",
}
VARIABLE_BEANS = {"execution", "task"}
STRING_METHODS = {
    "equals", "equalsIgnoreCase", "contains", "startsWith", "endsWith", "isEmpty", "trim",
    "toLowerCase", "toUpperCase", "length", "toString", "concat", "substring",
}
FUNCTION_PREFIXES = {"variables", "vars", "var"}
EL_LITERALS = {"true", "false", "null"}
# EL's word operators may precede a parenthesis: "a and (b or c)" is not a call.
EL_OPERATORS = {"and", "or", "not", "eq", "ne", "lt", "gt", "le", "ge", "div", "mod", "empty", "instanceof"}
NOT_EVALUATED = {"text", "textAnnotation"}
EXPRESSION_START = re.compile(r"[$#]\{")


def el_expressions(text: str) -> list[tuple[str, bool]]:
    """Each ${...} or #{...} in text as (body, terminated), string literals respected."""
    found = []
    position = 0
    while match := EXPRESSION_START.search(text, position):
        index, depth, quote = match.end(), 0, None
        while index < len(text):
            character = text[index]
            if quote:
                if character == "\\":
                    index += 1
                elif character == quote:
                    quote = None
            elif character in "'\"":
                quote = character
            elif character == "{":
                depth += 1
            elif character == "}":
                if depth == 0:
                    break
                depth -= 1
            index += 1
        found.append((text[match.end():index], index < len(text)))
        position = index + 1
    return found


def _open_paren(text: str, close: int) -> int:
    """Index of the parenthesis that the one at `close` closes, or -1."""
    depth = 0
    for index in range(close, -1, -1):
        if text[index] == ")":
            depth += 1
        elif text[index] == "(":
            depth -= 1
            if depth == 0:
                return index
    return -1


def _member_problem(inner: str, dot: int, member: str, called: bool) -> str | None:
    """Why `.member` at `dot` is not allowed, or None."""
    before = inner[:dot].rstrip()
    if before.endswith(")"):
        opening = _open_paren(before, len(before) - 1)
        head = before[:opening].rstrip() if opening >= 0 else ""
        previous = re.search(r"\.\s*([A-Za-z_][A-Za-z0-9_]*)$", head)
        if previous and previous.group(1) in STRING_METHODS and member in STRING_METHODS and called:
            return None
        return f"member {member} on a call result"
    if before.endswith("''"):
        # a string literal (expression_problem blanks every literal to '')
        return None if member in STRING_METHODS and called else f"member {member} on a string literal"
    base = re.search(r"([A-Za-z_][A-Za-z0-9_]*)$", before)
    if not base:
        return f"member {member} on a literal or expression"
    rest = before[: base.start()]
    if rest.rstrip().endswith(".") or re.search(r"[A-Za-z0-9_]:$", rest):
        # a.b.member, or a namespaced function name (vars:x.member); a ternary's ' : ' is fine
        return f"member access {base.group(1)}.{member}"
    name = base.group(1)
    if name in VARIABLE_BEANS:
        return None if member in VARIABLE_METHODS and called else f"member access {name}.{member}"
    if name in EL_LITERALS or name in EL_OPERATORS:
        return f"member access {name}.{member}"
    return None if member in STRING_METHODS and called else f"member access {name}.{member}"


def expression_problem(expression: str) -> str | None:
    inner = re.sub(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"", "''", expression)
    if "[" in inner or "]" in inner:
        return "indexing"
    for match in re.finditer(r"\.\s*([A-Za-z_][A-Za-z0-9_]*)(\s*\()?", inner):
        problem = _member_problem(inner, match.start(), match.group(1), bool(match.group(2)))
        if problem:
            return problem
    for match in re.finditer(r"([A-Za-z_][A-Za-z0-9_]*)\s*\(", inner):
        before = inner[: match.start()].rstrip()
        if before.endswith("."):
            continue  # a member call, checked above
        if match.group(1) in EL_OPERATORS and not before.endswith(":"):
            continue
        prefix = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*:$", before)
        if prefix and prefix.group(1) in FUNCTION_PREFIXES:
            continue
        return f"call {match.group(1)}()"
    return None


def problems(xml: bytes) -> list[str]:
    """Reasons the model may not run (empty when it may). Raises ValueError when it does not parse."""
    if re.search(rb"<!\s*(DOCTYPE|ENTITY)", xml, re.I):
        return ["DOCTYPE or entity declaration"]
    root = scoring.parse_xml(xml)
    found = []
    for element in root.iter():
        tag = scoring.local(element.tag)
        if not tag:
            continue
        where = f"{tag}#{element.get('id', '')}"
        if tag in FORBIDDEN_TAGS:
            found.append(f"{where}: element not allowed")
        for name, value in element.attrib.items():
            name = scoring.local(name)
            if name in FORBIDDEN_ATTRIBUTES:
                found.append(f"{where}: attribute {name} not allowed")
            found.extend(_text(f"{where}@{name}", value or ""))
        if tag not in NOT_EVALUATED:
            text = (element.text or "") + "".join(child.tail or "" for child in element)
            found.extend(_text(where, text))
    return found


def _text(where: str, text: str) -> list[str]:
    out = []
    for body, terminated in el_expressions(text):
        problem = expression_problem(body) if terminated else "unterminated expression"
        if problem:
            out.append(f"{where}: {problem} in {body[:200]!r}")
    return out
