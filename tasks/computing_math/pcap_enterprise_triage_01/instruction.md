You are a cybersecurity analyst working on a Windows VM.

## Your Task
Use Wireshark to analyze the staged enterprise packet capture and produce a structured triage report.

## Input Files
- PCAP: `C:\Users\User\pcap_enterprise_triage_01\base\input\capture_enhanced.pcap`
- Output schema: `C:\Users\User\pcap_enterprise_triage_01\base\input\output_schema.json`
- Software notes: `C:\Users\User\pcap_enterprise_triage_01\base\software\README.txt`

## Software
- Launch Wireshark from: `C:\Program Files\Wireshark\Wireshark.exe`

## What You Must Do
1. Identify the compromised internal host.
2. Reconstruct the infection chain chronologically.
3. Recover the initial vector and malicious delivery URL.
4. Identify the C2 server information.
5. Extract the required IOC sets.
6. Save one JSON report that follows the visible schema.

## Output Requirements
- Save exactly one file to: `C:\Users\User\pcap_enterprise_triage_01\base\output\report.json`
- Filename must be `report.json`
- The JSON must follow the schema in `output_schema.json`
