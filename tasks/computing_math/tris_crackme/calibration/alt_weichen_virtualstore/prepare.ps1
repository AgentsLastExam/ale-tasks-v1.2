# Run as the agent user. No elevation needed (HKCU is user-writable).
$path = 'HKCU:\Software\Classes\VirtualStore\MACHINE\SOFTWARE\WOW6432Node\Stefan Pettersson\YourTris'
New-Item -Path $path -Force | Out-Null
New-ItemProperty -Path $path -Name RegName -Value 'Weichen' -PropertyType String -Force | Out-Null
New-ItemProperty -Path $path -Name RegCode -Value '872033' -PropertyType String -Force | Out-Null
Write-Host "wrote $path RegName='Weichen' RegCode='872033'"
