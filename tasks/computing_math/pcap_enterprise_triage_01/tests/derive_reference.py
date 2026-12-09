"""Derive assets/reference.json from the capture with TShark; the verifier only reads the result.

Run in the Task's environment image, which has TShark 4.4.14 (the verifier does not):

    python3 derive_reference.py <capture_enhanced.pcap> <reference.json>

Every value comes from the capture by the rules below, and the script stops if the capture
does not have the shape they assume.

- The 94,999 synthetic background frames all come from one MAC address (5a:03:f7:40:39:85)
  and never touch the infection's addresses or names; the other 16,931 frames are the real
  incident. Only real frames are used.
- Victim and C2: the real HTTP requests whose User-Agent is NetSupport Manager's. Their single
  source is the victim, their single destination address and port the C2 server; they are
  cleartext HTTP on TCP 443, so the protocol is http. The C2 window runs from the victim's
  first SYN to the server to its first POST.
- Delivery server: the only server that sends the victim more than 1 MB over one connection.
  Each such connection is a payload download, its window from its SYN to its first segment
  over 1,000 bytes from the server. The delivery domains are the names the victim's DNS
  answers or TLS server names tie to that address; each one's first contact runs from its
  DNS query to the first TLS ClientHello naming it.
- Compromised site: the one real connection the victim opens before it looks up any delivery
  domain; its window runs from its DNS query to its ClientHello.
- Post-install lookup: the victim's real cleartext HTTP requests that do not go to the C2
  server (a geolocation check); window from the name's DNS query to the first request.
- Activity: every real connection between the victim and an infection address (its TLS
  server name or HTTP host, else the address) and every DNS transaction for an infection
  name, each with the instants of its packet-level events: for a connection its SYNs and data
  segments (ClientHellos and HTTP requests and responses are data segments; bare ACKs and FINs
  are not), for a DNS name the victim's queries and their responses. Events less than SPAN_GAP
  (1 s) apart are stored as one span; a tolerance of at least half that around the spans then
  accepts exactly the times that near an event. A chain entry timed near an event of one of
  these records is a real event of the infection.
- IOCs: required are the delivery and C2 addresses, the delivery domains and the cleartext
  URLs sent to the C2 server; optional are the compromised site, the post-install lookup's
  name, its parent domain and its addresses, and URLs on any of these hosts.
- Exfiltration: none. The only client data to a non-delivery server outside the geolocation
  check is the C2 POSTs, recorded here for reference.

Times are UNIX epoch seconds as TShark prints them (microsecond precision), with UTC strings
beside them for reading.
"""

import collections
import hashlib
import ipaddress
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKGROUND_MAC = "5a:03:f7:40:39:85"
FIELDS = [
    "frame.number", "frame.time_epoch", "eth.src", "ip.src", "ip.dst", "tcp.stream",
    "tcp.srcport", "tcp.dstport", "tcp.flags.syn", "tcp.flags.ack", "tcp.len", "udp.srcport",
    "dns.flags.response", "dns.qry.name", "dns.a", "tls.handshake.type",
    "tls.handshake.extensions_server_name", "http.request.method", "http.host",
    "http.request.full_uri", "http.user_agent",
]
BULK_CONNECTION = 1_000_000
BULK_SEGMENT = 1000
SPAN_GAP = 1.0


def tshark(pcap: Path, display_filter: str) -> list[dict]:
    command = ["tshark", "-n", "-r", str(pcap), "-Y", display_filter, "-T", "fields",
               "-E", "separator=/t", "-E", "aggregator=,", "-E", "occurrence=a"]
    for field in FIELDS:
        command += ["-e", field]
    out = subprocess.run(command, check=True, capture_output=True, text=True).stdout
    rows = []
    for line in out.splitlines():
        rows.append(dict(zip(FIELDS, line.split("\t"))))
    return rows


def true(value: str) -> bool:
    """TShark 4.4 prints booleans as True/False (earlier versions as 1/0)."""
    return value in ("True", "1")


def utc(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def window(lo: float, hi: float) -> dict:
    assert lo <= hi, (lo, hi)
    return {"from": lo, "to": hi, "from_utc": utc(lo), "to_utc": utc(hi)}


def spans(instants) -> list[dict]:
    """Instants merged into windows wherever consecutive ones are less than SPAN_GAP apart."""
    merged: list[list[float]] = []
    for t in sorted(instants):
        if merged and t - merged[-1][1] < SPAN_GAP:
            merged[-1][1] = t
        else:
            merged.append([t, t])
    return [window(lo, hi) for lo, hi in merged]


def one(values, what):
    values = set(values)
    assert len(values) == 1, (what, values)
    return values.pop()


def main() -> None:
    pcap, out = Path(sys.argv[1]), Path(sys.argv[2])
    version = subprocess.run(["tshark", "-v"], check=True, capture_output=True,
                             text=True).stdout.splitlines()[0]
    real = tshark(pcap, f"!(eth.src == {BACKGROUND_MAC})")
    background = tshark(pcap, f"eth.src == {BACKGROUND_MAC}")
    assert (len(real), len(background)) == (16931, 94999), (len(real), len(background))
    for row in real:
        row["t"] = float(row["frame.time_epoch"])

    # Victim and C2: NetSupport Manager's HTTP requests.
    rat = [r for r in real if r["http.user_agent"].startswith("NetSupport Manager")]
    victim = one((r["ip.src"] for r in rat), "victim")
    c2_ip = one((r["ip.dst"] for r in rat), "C2 address")
    c2_port = int(one((r["tcp.dstport"] for r in rat), "C2 port"))
    assert all(r["http.request.method"] for r in rat)
    c2_urls = sorted({r["http.request.full_uri"] for r in rat})
    first_post = min(r["t"] for r in rat)
    syns = [r for r in real if true(r["tcp.flags.syn"]) and not true(r["tcp.flags.ack"])
            and r["ip.src"] == victim]
    c2_syn = min(r["t"] for r in syns if r["ip.dst"] == c2_ip)
    c2_posts = len([r for r in rat if r["http.request.method"] == "POST"])
    c2_client_bytes = sum(int(r["tcp.len"] or 0) for r in real
                          if r["ip.src"] == victim and r["ip.dst"] == c2_ip)

    # DNS transactions of the victim (real frames only).
    dns_server = one((r["ip.dst"] for r in real if r["udp.srcport"] and r["ip.src"] == victim
                      and r["dns.qry.name"] and not true(r["dns.flags.response"])), "DNS server")
    queries, answers = {}, collections.defaultdict(set)
    dns_events = collections.defaultdict(list)
    for r in real:
        name = r["dns.qry.name"]
        if not name:
            continue
        if not true(r["dns.flags.response"]) and r["ip.src"] == victim:
            queries.setdefault(name, r["t"])
            dns_events[name].append(r["t"])
        elif true(r["dns.flags.response"]) and r["ip.dst"] == victim:
            dns_events[name].append(r["t"])
            answers[name].update(a for a in r["dns.a"].split(",") if a)

    # Connections of the victim: first and last packet, SYN, names, first request, bytes.
    streams = {}
    for r in real:
        if not r["tcp.stream"]:
            continue
        s = streams.setdefault(r["tcp.stream"], {
            "client": None, "server": None, "port": None, "first": r["t"], "syn": None,
            "names": set(), "hello": None, "request": None, "down": 0, "bulk": None, "events": []})
        if true(r["tcp.flags.syn"]) or int(r["tcp.len"] or 0) > 0:
            s["events"].append(r["t"])
        if true(r["tcp.flags.syn"]) and not true(r["tcp.flags.ack"]):
            s["client"], s["server"], s["port"] = r["ip.src"], r["ip.dst"], int(r["tcp.dstport"])
            s["syn"] = s["syn"] or r["t"]
        sni = r["tls.handshake.extensions_server_name"]
        if sni:
            s["names"].add(sni.lower())
            s["hello"] = s["hello"] or r["t"]
        if r["http.request.method"]:
            s["names"].add(r["http.host"].lower())
            s["request"] = s["request"] or r["t"]
        if r["ip.dst"] == victim and r["tcp.len"]:
            s["down"] += int(r["tcp.len"])
            if int(r["tcp.len"]) > BULK_SEGMENT and s["bulk"] is None:
                s["bulk"] = r["t"]
    streams = {k: s for k, s in streams.items() if s["client"] == victim and s["syn"]}
    for s in streams.values():
        assert len(s["names"]) <= 1, s
        s["name"] = next(iter(s["names"]), s["server"])
        s["start"] = s["hello"] or s["request"]

    # Delivery server and payload downloads.
    downloads = sorted((s for s in streams.values() if s["down"] > BULK_CONNECTION),
                       key=lambda s: s["syn"])
    delivery_ip = one((s["server"] for s in downloads), "delivery server")
    delivery_names = sorted({n for n, a in answers.items() if delivery_ip in a}
                            | {s["name"] for s in streams.values() if s["server"] == delivery_ip})
    assert len(delivery_names) >= 2, delivery_names
    payload_names = {s["name"] for s in downloads}
    payload_name = one(payload_names, "payload host")

    def first_contact(name: str) -> dict:
        hello = min(s["start"] for s in streams.values() if s["name"] == name)
        return window(min(queries[name], hello), hello)

    # Compromised site: the connection opened before any delivery domain is looked up.
    first_delivery_lookup = min(queries[n] for n in delivery_names)
    before = [s for s in streams.values() if s["syn"] < first_delivery_lookup]
    site = one((s["name"] for s in before), "compromised site")
    site_ip = one((s["server"] for s in before), "compromised site address")

    # Post-install lookup: cleartext HTTP from the victim not to the C2 server.
    others = [r for r in real if r["http.request.method"] and r["ip.src"] == victim
              and r["ip.dst"] != c2_ip]
    lookup = one((r["http.host"].lower() for r in others), "post-install lookup")
    lookup_ips = sorted({r["ip.dst"] for r in others})
    lookup_urls = sorted({r["http.request.full_uri"] for r in others})
    lookup_window = window(queries[lookup], min(r["t"] for r in others))

    infection_ips = {site_ip, delivery_ip, c2_ip, *lookup_ips}
    infection_names = {site, lookup, *delivery_names}
    for r in background:
        assert r["ip.src"] not in infection_ips and r["ip.dst"] not in infection_ips, r
        assert r["dns.qry.name"].lower() not in infection_names, r

    milestones = [{"name": "compromised site", "host": site, "server": site_ip,
                   "windows": [first_contact(site)]}]
    for name in delivery_names:
        milestones.append({"name": f"delivery domain {name}", "host": name,
                           "server": delivery_ip, "windows": [first_contact(name)]})
    payload_windows = [window(s["syn"], s["bulk"]) for s in downloads]
    milestones.append({"name": "payload download", "host": payload_name, "server": delivery_ip,
                       "windows": payload_windows})
    milestones.append({"name": "post-install lookup", "host": lookup,
                       "server": one(lookup_ips, "lookup address"), "windows": [lookup_window]})
    milestones.append({"name": "first C2 contact", "host": c2_ip, "server": c2_ip,
                       "windows": [window(c2_syn, first_post)]})

    activity = []
    for s in sorted(streams.values(), key=lambda s: s["first"]):
        if s["server"] in infection_ips:
            activity.append({"kind": "connection", "endpoints": [victim, s["server"]],
                             "host": s["name"], "events": spans(s["events"])})
    for name in sorted(infection_names, key=lambda n: queries[n]):
        activity.append({"kind": "dns", "endpoints": [victim, dns_server], "host": name,
                         "events": spans(dns_events[name])})

    # The loader script is the injected page's fetch from the delivery domain that serves no
    # payload; a payload download is one of the bulk downloads.
    loader = one((n for n in delivery_names if n != payload_name), "loader host")
    parent = ".".join(lookup.split(".")[-2:])
    reference = {
        "source": {
            "capture_sha256": hashlib.sha256(pcap.read_bytes()).hexdigest(),
            "tshark": version,
            "real_frames": len(real),
            "background_frames": len(background),
        },
        "victim": victim,
        "dns_server": dns_server,
        "initial_vector": {
            "source_ip": delivery_ip,
            "readings": [
                {"name": "loader script", "host": loader, "windows": [first_contact(loader)]},
                {"name": "payload download", "host": payload_name, "windows": payload_windows},
            ],
        },
        "c2": {"ip": c2_ip, "port": c2_port, "protocol": "http",
               "window": window(c2_syn, first_post)},
        "milestones": milestones,
        "activity": activity,
        "iocs": {
            "required": {"ips": sorted({delivery_ip, c2_ip}), "domains": delivery_names,
                         "urls": c2_urls},
            "optional": {"ips": sorted({site_ip, *lookup_ips, *answers[lookup]}),
                         "domains": sorted({site, lookup, parent}), "urls": lookup_urls},
        },
        "exfiltration": {"detected": False, "c2_posts": c2_posts,
                         "c2_client_bytes": c2_client_bytes},
    }
    for ip in reference["iocs"]["required"]["ips"] + reference["iocs"]["optional"]["ips"]:
        ipaddress.ip_address(ip)
    out.write_text(json.dumps(reference, indent=1) + "\n")
    print(json.dumps({"victim": victim, "c2": [c2_ip, c2_port], "delivery": delivery_ip,
                      "delivery_names": delivery_names, "site": [site, site_ip],
                      "lookup": [lookup, lookup_ips], "payload_windows": payload_windows},
                     indent=1))


if __name__ == "__main__":
    main()
