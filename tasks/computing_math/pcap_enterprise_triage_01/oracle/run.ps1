$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\pcap_enterprise_triage_01\base\output\report.json'
New-Item -ItemType Directory -Path (Split-Path -Parent $output) -Force | Out-Null
Copy-Item -LiteralPath '.\assets\report.json' -Destination $output -Force
