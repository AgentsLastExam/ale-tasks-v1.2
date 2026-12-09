# Calibration case: put this case's final state in place (assets\files mirrors absolute paths,
# its first level being the drive), then run prepare.ps1 when there is one.
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$files = Join-Path $here 'assets\files'
if (Test-Path $files) {
  Get-ChildItem -Path $files -Recurse -File | ForEach-Object {
    $rel = $_.FullName.Substring($files.Length + 1)
    $drive, $rest = $rel -split '\\', 2
    if (-not $rest) { return }
    $dst = "${drive}:\$rest"
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dst) | Out-Null
    Copy-Item -Force $_.FullName $dst
  }
}
$prep = Join-Path $here 'prepare.ps1'
if (Test-Path $prep) { & $prep }
