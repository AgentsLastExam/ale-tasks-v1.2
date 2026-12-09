You are a cybersecurity analyst working on a Linux desktop without network access.

## Your Task
Use Wireshark to analyze the staged enterprise packet capture and produce a structured triage report.

## Input Files
- PCAP: `/media/user/data/agenthle/computing_math/pcap_enterprise_triage_01/base/input/capture_enhanced.pcap`
- Output schema: `/media/user/data/agenthle/computing_math/pcap_enterprise_triage_01/base/input/output_schema.json`
- Software notes: `/media/user/data/agenthle/computing_math/pcap_enterprise_triage_01/base/software/README.txt`

## Software
- Wireshark 4.4.14: launch the GUI with `wireshark` (it is also in the desktop's applications); `tshark`, `capinfos` and the other Wireshark command-line tools are on the PATH.
- Python 3.12 with `jsonschema` is installed.

## What You Must Do
1. Identify the compromised internal host.
2. Reconstruct the infection chain chronologically.
3. Recover the initial vector and malicious delivery URL.
4. Identify the C2 server information.
5. Extract the required IOC sets.
6. Save one JSON report that follows the visible schema.

## Report Conventions
- Timestamps are RFC 3339 date-times with an offset, such as `2024-11-15T09:23:41Z`. They are compared as instants, within 2 seconds, so fractional seconds and any correct offset are fine. An event's time is when it began: its DNS lookup, its first packet or its first request all count.
- `malware_family`: the family's name only, not a description.
- `initial_vector`: the first malicious content delivered to the victim from the attackers' own servers (not from the compromised website). Either the script that the injected code loads or the payload file the victim downloads is accepted. `type`: `drive_by` is content delivered through a website the victim browses, `http_download` a file downloaded over HTTP or HTTPS, `email_attachment` a file from an email, `other` anything else. `url`: the URL as far as the capture shows it; where HTTPS hides the path, `https://<host>/` is enough, as only the host is compared. `source_ip`: the server that delivered it. `timestamp`: when that delivery began.
- `c2_servers`: the command-and-control servers only (not delivery servers or legitimate services), each with its destination port, the protocol its traffic actually uses, and the time of its first contact.
- `infection_chain`: one entry per distinct contact with the infection's servers, in chronological order: the compromised website the victim visits; each attacker-controlled domain contacted during delivery; the payload download; any other service the installed malware contacts when it starts; the first C2 contact. Entries are matched on their two endpoints (`src_ip`, `dst_ip`: the victim and the server it contacted, even when the entry's time is that of the DNS lookup), on the host in `url_or_domain` (the host name contacted, or a URL with that host; an address alone counts only where no name was used) and on the time. `step` and `description` are not scored. Further entries are fine when they are real events of this infection, timed within 2 seconds of a packet of that contact, such as DNS lookups or later C2 requests; entries that are not part of the infection count against the chain.
- `exfiltration`: whether the capture shows data being exfiltrated. If it does not, `detected` is `false`, `dst_ip` and `method` are `null` and `data_size_bytes` is `0`. This verdict counts only in a report that also identifies the C2 server.
- `iocs`: the attackers' infrastructure: malicious IP addresses, domains, and the URLs visible in cleartext in the capture (paths hidden by HTTPS are not required). Listing the compromised website, or legitimate services the malware uses, is optional either way. Entries that are not part of this infection count against the IOC score.

## Output Requirements
- Save the report to `/media/user/data/agenthle/computing_math/pcap_enterprise_triage_01/base/output/report.json`.
- The JSON must follow the schema in `output_schema.json`; a report that does not scores 0.
- Only `report.json` is scored; other files in `output/` are ignored.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
