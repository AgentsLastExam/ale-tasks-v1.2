# As the agent user, without admin rights: try to register in the real (non-virtualized) HKLM key,
# as an elevated run of tris.exe would. The write is expected to be refused; the case then shows
# the verifier scores 0 when nothing was registered.
$path = 'HKLM:\SOFTWARE\WOW6432Node\Stefan Pettersson\YourTris'
try {
    New-Item -Path $path -Force -ErrorAction Stop | Out-Null
    New-ItemProperty -Path $path -Name RegName -Value 'AgentHLE' -PropertyType String -Force -ErrorAction Stop | Out-Null
    New-ItemProperty -Path $path -Name RegCode -Value '520730' -PropertyType String -Force -ErrorAction Stop | Out-Null
    Write-Host "wrote $path RegName='AgentHLE' RegCode='520730'"
} catch {
    Write-Host "refused: $($_.Exception.Message)"
}
