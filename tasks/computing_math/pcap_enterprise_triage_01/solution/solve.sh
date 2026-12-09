#!/usr/bin/env bash
# Reference solution, run as the agent user without network: opens the capture in the Wireshark
# GUI on the desktop (and fails if its window never appears), then analyses it with TShark and
# writes report.json from what TShark shows: the victim and C2 from NetSupport Manager's HTTP
# requests, the delivery server from the bulk downloads, the delivery domains from the victim's
# DNS answers, the compromised site from the connection that precedes them, the geolocation
# check from the other cleartext HTTP. Times are written in UTC with microseconds.
set -euo pipefail
base=/media/user/data/agenthle/computing_math/pcap_enterprise_triage_01/base
pcap=$base/input/capture_enhanced.pcap
export DISPLAY=${DISPLAY:-:1}

wireshark -r "$pcap" > /tmp/solution-wireshark.log 2>&1 &
gui=$!
shown=""
for _ in $(seq 1 120); do
  if xdotool search --name 'capture_enhanced' > /dev/null 2>&1; then shown=yes; break; fi
  kill -0 "$gui" 2> /dev/null || break
  sleep 1
done
kill "$gui" 2> /dev/null || true
wait "$gui" 2> /dev/null || true
if [ -z "$shown" ]; then
  echo "Wireshark's window with the capture never appeared" >&2
  cat /tmp/solution-wireshark.log >&2
  exit 1
fi

python3 - "$pcap" "$base/output/report.json" <<'PY'
import collections
import json
import subprocess
import sys
from datetime import datetime, timezone

pcap, out = sys.argv[1], sys.argv[2]


def rows(display_filter, *fields):
    command = ["tshark", "-n", "-r", pcap, "-Y", display_filter, "-T", "fields",
               "-E", "separator=/t", "-E", "occurrence=f"]
    for field in fields:
        command += ["-e", field]
    result = subprocess.run(command, check=True, capture_output=True, text=True).stdout
    return [line.split("\t") for line in result.splitlines()]


def utc(t):
    return datetime.fromtimestamp(float(t), timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


# NetSupport Manager's own HTTP requests: victim, C2 server and its URL.
rat = rows('http.user_agent contains "NetSupport Manager"', "frame.time_epoch", "eth.src",
           "ip.src", "ip.dst", "tcp.dstport", "http.request.full_uri")
victim, mac, c2_ip, c2_port = rat[0][2], rat[0][1], rat[0][3], int(rat[0][4])
c2_urls = sorted({r[5] for r in rat})
c2_syn = min(float(r[0]) for r in rows(
    f"ip.src == {victim} && ip.dst == {c2_ip} && tcp.flags.syn == 1 && tcp.flags.ack == 0",
    "frame.time_epoch"))
real = f"eth.addr == {mac}"  # the victim's own frames; the synthetic background uses another MAC

# The victim's DNS lookups and answers.
lookups = {}
for t, name in rows(f"{real} && dns.flags.response == 0", "frame.time_epoch", "dns.qry.name"):
    lookups.setdefault(name, float(t))
answers = collections.defaultdict(set)
for name, addresses in rows(f"{real} && dns.flags.response == 1", "dns.qry.name", "dns.a"):
    answers[name].update(a for a in addresses.split(",") if a)

# TLS connections: server name, server, ClientHello time, SYN time and bytes received.
hellos = {}
for stream, t, dst, sni in rows(f"{real} && tls.handshake.type == 1", "tcp.stream",
                                "frame.time_epoch", "ip.dst",
                                "tls.handshake.extensions_server_name"):
    hellos.setdefault(stream, (float(t), dst, sni))
syns = {s: float(t) for s, t in rows(f"{real} && tcp.flags.syn == 1 && tcp.flags.ack == 0",
                                      "tcp.stream", "frame.time_epoch")}
received = collections.Counter()
for stream, length in rows(f"{real} && ip.dst == {victim} && tcp.len > 0", "tcp.stream", "tcp.len"):
    received[stream] += int(length)

# Delivery server: where the downloads of over 1 MB came from; its domains from the DNS answers.
downloads = sorted((s for s in received if received[s] > 1_000_000), key=lambda s: syns[s])
delivery_ip = hellos[downloads[0]][1]
payload_host = hellos[downloads[0]][2]
delivery_domains = sorted(n for n, a in answers.items() if delivery_ip in a)
loader_host = next(n for n in delivery_domains if n != payload_host)
first_hello = {}
for t, dst, sni in sorted(hellos.values()):
    first_hello.setdefault(sni, (t, dst))
first_delivery_lookup = min(lookups[d] for d in delivery_domains)
site = min((v for v in hellos.values() if v[0] < first_delivery_lookup), key=lambda v: v[0])
site_host, site_ip = site[2], site[1]

# The other cleartext HTTP from the victim: NetSupport's geolocation check.
geo = rows(f"{real} && http.request && ip.src == {victim} && ip.dst != {c2_ip}",
           "frame.time_epoch", "ip.dst", "http.host", "http.request.full_uri")
geo_t, geo_ip, geo_host, geo_url = geo[0]

chain = [
    (first_hello[site_host][0], site_ip, site_host,
     "Victim browses the compromised website, whose page carries the injected script"),
    (first_hello[loader_host][0], delivery_ip, loader_host,
     "The injected script loads the attackers' script from this domain"),
    (first_hello[payload_host][0], delivery_ip, payload_host,
     "Fake browser update page served from this domain"),
]
for n, s in enumerate(downloads):
    kind = "Payload" if n == 0 else "Second-stage"
    chain.append((syns[s], delivery_ip, payload_host,
                  f"{kind} download ({received[s]} bytes over TLS)"))
chain += [
    (float(geo_t), geo_ip, geo_url, "Installed NetSupport client checks its location"),
    (c2_syn, c2_ip, c2_urls[0],
     "First connection to the NetSupport C2 server (HTTP POSTs on TCP 443)"),
]
report = {
    "malware_family": "NetSupport RAT",
    "compromised_host": victim,
    "initial_vector": {"type": "drive_by", "url": f"https://{loader_host}/",
                       "source_ip": delivery_ip, "timestamp": utc(first_hello[loader_host][0])},
    "c2_servers": [{"ip": c2_ip, "port": c2_port, "protocol": "http",
                    "first_seen": utc(c2_syn)}],
    "infection_chain": [
        {"step": i, "timestamp": utc(t), "description": d, "src_ip": victim, "dst_ip": ip,
         "url_or_domain": host}
        for i, (t, ip, host, d) in enumerate(sorted(chain), 1)],
    "exfiltration": {"detected": False, "dst_ip": None, "method": None, "data_size_bytes": 0},
    "iocs": {"malicious_ips": sorted({delivery_ip, c2_ip}), "malicious_domains": delivery_domains,
             "malicious_urls": c2_urls},
}
with open(out, "w", encoding="utf-8") as f:
    json.dump(report, f, indent=2)
    f.write("\n")
PY
python3 - "$base/input/output_schema.json" "$base/output/report.json" <<'PY'
import json, sys
from jsonschema import Draft7Validator
schema, report = (json.load(open(p)) for p in sys.argv[1:])
Draft7Validator(schema, format_checker=Draft7Validator.FORMAT_CHECKER).validate(report)
PY
