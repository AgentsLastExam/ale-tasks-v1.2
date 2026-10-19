$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\physical_sciences\lenacapavir_sar_table2_extraction\table2'
$target = 'C:\Users\User\lenacapavir_sar_table2_extraction\table2'
foreach ($path in @('input\source_paper.pdf', 'software\Microsoft Edge.lnk', 'software\Visual Studio Code.lnk', 'software\python.bat')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task input: $path" }
}
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
