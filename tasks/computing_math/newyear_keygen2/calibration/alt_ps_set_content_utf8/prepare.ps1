# As the agent: the key from keygen.py, written with Windows PowerShell 5.1's Set-Content -Encoding UTF8
# (a UTF-8 byte-order mark, then the key and CRLF).
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$key = (& python -I "$here\keygen.py" "$here\keygen.args.json" --print | Out-String).Trim()
if ($LASTEXITCODE -ne 0) { throw "keygen.py failed: $LASTEXITCODE" }
Set-Content -LiteralPath 'E:\agenthle\computing_math\newyear_keygen2\base\output\key.txt' -Value $key -Encoding UTF8
