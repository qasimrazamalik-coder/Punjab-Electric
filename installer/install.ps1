param(
  [switch]$DesktopShortcut,
  [string]$InstallRoot = "$env:LOCALAPPDATA\Programs\PunjabElectric"
)

$ErrorActionPreference = "Stop"
$AppName = "Punjab Electric"
$AppId = "PunjabElectric"
$Version = "1.3.0"
$SourceApp = Join-Path $PSScriptRoot "app"

if (-not (Test-Path $SourceApp)) {
  throw "Installer package is missing the app folder: $SourceApp"
}

New-Item -ItemType Directory -Force -Path $InstallRoot | Out-Null
Copy-Item -Path (Join-Path $SourceApp "*") -Destination $InstallRoot -Recurse -Force

$ExePath = Join-Path $InstallRoot "PunjabElectric.exe"
$UninstallScript = Join-Path $InstallRoot "uninstall.ps1"
Copy-Item -Path (Join-Path $PSScriptRoot "uninstall.ps1") -Destination $UninstallScript -Force

$shell = New-Object -ComObject WScript.Shell
$startMenuDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Punjab Electric"
New-Item -ItemType Directory -Force -Path $startMenuDir | Out-Null
$startShortcut = $shell.CreateShortcut((Join-Path $startMenuDir "Punjab Electric.lnk"))
$startShortcut.TargetPath = $ExePath
$startShortcut.WorkingDirectory = $InstallRoot
$startShortcut.Description = "Punjab Electric"
$startShortcut.Save()

if ($DesktopShortcut) {
  $desktopShortcut = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "Punjab Electric.lnk"))
  $desktopShortcut.TargetPath = $ExePath
  $desktopShortcut.WorkingDirectory = $InstallRoot
  $desktopShortcut.Description = "Punjab Electric"
  $desktopShortcut.Save()
}

$uninstallKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$AppId"
New-Item -Path $uninstallKey -Force | Out-Null
Set-ItemProperty -Path $uninstallKey -Name DisplayName -Value $AppName
Set-ItemProperty -Path $uninstallKey -Name DisplayVersion -Value $Version
Set-ItemProperty -Path $uninstallKey -Name Publisher -Value "Punjab Electric"
Set-ItemProperty -Path $uninstallKey -Name InstallLocation -Value $InstallRoot
Set-ItemProperty -Path $uninstallKey -Name DisplayIcon -Value $ExePath
Set-ItemProperty -Path $uninstallKey -Name UninstallString -Value "powershell.exe -ExecutionPolicy Bypass -File `"$UninstallScript`""
Set-ItemProperty -Path $uninstallKey -Name NoModify -Type DWord -Value 1
Set-ItemProperty -Path $uninstallKey -Name NoRepair -Type DWord -Value 1

Write-Host "Installed $AppName $Version"
Write-Host "App: $ExePath"
Write-Host "Data: $env:LOCALAPPDATA\PunjabElectric"
