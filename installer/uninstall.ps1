param(
  [switch]$RemoveData,
  [string]$InstallRoot = "$env:LOCALAPPDATA\Programs\PunjabElectric"
)

$ErrorActionPreference = "Stop"
$AppId = "PunjabElectric"
$startMenuDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Punjab Electric"
$desktopShortcut = Join-Path ([Environment]::GetFolderPath("Desktop")) "Punjab Electric.lnk"
$dataRoot = Join-Path $env:LOCALAPPDATA "PunjabElectric"

Remove-Item -LiteralPath $startMenuDir -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $desktopShortcut -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$AppId" -Recurse -Force -ErrorAction SilentlyContinue

if (Test-Path $InstallRoot) {
  Remove-Item -LiteralPath $InstallRoot -Recurse -Force
}

if ($RemoveData -and (Test-Path $dataRoot)) {
  Remove-Item -LiteralPath $dataRoot -Recurse -Force
}

Write-Host "Punjab Electric uninstalled."
if (-not $RemoveData) {
  Write-Host "POS data was kept at: $dataRoot"
}
