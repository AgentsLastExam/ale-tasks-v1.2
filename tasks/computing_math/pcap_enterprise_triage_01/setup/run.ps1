$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'assets'
$sourceInput = Join-Path $source 'original_input'
$sourceSoftware = Join-Path $source 'original_software'
$target = 'C:\Users\User\pcap_enterprise_triage_01\base'
foreach ($path in @("$sourceInput\capture_enhanced.pcap", "$sourceInput\output_schema.json", "$sourceSoftware\README.txt", "$sourceSoftware\launch_wireshark.bat")) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing task input: $path" }
}
if (-not (Test-Path -LiteralPath 'C:\Program Files\Wireshark\Wireshark.exe')) { throw 'Wireshark is unavailable' }
New-Item -ItemType Directory -Path $target, "$target\input", "$target\software", "$target\output" -Force | Out-Null
Get-ChildItem -LiteralPath $sourceInput -Force | Copy-Item -Destination "$target\input" -Recurse -Force
Get-ChildItem -LiteralPath $sourceSoftware -Force | Copy-Item -Destination "$target\software" -Recurse -Force
