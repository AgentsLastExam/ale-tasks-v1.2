$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\microdicom_nih_cxr_reader_adjudication\base\output'
New-Item -ItemType Directory -Path $output -Force | Out-Null
Copy-Item -Path '.\assets\*.tsv' -Destination $output -Force
