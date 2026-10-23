$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'assets'
$target = 'C:\Users\User\equity_research_summary\tsla_fy2023'
foreach ($path in @('original_input\instruction.md', 'original_input\source_urls.txt', 'original_input\tsla_fy2023_financials.md', 'original_software\launch_calc.bat')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task input: $path" }
}
New-Item -ItemType Directory -Path $target, "$target\input", "$target\software" -Force | Out-Null
Get-ChildItem -LiteralPath "$source\original_input" -Force | Copy-Item -Destination "$target\input" -Recurse -Force
Get-ChildItem -LiteralPath "$source\original_software" -Force | Copy-Item -Destination "$target\software" -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
