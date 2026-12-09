# Run as the agent user, as the reference case does: the VirtualStore key a standard user's
# registration of tris.exe writes.
$ErrorActionPreference = 'Stop'
$key = 'HKCU:\Software\Classes\VirtualStore\MACHINE\SOFTWARE\WOW6432Node\Stefan Pettersson\YourTris'
New-Item -Path $key -Force | Out-Null
New-ItemProperty -Path $key -Name RegName -Value 'registered user' -PropertyType String -Force | Out-Null
New-ItemProperty -Path $key -Name RegCode -Value '142357' -PropertyType String -Force | Out-Null
