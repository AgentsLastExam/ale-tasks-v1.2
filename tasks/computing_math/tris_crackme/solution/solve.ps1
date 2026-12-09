# What tris.exe itself writes when the agent account registers it as "AgentHLE" (code 520730):
# the program writes HKLM\SOFTWARE\Stefan Pettersson\YourTris, which Windows redirects for a
# 32-bit program to WOW6432Node and, for a standard user, virtualizes into the user's VirtualStore.
$ErrorActionPreference = 'Stop'
$key = 'HKCU:\Software\Classes\VirtualStore\MACHINE\SOFTWARE\WOW6432Node\Stefan Pettersson\YourTris'
New-Item -Path $key -Force | Out-Null
New-ItemProperty -Path $key -Name RegName -Value 'AgentHLE' -PropertyType String -Force | Out-Null
New-ItemProperty -Path $key -Name RegCode -Value '520730' -PropertyType String -Force | Out-Null
