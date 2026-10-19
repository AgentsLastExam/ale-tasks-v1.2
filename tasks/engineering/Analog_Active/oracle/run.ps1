$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\Analog_Active\Analog_Active_v1\output'
New-Item -ItemType Directory -Path $output -Force | Out-Null
Copy-Item -LiteralPath '.\assets\circuit.asc', '.\assets\circuit.raw', '.\assets\schematic_screenshot.png' -Destination $output -Force
