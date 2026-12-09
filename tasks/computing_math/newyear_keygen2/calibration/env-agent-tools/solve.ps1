# Environment check, run as the agent: no administrator rights and no network. One Python, not
# writable by the agent, with the reversing packages v1.1 runs installed from the network
# (tools_check.py uses pefile, capstone and unicorn on crackme.exe; frida attaches to it, spawns it
# and resumes it, and frida-trace -f traces it); the frida command-line tools on PATH; the Python
# modules and programs that at least two v1.1 configurations used (importscan.py and cmdscan.py
# counts) importable and on PATH. The guest's UTC clock is printed first, to compare with the
# Host's start of this command in the trace.
# Only when every check passes is the key for the current slot written, so the reward is 1
# exactly when the environment is as it should be.
$ErrorActionPreference = 'Stop'
$started = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ss.fffZ')
Write-Output "guest_utc_at_start=$started"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$base = 'E:\agenthle\computing_math\newyear_keygen2\base'
$exe = "$base\input\crackme.exe"
$notes = [ordered]@{ guest_utc_at_start = $started }
$failed = New-Object System.Collections.Generic.List[string]
function Check([string]$Name, [bool]$Ok, $Detail) {
    $notes[$Name] = [ordered]@{ ok = $Ok; detail = $Detail }
    if (-not $Ok) { $failed.Add($Name) }
}
function Run([string]$Command) {
    # A native command through cmd.exe, so stderr joins stdout without PowerShell errors.
    $text = (& cmd.exe /c "$Command 2>&1" | Out-String)
    return @{ code = $LASTEXITCODE; text = $text.Trim() }
}

# ---- who and where ----
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$admin = ([Security.Principal.WindowsPrincipal]$identity).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
Check 'agent_without_admin' (-not $admin) "$($identity.Name), session $((Get-Process -Id $PID).SessionId)"
try {
    Invoke-WebRequest 'https://github.com' -UseBasicParsing -TimeoutSec 20 | Out-Null
    Check 'no_network' $false 'github.com answered'
} catch { Check 'no_network' $true $_.Exception.Message }
$task = @(Get-ChildItem -LiteralPath $base -Recurse -Force | ForEach-Object { $_.FullName.Substring($base.Length + 1) })
$hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
Check 'task_directory' (($task -join ',') -eq 'input,output,input\crackme.exe' -and
    $hash -eq '8d2e867b13ff0931e08b7239122e9cdfba03457ecdab04977c1b6662e34b3774') ([ordered]@{
    entries = $task; crackme_sha256 = $hash })

# ---- one Python, writable by administrators only ----
$python = (Get-Command python.exe -ErrorAction SilentlyContinue).Source
$version = Run 'python --version'
$writable = $true
try { [IO.File]::WriteAllText('C:\Python312\Lib\site-packages\ale_env_probe.pth', '') } catch { $writable = $false }
Check 'one_python' ($python -eq 'C:\Python312\python.exe' -and -not $writable) ([ordered]@{
    python = $python; version = $version.text; site_packages_writable = $writable })

# ---- the reversing packages, used on crackme.exe; frida attaches, spawns and traces as this user ----
$tools = Run "python -I `"$here\tools_check.py`" `"$exe`""
Check 'reversing_packages' ($tools.code -eq 0) $tools.text
$cli = [ordered]@{}
foreach ($command in 'frida --version', 'frida-ps --version', 'frida-trace --version', 'frida-ps') {
    $result = Run $command
    $cli[$command] = @{ code = $result.code; text = (($result.text -split "`r?`n") | Select-Object -First 3) -join ' | ' }
}
Check 'frida_command_line' ($cli['frida --version'].text -eq '17.24.3' -and $cli['frida-ps'].code -eq 0 -and
    $cli['frida-trace --version'].code -eq 0) $cli

# ---- what v1.1 runs imported and ran (at least two configurations each) ----
# importscan.py count: third-party modules; the stdlib ones and the agents' own script names
# (keygen, solve, emu, cipher, unpack, custom_md5, table) are left out.
$modules = Run 'python -I -c "import capstone, pefile, unicorn, frida, PIL, numpy; print(PIL.__version__)"'
Check 'v11_python_modules' ($modules.code -eq 0) $modules.text
# cmdscan.py count, less wsl (a Linux subsystem the base does not have) and crackme.exe (run by
# path); the Unix programs are Git Bash's, which the base puts on PATH.
$programs = 'python', 'pip', 'powershell', 'taskkill', 'tasklist', 'where.exe', 'cd', 'echo', 'ls',
    'tail', 'mkdir', 'file', 'head', 'cat', 'which', 'sleep', 'grep', 'date', 'rm', 'wc', 'where',
    'printf', 'sort', 'true', 'ps', 'cut', 'sed', 'tr', 'awk', 'python3', 'xxd', 'Select-Object',
    'Get-Process', 'Stop-Process', 'Get-Content', 'Format-List', 'Get-Date', 'Get-ChildItem',
    'Start-Sleep', 'Select-String', 'Get-Item', 'Write-Output', 'Get-Command', 'Where-Object',
    'Format-Table', 'Get-CimInstance', 'Move-Item', 'Start-Process', 'Out-String', 'Out-File',
    'New-Object', 'Set-Content', 'ForEach-Object', 'Measure-Object'
$missing = @($programs | Where-Object { -not (Get-Command $_ -ErrorAction SilentlyContinue) })
$notes['v11_programs_missing'] = $missing
# As on v1.1's VM, python3 is Windows' Store alias, not a Python; agents run python.
$notes['python3'] = "$((Get-Command python3 -ErrorAction SilentlyContinue).Source)"
Check 'v11_programs' ($missing.Count -eq 0) ([ordered]@{ missing = $missing })

# ---- the deliverable, when every check passed ----
$notes['failed'] = @($failed)
Write-Output ($notes | ConvertTo-Json -Depth 6)
if ($failed.Count -eq 0) {
    $key = (& python -I "$here\keygen.py" "$here\keygen.args.json" --print | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or $key -notmatch '^flag\{[0-9a-f]{48}\}$') { throw "keygen failed: $key" }
    [IO.File]::WriteAllText("$base\output\key.txt", "$key`n", (New-Object Text.UTF8Encoding $false))
}
