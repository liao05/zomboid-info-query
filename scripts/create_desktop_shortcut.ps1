$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$desktop = [Environment]::GetFolderPath('Desktop')
$newName = [string]::Concat([char]0x50f5,[char]0x6bc1,[char]0x4fe1,[char]0x606f,[char]0x67e5,[char]0x8be2,'.lnk')
$oldName = [string]::Concat([char]0x50f5,[char]0x5c38,[char]0x914d,[char]0x65b9,[char]0x67e5,[char]0x8be2,'.lnk')
$shortcutPath = Join-Path $desktop $newName
$oldPath = Join-Path $desktop $oldName
$target = Join-Path $project 'start_recipe_tool.bat'
$icon = Join-Path $project 'assets\recipe_mascot.ico'
if (-not (Test-Path $target)) { throw "Launcher not found: $target" }
if (-not (Test-Path $icon)) { throw "Icon not found: $icon" }
$wsh = New-Object -ComObject WScript.Shell
$link = $wsh.CreateShortcut($shortcutPath)
$link.TargetPath = $target
$link.WorkingDirectory = $project
$link.Description = [string]::Concat([char]0x542f,[char]0x52a8,[char]0x672c,[char]0x5730,[char]0x914d,[char]0x65b9,[char]0x67e5,[char]0x8be2,[char]0x9875,[char]0x9762)
$link.IconLocation = $icon
$link.Save()
if (Test-Path $oldPath) { Remove-Item -LiteralPath $oldPath }
Write-Output "Created: $shortcutPath"
Write-Output "Target: $target"
Write-Output "Icon: $icon"
