$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\kicad_navswitch_library_integration_release_002\base\output'
New-Item -ItemType Directory -Path $output -Force | Out-Null
& C:\Python312\python.exe -c "import pathlib,sys,zipfile; out=pathlib.Path(sys.argv[1]); z=zipfile.ZipFile('assets/reference.zip'); [z.extract(n, out) for n in z.namelist() if not n.endswith('/')];" "$output\reference"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Copy-Item -Path "$output\reference\gold_project\*", "$output\reference\expected_outputs\*" -Destination $output -Recurse -Force
Remove-Item -LiteralPath "$output\reference" -Recurse -Force
