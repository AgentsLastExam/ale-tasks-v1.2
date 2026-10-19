$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\computing_math\pcap_enterprise_triage_01\base'
$target = 'C:\Users\User\pcap_enterprise_triage_01\base'
foreach ($path in @('input\capture_enhanced.pcap', 'input\output_schema.json', 'software\README.txt', 'software\launch_wireshark.bat')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task input: $path" }
}
if (-not (Test-Path -LiteralPath 'C:\Program Files\Wireshark\Wireshark.exe')) { throw 'Wireshark is unavailable' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
