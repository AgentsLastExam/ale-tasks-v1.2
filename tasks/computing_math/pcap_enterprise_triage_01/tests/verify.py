"""Score report.json for computing_math/pcap_enterprise_triage_01.

v1.1's gate and seven components with v1.1's weights: the report must be a JSON object valid
under the visible schema (assets/output_schema.json, a byte copy of the agent's
input/output_schema.json), or it scores 0; then malware_family 0.15, compromised_host 0.20,
initial_vector 0.15, c2_servers 0.15, infection_chain 0.20, exfiltration 0.05 and iocs 0.10.
Expected values are in assets/reference.json, which derive_reference.py computes from the
capture with TShark 4.4.14; only what the capture shows is scored (v1.1 copied a public IOC
sheet, with its misspelled domain, HTTPS paths and file hashes the capture cannot show, and
gave the C2 port as 80 where the capture has 443). The instruction states each rule:

- Times are RFC 3339 instants in any offset and precision. One matches an event when it lies
  within TOLERANCE_S (2 s) of the event's window, which runs from its DNS lookup or first
  packet to its first request (TLS ClientHello, HTTP request) or, for a download, its first
  bulk data; so DNS, SYN, ClientHello and request times, truncated or rounded, all count,
  while local time written as UTC misses by hours. v1.1 compared the strings.
- malware_family: the name alone, ignoring case, spaces, punctuation and an alias in
  parentheses, with "remote access trojan" or "tool" read as RAT: NetSupport, NetSupport RAT,
  NetSupport Manager or NetSupport Manager RAT (v1.1: "NetSupport RAT" exactly).
- compromised_host: the victim's address.
- initial_vector: type drive_by or http_download; source_ip the delivery server; the URL's
  host and the timestamp fit one reading, the injected loader script or a payload download
  (either bulk download); paths are not compared.
- c2_servers: exactly the C2 server (by address and port), protocol http, first_seen in its
  first-contact window.
- infection_chain: WEIGHT x (M / milestones) x M / (M + F), where M is the number of
  milestones matched and F the number of entries that are not events of the infection, so
  real extra entries and repeats cost nothing and padding cannot dilute the penalty. The
  milestones are the compromised site, each delivery domain, the payload download, the
  post-install lookup and the first C2 contact; an entry matches one when its endpoints are
  the victim and the milestone's server, a host in url_or_domain is the milestone's (no host
  matches only an address-only milestone), and its time fits; each entry matches at most
  one. An entry that matches none is still an infection event when an activity record (a
  connection or DNS transaction of the infection) has its endpoints and hosts and a
  packet-level event (DNS query or response, SYN, or data segment: ClientHellos and HTTP
  requests and responses are data segments) within TOLERANCE_S of its time; a time inside a
  long connection with no packet near it is not an event. In url_or_domain, text in
  parentheses and words that are not a URL, an address or a host name (prose, a file name
  such as yyy.zip) name no host. The payload download's first window (SYN 02:31:23.99 to
  bulk data 24.85) lies within 2 s of the first depostsolo.biz contact (02:31:22.40 to
  23.45), so two entries for that contact can fill both milestones: the 0.54 s between them
  is below the tolerance, and the most this gives away is one milestone, 0.033. Order, step
  numbers and descriptions are not scored. v1.1 required its own 8 entries.
- exfiltration: no exfiltration (detected false; dst_ip and method null, empty or absent;
  data_size_bytes 0 or absent), credited only when c2_servers names the C2 address: a
  verdict without the channel it judges is no analysis (v1.1 paid it to an empty report).
- iocs: WEIGHT x recall x precision over the three lists pooled. Recall counts the required
  addresses, domains and cleartext URLs found; precision counts every distinct entry that is
  not part of the infection against it. Optional entries (the compromised site, the
  legitimate lookup service, URLs on infection hosts) count neither way, nor does an
  infection entry in the wrong list. URLs compare by host, path and query; defanged forms
  (hxxp, [.]) are read as plain. v1.1 required its four sets, file_hashes included, exactly.

The report is decoded as UTF-8 with or without a byte-order mark (v1.1 rejected the mark).
A missing, unreadable, non-JSON or schema-invalid report scores 0; a missing reference or
schema, or a date-time checker that is not active, is a Task error.
"""

import ipaddress
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from jsonschema import Draft7Validator

from orbit_verify import write

HERE = Path(__file__).resolve().parent
TASK_DIR = Path("/media/user/data/agenthle/computing_math/pcap_enterprise_triage_01/base")
REPORT = TASK_DIR / "output" / "report.json"
SCHEMA = json.loads((HERE / "assets" / "output_schema.json").read_text(encoding="utf-8"))
REF = json.loads((HERE / "assets" / "reference.json").read_text(encoding="utf-8"))
if "date-time" not in Draft7Validator.FORMAT_CHECKER.checkers:
    raise RuntimeError("jsonschema has no date-time checker; rfc3339-validator is missing")
VALIDATOR = Draft7Validator(SCHEMA, format_checker=Draft7Validator.FORMAT_CHECKER)

TOLERANCE_S = 2.0
WEIGHTS = {"malware_family": 0.15, "compromised_host": 0.20, "initial_vector": 0.15,
           "c2_servers": 0.15, "infection_chain": 0.20, "exfiltration": 0.05, "iocs": 0.10}
FAMILY_NAMES = {"netsupport", "netsupportrat", "netsupportmanager", "netsupportmanagerrat"}
VECTOR_TYPES = {"drive_by", "http_download"}
RFC3339 = re.compile(r"(\d{4})-(\d{2})-(\d{2})[Tt ](\d{2}):(\d{2}):(\d{2})(\.\d+)?"
                     r"(?:([Zz])|([+-])(\d{2}):(\d{2}))")
SEPARATORS = re.compile(r"[\s,;|]+")
PARENTHESES = re.compile(r"\([^()]*\)")
HOST_NAME = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]")
FILE_SUFFIXES = {"7z", "asp", "aspx", "bat", "bin", "cab", "cmd", "css", "dat", "dll", "doc",
                 "docx", "exe", "gif", "gz", "hta", "htm", "html", "ico", "iso", "jar", "jpeg",
                 "jpg", "js", "json", "jsp", "lnk", "msi", "pdf", "php", "png", "ps1", "rar",
                 "scr", "svg", "tar", "txt", "vbs", "xls", "xlsx", "xml", "zip"}


def text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def instant(value) -> float | None:
    """Seconds since the epoch of an RFC 3339 date-time, or None."""
    match = RFC3339.fullmatch(text(value))
    if not match:
        return None
    year, month, day, hour, minute, second = (int(g) for g in match.groups()[:6])
    try:
        moment = datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc)
        if not match.group(8):
            offset = int(match.group(10)) * 60 + int(match.group(11))
            moment -= timedelta(minutes=offset if match.group(9) == "+" else -offset)
        return moment.timestamp() + float(match.group(7) or 0)
    except (ValueError, OverflowError):
        return None


def fits(t: float | None, windows: list[dict]) -> bool:
    return t is not None and any(w["from"] - TOLERANCE_S <= t <= w["to"] + TOLERANCE_S
                                 for w in windows)


def refang(value: str) -> str:
    value = value.replace("[.]", ".").replace("(.)", ".").replace("[:]", ":")
    return re.sub(r"^hxxp", "http", value, flags=re.I)


def split_url(value) -> tuple[str, str] | None:
    """(host, path and query) of a URL, host name or address, or None."""
    token = refang(text(value)).strip("\"'<>")
    if not token:
        return None
    if "://" not in token:
        token = "//" + token
    try:
        parts = urlsplit(token)
        host = parts.hostname
    except ValueError:
        return None
    if not host:
        return None
    path = parts.path or "/"
    return host.rstrip(".").lower(), path + ("?" + parts.query if parts.query else "")


def host(value) -> str | None:
    parts = split_url(value)
    return parts[0] if parts else None


def hosts(value) -> list[str]:
    """The hosts named in url_or_domain: URLs, addresses and host names. Text in parentheses
    is a note, and other words (prose, a bare file name such as download.php) name no host."""
    found = []
    for token in SEPARATORS.split(PARENTHESES.sub(" ", refang(text(value)))):
        name = host(token)
        if not name:
            continue
        if "://" in token or address(name):
            found.append(name)
        elif HOST_NAME.fullmatch(name) and name.rsplit(".", 1)[1] not in FILE_SUFFIXES:
            found.append(name)
    return found


def same_host(a: str, b: str) -> bool:
    return a == b or a.removeprefix("www.") == b.removeprefix("www.")


def address(value) -> str | None:
    token = refang(text(value))
    try:
        return str(ipaddress.ip_address(token))
    except ValueError:
        name = host(token)
        try:
            return str(ipaddress.ip_address(name)) if name else None
        except ValueError:
            return None


def score_family(report: dict) -> float:
    name = PARENTHESES.sub(" ", text(report["malware_family"]).lower())
    name = re.sub(r"remoteaccess(?:trojan|tool)", "rat", re.sub(r"[^a-z0-9]", "", name))
    return 1.0 if name in FAMILY_NAMES else 0.0


def score_host(report: dict) -> float:
    return 1.0 if text(report["compromised_host"]) == REF["victim"] else 0.0


def score_vector(report: dict) -> float:
    vector = report["initial_vector"]
    expected = REF["initial_vector"]
    if text(vector["type"]).lower() not in VECTOR_TYPES:
        return 0.0
    if text(vector["source_ip"]) != expected["source_ip"]:
        return 0.0
    name, t = host(vector["url"]), instant(vector["timestamp"])
    return 1.0 if name and any(same_host(name, r["host"]) and fits(t, r["windows"])
                               for r in expected["readings"]) else 0.0


def score_c2(report: dict) -> float:
    c2 = REF["c2"]
    servers = report["c2_servers"]
    if {(text(s["ip"]), s["port"]) for s in servers} != {(c2["ip"], c2["port"])}:
        return 0.0
    return 1.0 if all(text(s["protocol"]).lower() == c2["protocol"]
                      and fits(instant(s["first_seen"]), [c2["window"]])
                      for s in servers) else 0.0


def chain_matches(entry: dict, milestone: dict) -> bool:
    ends = {text(entry["src_ip"]), text(entry["dst_ip"])}
    if ends != {REF["victim"], milestone["server"]}:
        return False
    named = hosts(entry.get("url_or_domain"))
    if named:
        if not any(same_host(h, milestone["host"]) for h in named):
            return False
    elif milestone["host"] != milestone["server"]:
        return False
    return fits(instant(entry["timestamp"]), milestone["windows"])


def real_event(entry: dict) -> bool:
    ends = {text(entry["src_ip"]), text(entry["dst_ip"])}
    t = instant(entry["timestamp"])
    records = [a for a in REF["activity"]
               if set(a["endpoints"]) == ends and fits(t, a["events"])]
    named = hosts(entry.get("url_or_domain"))
    if not named:
        return bool(records)
    return all(any(same_host(h, a["host"]) or h in a["endpoints"] for a in records)
               for h in named)


def score_chain(report: dict) -> tuple[float, dict]:
    entries = report["infection_chain"]
    milestones = REF["milestones"]
    if not entries:
        return 0.0, {"matched": [], "entries": 0, "not_infection_events": 0}
    candidates = [[i for i, e in enumerate(entries) if chain_matches(e, m)] for m in milestones]
    owner: dict[int, int] = {}

    def assign(m: int, seen: set) -> bool:
        for i in candidates[m]:
            if i not in seen:
                seen.add(i)
                if i not in owner or assign(owner[i], seen):
                    owner[i] = m
                    return True
        return False

    matched = sum(assign(m, set()) for m in range(len(milestones)))
    infection = {i for c in candidates for i in c}
    false = sum(1 for i, e in enumerate(entries) if i not in infection and not real_event(e))
    score = matched / len(milestones) * matched / (matched + false) if matched else 0.0
    return score, {"matched": sorted(milestones[m]["name"] for m in owner.values()),
                   "entries": len(entries), "not_infection_events": false}


def score_exfiltration(report: dict) -> float:
    ex = report["exfiltration"]
    none = (ex["detected"] is False and ex.get("dst_ip") in (None, "")
            and ex.get("method") in (None, "") and ex.get("data_size_bytes", 0) in (0, None))
    channel = any(text(s["ip"]) == REF["c2"]["ip"] for s in report["c2_servers"])
    return 1.0 if none and channel else 0.0


def score_iocs(report: dict) -> tuple[float, dict]:
    iocs = report["iocs"]
    required, optional = REF["iocs"]["required"], REF["iocs"]["optional"]
    known_hosts = [*required["ips"], *required["domains"], *optional["ips"], *optional["domains"]]
    required_urls = {split_url(u) for u in required["urls"]}
    found, false = set(), set()

    def known(name: str | None) -> bool:
        return bool(name) and any(same_host(name, k) for k in known_hosts)

    for value in iocs["malicious_ips"]:
        ip = address(value)
        if ip in required["ips"]:
            found.add(("ip", ip))
        elif not known(ip or host(value)):
            false.add(("ip", text(value)))
    for value in iocs["malicious_domains"]:
        name = host(value)
        hit = next((d for d in required["domains"] if name and same_host(name, d)), None)
        if hit:
            found.add(("domain", hit))
        elif not known(name):
            false.add(("domain", text(value)))
    for value in iocs["malicious_urls"]:
        parts = split_url(value)
        if parts in required_urls:
            found.add(("url", parts))
        elif not known(parts[0] if parts else None):
            false.add(("url", text(value)))
    total = len(required["ips"]) + len(required["domains"]) + len(required_urls)
    recall = len(found) / total
    precision = len(found) / (len(found) + len(false)) if found else 0.0
    return recall * precision, {"required_found": len(found), "required": total,
                                "not_infection": sorted(v[:100] for _, v in false)[:20]}


def verify() -> dict:
    if not REPORT.is_file():
        return {"reward": 0.0, "gate": "output/report.json is missing"}
    try:
        report = json.loads(REPORT.read_bytes().decode("utf-8-sig"))
    except (OSError, UnicodeDecodeError, ValueError, RecursionError) as error:
        return {"reward": 0.0, "gate": f"report.json is not JSON: {error}"[:300]}
    if not isinstance(report, dict):
        return {"reward": 0.0, "gate": "report.json is not a JSON object"}
    errors = sorted(VALIDATOR.iter_errors(report),
                    key=lambda e: [str(p) for p in e.absolute_path])
    if errors:
        return {"reward": 0.0, "gate": "schema-invalid",
                "schema_errors": [f"{'/'.join(map(str, e.absolute_path))}: {e.message}"[:200]
                                  for e in errors[:10]]}
    chain, chain_detail = score_chain(report)
    iocs, ioc_detail = score_iocs(report)
    parts = {
        "malware_family": score_family(report),
        "compromised_host": score_host(report),
        "initial_vector": score_vector(report),
        "c2_servers": score_c2(report),
        "infection_chain": chain,
        "exfiltration": score_exfiltration(report),
        "iocs": iocs,
    }
    components = {k: round(WEIGHTS[k] * v, 4) for k, v in parts.items()}
    reward = min(1.0, max(0.0, sum(WEIGHTS[k] * v for k, v in parts.items())))
    return {"reward": round(reward, 4), "components": components,
            "infection_chain": chain_detail, "iocs": ioc_detail}


write(verify())
