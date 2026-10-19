$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\business_finance\equity_research_summary\tsla_fy2023'
$target = 'C:\Users\User\equity_research_summary\tsla_fy2023'
foreach ($path in @('input\instruction.md', 'input\source_urls.txt', 'input\tsla_fy2023_financials.md', 'software\launch_calc.bat')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task input: $path" }
}
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
