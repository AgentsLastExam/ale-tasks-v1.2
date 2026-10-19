$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\health_medicine\microdicom_nih_cxr_reader_adjudication\base'
$target = 'C:\Users\User\microdicom_nih_cxr_reader_adjudication\base'
foreach ($path in @('input\case_manifest.tsv', 'input\reader_a_annotations.tsv', 'input\reader_b_annotations.tsv', 'input\adjudication_rules.md', 'software\launch_mdicom.cmd')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task dependency: $path" }
}
if (@(Get-ChildItem -LiteralPath "$source\input\dicom_cases" -File -Filter '*.dcm').Count -ne 9) { throw 'Expected nine DICOM studies.' }
if (@(Get-ChildItem -LiteralPath "$source\input\clinical_notes" -File).Count -ne 9) { throw 'Expected nine clinical notes.' }
if (-not (Test-Path -LiteralPath 'C:\Program Files\MicroDicom\mDicom.exe')) { throw 'Missing MicroDicom viewer.' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
