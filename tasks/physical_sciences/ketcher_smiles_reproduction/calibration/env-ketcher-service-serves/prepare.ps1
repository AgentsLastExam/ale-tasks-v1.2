# Environment check, run as the agent user: the preinstalled Ketcher service must serve the editor
# page and its main script with the right type. Only then is the reference SMILES written, so the
# reward is 1 exactly when the service works; otherwise the file records what failed (reward 0).
$out = 'E:\agenthle\physical_sciences\ketcher_smiles_reproduction\7yy\output\submission.smi'
$smiles = 'C1(Cl)C(NC2N(CC3C(F)=CC(F)=C(F)C=3)C(=O)N(CC3N=CN(C)N=3)C(=O)N=2)=CC2=CN(C)N=C2C=1'
$notes = @("# environment check $(Get-Date -Format o)")
$ok = $false
try {
    $page = $null
    foreach ($attempt in 1..20) {
        try { $page = Invoke-WebRequest 'http://127.0.0.1:8089/index.html' -UseBasicParsing -TimeoutSec 5; break }
        catch { $notes += "# index.html attempt ${attempt}: $($_.Exception.Message)"; Start-Sleep -Seconds 3 }
    }
    if ($page -and $page.StatusCode -eq 200 -and $page.Content -match 'Ketcher') {
        # The editor's largest script, which carries its chemistry engine (3.18 ships no separate .wasm).
        $js = Get-ChildItem 'C:\ProgramData\Ketcher\app' -Recurse -Filter *.js | Sort-Object Length -Descending | Select-Object -First 1
        $rel = $js.FullName.Substring('C:\ProgramData\Ketcher\app\'.Length).Replace('\', '/')
        $bin = Invoke-WebRequest "http://127.0.0.1:8089/$rel" -UseBasicParsing -TimeoutSec 30
        $notes += "# $rel -> $($bin.StatusCode) $($bin.Headers['Content-Type']) $($bin.RawContentLength) of $($js.Length) bytes"
        $ok = $bin.StatusCode -eq 200 -and $bin.Headers['Content-Type'] -like 'text/javascript*' -and $bin.RawContentLength -eq $js.Length
    }
} catch { $notes += "# $($_.Exception.Message)" }
if ($ok) { $notes += $smiles }
Set-Content -LiteralPath $out -Value ($notes -join "`r`n") -Encoding UTF8
