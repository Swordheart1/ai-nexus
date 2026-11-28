# Create a Windows Desktop shortcut for AI Nexus with its custom flagship icon (assets\ai-nexus.ico)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$TargetBat = Join-Path $Root 'start.bat'
$IconFile = Join-Path $Root 'assets\ai-nexus.ico'
$Desktop = [Environment]::GetFolderPath('Desktop')
$ShortcutPath = Join-Path $Desktop 'AI Nexus.lnk'

$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = $TargetBat
$Shortcut.WorkingDirectory = $Root
$Shortcut.Description = 'AI Nexus - 跨平台 AI 协作中枢'
if (Test-Path $IconFile) {
    $Shortcut.IconLocation = "$IconFile,0"
}
$Shortcut.Save()
Write-Output "Created desktop shortcut with custom icon: $ShortcutPath"
