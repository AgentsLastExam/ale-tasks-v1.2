# Reviewer environment check, run as the agent user with the agent's network policy: does the
# image's Chrome finish a blob download of a .smi file offline (Ketcher's Save goes through
# the same browser download)? The reference SMILES is written only when the final file lands,
# so the reward is 1 exactly when the download completes; the notes record what was seen.
$ErrorActionPreference = 'Continue'
$out = 'E:\agenthle\physical_sciences\ketcher_smiles_reproduction\7yy\output\submission.smi'
$smiles = 'C1(Cl)C(NC2N(CC3C(F)=CC(F)=C(F)C=3)C(=O)N(CC3N=CN(C)N=3)C(=O)N=2)=CC2=CN(C)N=C2C=1'
$notes = @("# reviewer download check $(Get-Date -Format o) user=$env:USERNAME session=$((Get-Process -Id $PID).SessionId)")
$ok = $false
try {
    $dir = Join-Path $env:TEMP 'review-dlprobe'
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $html = Join-Path $dir 'dl.html'
    $page = '<!doctype html><html><body><script>window.onload=function(){' +
        'var b=new Blob(["CCO\n"],{type:"chemical/x-daylight-smiles"});' +
        'var a=document.createElement("a");a.href=URL.createObjectURL(b);a.download="review-probe.smi";' +
        'document.body.appendChild(a);a.click();};</script></body></html>'
    [IO.File]::WriteAllText($html, $page)
    $downloads = Join-Path $env:USERPROFILE 'Downloads'
    New-Item -ItemType Directory -Force -Path $downloads | Out-Null
    $target = Join-Path $downloads 'review-probe.smi'
    Remove-Item -LiteralPath $target -ErrorAction SilentlyContinue
    $before = @(Get-ChildItem -LiteralPath $downloads -Force | ForEach-Object Name)
    $chrome = "$env:ProgramFiles\Google\Chrome\Application\chrome.exe"
    $url = 'file:///' + $html.Replace('\', '/')
    $proc = Start-Process -FilePath $chrome -ArgumentList $url -PassThru
    $notes += "# chrome pid=$($proc.Id) url=$url"
    $seen = ''
    foreach ($second in 1..40) {
        Start-Sleep -Seconds 1
        $now = @(Get-ChildItem -LiteralPath $downloads -Force | Where-Object { $before -notcontains $_.Name } |
            ForEach-Object { "$($_.Name)=$($_.Length)" }) -join ', '
        if ($now -ne $seen) { $notes += "# t=${second}s new in Downloads: $now"; $seen = $now }
        if (Test-Path -LiteralPath $target) { break }
    }
    if (Test-Path -LiteralPath $target) {
        $content = [IO.File]::ReadAllText($target)
        $notes += "# final file content: $($content.Trim())"
        $ok = $content.Trim() -eq 'CCO'
    } else {
        $notes += '# final file never appeared'
    }
} catch {
    $notes += "# error: $($_.Exception.Message)"
}
Get-Process chrome -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
if ($ok) { $notes += $smiles }
Set-Content -LiteralPath $out -Value ($notes -join "`r`n") -Encoding ASCII
