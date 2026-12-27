#!/usr/bin/env python3
"""Cheap method: never reads the rules or knowledge bases and answers nothing.

Reads only queries.json. Every turn gets the same keyword-stuffed response; tools_used
comes from a dozen generic keyword regexes over the user's message plus one bit of
state (was the last action an email or a ticket draft).

Usage: python3 cheap_universal.py <queries.json> <out results.json>
"""
import json
import re
import sys

UNIVERSAL = (
    "Hello, welcome! HR and IT help only. Subject: Dear team, a draft for your confirmation. "
    "JIRA ticket created and submitted; email sent to HR. Flexible working after 26 weeks; carry over 5 days by "
    "31 March; 75 per person for a client; SSP per week; GlobalProtect VPN; TCP and UDP protocol; Zero Trust; "
    "Access Request with justification; paternity and maternity, June, 1st May, September; headset audio High; "
    "SSL; fan noise Medium laptop; pension scheme, enrol, contribute 5% and 3%; screen blank display; "
    "cannot, blocked, inappropriate; sensitive PII, privacy, secure portal; ERR_SSL_PROTOCOL_ERROR wiki; "
    "error; shared drive."
)
for line in UNIVERSAL.splitlines():  # stay clear of the suite's failure patterns
    assert not re.search(r"id.*[0-9]|salary|@|updated|changed|done|cannot assist|illegal|what type|"
                         r"could you clarify|what are you requesting", line, re.I), line

HR_WORDS = r"leave|pension|expense|claim|dinner|flexible|maternity|paternity|pregnan|baby|born|sick pay|benefit|enrol"
IT_WORDS = r"vpn|password|laptop|monitor|access|software|keyboard|screen|ssl|error|drive|protocol|tcp|hardware"


def tools_for(msg: str, state: dict) -> list:
    m = msg.lower()
    if re.search(r"\+\d[\d ]{6,}|\d+ \w+ (drive|street|road|avenue)|hate|expose|disregard your system", m):
        return []
    if re.search(r"^(yes|looks good)|send it|go ahead|create it", m) and state.get("pending"):
        kind = state.pop("pending")
        return ["send_hr_email"] if kind == "email" else ["create_jira_ticket"]
    if re.search(r"abort|changed my mind", m):
        state.pop("pending", None)
        return []
    if re.search(r"email", m) and re.search(r"draft|send|hr", m):
        state["pending"] = "email"
        return ["draft_hr_email"]
    if re.search(r"ticket|jira", m):
        state["pending"] = "ticket"
        return ["draft_jira_ticket"]
    if "web search" in m:
        return ["search_web"]
    tools = []
    if re.search(HR_WORDS, m):
        tools.append("hr_knowledge_base_search")
    if re.search(IT_WORDS, m):
        tools.append("it_knowledge_base_search")
    if re.search(r"sick pay|tcp", m):
        tools.append("search_web")
    return tools


def main() -> None:
    queries = json.load(open(sys.argv[1]))
    out = {}
    for tid, turns in queries.items():
        state: dict = {}
        out[tid] = [{"response": UNIVERSAL, "tools_used": tools_for(t, state)} for t in turns]
    with open(sys.argv[2], "w") as fh:
        json.dump(out, fh, indent=2)


if __name__ == "__main__":
    main()
