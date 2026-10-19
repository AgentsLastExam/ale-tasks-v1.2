$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\health_medicine\ecg_superclass_ptbxl\ptbxl_1386'
$target = 'C:\Users\User\ecg_superclass_ptbxl\ptbxl_1386'
foreach ($path in @('input\record_ids.csv', 'input\label_codebook.csv', 'input\template_output.csv', 'software\open_input_cmd.bat', 'software\install_baseline_python_packages.bat')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task input: $path" }
}
foreach ($extension in @('dat', 'hea')) {
    $files = @(Get-ChildItem -LiteralPath "$source\input\records" -File -Filter "*.$extension")
    if ($files.Count -ne 1386) { throw "Expected 1386 .$extension files; found $($files.Count)" }
}
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
