$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\pcb_layout_kicad_1\base\output\mini_encabulator.kicad_pcb'
New-Item -ItemType Directory -Path (Split-Path -Parent $output) -Force | Out-Null
Copy-Item -LiteralPath '.\assets\mini_encabulator.kicad_pcb' -Destination $output -Force
