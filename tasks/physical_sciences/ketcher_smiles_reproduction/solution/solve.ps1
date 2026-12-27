$ErrorActionPreference = 'Stop'
$output = 'E:\agenthle\physical_sciences\ketcher_smiles_reproduction\7yy\output'
$editor = 'http://127.0.0.1:8089/index.html'
$reference = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'assets\reference.smi')).Trim()
$expression = @'
(async (input) => {
    while (!window.ketcher) await new Promise(resolve => setTimeout(resolve, 100));
    const editor = window.ketcher;
    await editor.setMolecule(input);
    return {smiles: await editor.getSmiles(), ket: await editor.getKet()};
})
'@
$expression += '(' + (ConvertTo-Json -InputObject $reference -Compress) + ')'
$chrome = "$env:ProgramFiles\Google\Chrome\Application\chrome.exe"
$profileDir = Join-Path $env:TEMP ('ketcher-' + [Guid]::NewGuid())
$portFile = Join-Path $profileDir 'DevToolsActivePort'
$socket = [Net.WebSockets.ClientWebSocket]::new()
$deadline = [Threading.CancellationTokenSource]::new(180000)
$browser = Start-Process -FilePath $chrome -PassThru -ArgumentList @(
    '--headless', '--no-first-run', '--remote-debugging-port=0', "--user-data-dir=`"$profileDir`"", $editor
)
try {
    do {
        Start-Sleep -Milliseconds 200
        $deadline.Token.ThrowIfCancellationRequested()
        if (Test-Path $portFile) {
            $port = Get-Content $portFile -TotalCount 1
            $tabs = Invoke-RestMethod "http://127.0.0.1:$port/json/list" -TimeoutSec 5
            $tab = $tabs | Where-Object { $_.type -eq 'page' -and $_.url -like "$editor*" } | Select-Object -First 1
        }
    } until ($tab)
    $socket.ConnectAsync([Uri]$tab.webSocketDebuggerUrl, $deadline.Token).GetAwaiter().GetResult()
    $command = @{
        id = 1
        method = 'Runtime.evaluate'
        params = @{ expression = $expression; awaitPromise = $true; returnByValue = $true }
    } | ConvertTo-Json -Depth 4 -Compress
    $request = [ArraySegment[byte]]::new([Text.Encoding]::UTF8.GetBytes($command))
    $socket.SendAsync($request, [Net.WebSockets.WebSocketMessageType]::Text, $true, $deadline.Token).GetAwaiter().GetResult()
    $buffer = [ArraySegment[byte]]::new([byte[]]::new(16384))
    do {
        $response = [IO.MemoryStream]::new()
        do {
            $part = $socket.ReceiveAsync($buffer, $deadline.Token).GetAwaiter().GetResult()
            if ($part.MessageType -ne 'Text') { throw 'Ketcher browser disconnected' }
            $response.Write($buffer.Array, 0, $part.Count)
        } until ($part.EndOfMessage)
        $reply = ConvertFrom-Json ([Text.Encoding]::UTF8.GetString($response.ToArray()))
        $response.Dispose()
    } until ($reply.id -eq 1)
    $exports = $reply.result.result.value
    if (-not $exports.smiles -or -not $exports.ket) { throw 'Ketcher did not return both formats' }
    [IO.File]::WriteAllText((Join-Path $output 'submission.smi'), $exports.smiles)
    [IO.File]::WriteAllText((Join-Path $output 'submission.ket'), $exports.ket)
} finally {
    $socket.Dispose()
    $deadline.Dispose()
    if (-not $browser.HasExited) { $browser.Kill() }
}
