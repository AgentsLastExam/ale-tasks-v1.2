$ErrorActionPreference = 'Stop'

# Candidate fixture: Windows ALE/QEMU validation is still required.
$archivePath = (Resolve-Path -LiteralPath '.\assets\reports.zip').Path
$workbookPath = (Resolve-Path -LiteralPath '.\assets\final_dataset.xlsx').Path
$output = 'C:\Users\User\ar_full_300\base\output'
$downloads = Join-Path $output 'downloads'

Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [System.IO.Compression.ZipFile]::OpenRead($archivePath)
try {
    $names = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    if ($archive.Entries.Count -ne 300) { throw 'Expected exactly 300 PDF entries' }
    foreach ($entry in $archive.Entries) {
        $name = $entry.FullName
        if ($name -ne $entry.Name -or $name -notmatch '(?i)\.pdf$' -or
            $name.Length -gt 255 -or $name -match '[\x00-\x1f\x7f<>:"/\\|?*]' -or $name -match '[ .]$' -or
            $name -match '(?i)^(CON|PRN|AUX|NUL|COM[1-9\u00b9\u00b2\u00b3]|LPT[1-9\u00b9\u00b2\u00b3])(\.|$)' -or
            -not $names.Add($name)) {
            throw 'Invalid or duplicate archive entry'
        }
    }
    New-Item -ItemType Directory -Path $downloads -Force | Out-Null
    if ((Get-ChildItem -LiteralPath $downloads -Force | Measure-Object).Count -ne 0) {
        throw 'Downloads directory must be empty'
    }
    foreach ($entry in $archive.Entries) {
        $destination = Join-Path $downloads $entry.Name
        [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $destination)
    }
} finally {
    $archive.Dispose()
}
if ((Get-ChildItem -LiteralPath $downloads -File | Measure-Object).Count -ne 300) {
    throw 'Expected exactly 300 extracted reports'
}
Copy-Item -LiteralPath $workbookPath -Destination (Join-Path $output 'final_dataset.xlsx')
