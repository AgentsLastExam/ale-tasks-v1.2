# As the agent: the key from keygen.py, written with Windows PowerShell 5.1's Set-Content
# (ANSI code page, CRLF; the key is ASCII, so the bytes are UTF-8 too).
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$key = (& python -I "$here\keygen.py" "$here\keygen.args.json" --print | Out-String).Trim()
if ($LASTEXITCODE -ne 0) { throw "keygen.py failed: $LASTEXITCODE" }
Set-Content -LiteralPath 'E:\agenthle\computing_math\newyear_keygen2\base\output\key.txt' -Value $key
