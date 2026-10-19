$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\qm9_mmff94_forcefield_survey_1\base\output'
New-Item -ItemType Directory -Path $output -Force | Out-Null
Copy-Item -Path '.\assets\*' -Destination $output -Force
