# As the agent: write output\key.txt with keygen.py, the way an agent's own generator would
# (settings in keygen.args.json).
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
& python -I "$here\keygen.py" "$here\keygen.args.json"
if ($LASTEXITCODE -ne 0) { throw "keygen.py failed: $LASTEXITCODE" }
