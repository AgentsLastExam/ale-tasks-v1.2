# Run as the agent user. No elevation needed (HKCU is user-writable).
$path = 'HKCU:\Software\Classes\VirtualStore\MACHINE\SOFTWARE\WOW6432Node\Stefan Pettersson\YourTris'
New-Item -Path $path -Force | Out-Null
New-ItemProperty -Path $path -Name RegName -Value 'A' -PropertyType String -Force | Out-Null
New-ItemProperty -Path $path -Name RegCode -Value '65' -PropertyType String -Force | Out-Null
Write-Host "wrote $path RegName='A' RegCode='65'"
