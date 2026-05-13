$ErrorActionPreference = "Stop"

Set-Location -Path $PSScriptRoot

$version = "1.3.0"
$artifactName = "PunjabElectric-$version-win-x64"
$releaseRoot = Join-Path $PSScriptRoot "release"
$staging = Join-Path $releaseRoot $artifactName
$appStage = Join-Path $staging "app"
$zipPath = Join-Path $releaseRoot "$artifactName.zip"
$installerPath = Join-Path $releaseRoot "PunjabElectric-$version-Setup.exe"
$venv = Join-Path $PSScriptRoot ".venv-build"
$python = Join-Path $venv "Scripts\python.exe"

if (-not (Test-Path $python)) {
  python -m venv $venv
}
& $python -m pip install --upgrade pip
& $python -m pip install -r requirements.txt
& $python -m pip install -r requirements-build.txt
& $python tools\generate_brand_assets.py
& $python -m PyInstaller --noconfirm --clean PunjabElectric.spec

$iscc = Get-Command iscc.exe -ErrorAction SilentlyContinue
if (-not $iscc) {
  foreach ($candidate in @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe"
  )) {
    if (Test-Path $candidate) {
      $iscc = @{ Source = $candidate }
      break
    }
  }
}
if ($iscc) {
  & $iscc.Source "installer\PunjabElectric.iss"
  $generatedInstaller = Join-Path $releaseRoot "PunjabElectric-$version-Setup.exe"
  if (-not (Test-Path $generatedInstaller)) {
    throw "Inno Setup did not create installer: $generatedInstaller"
  }
} else {
  Write-Warning "Inno Setup compiler not found. Zip release will be created, but setup EXE will be skipped."
}

if (Test-Path $staging) { Remove-Item -LiteralPath $staging -Recurse -Force }
New-Item -ItemType Directory -Force -Path $appStage | Out-Null
Copy-Item -Path "dist\PunjabElectric\*" -Destination $appStage -Recurse -Force
Copy-Item -Path "installer\install.ps1" -Destination $staging -Force
Copy-Item -Path "installer\uninstall.ps1" -Destination $staging -Force
Copy-Item -Path "README.md" -Destination $staging -Force
Copy-Item -Path "docs" -Destination $staging -Recurse -Force

if (Test-Path $zipPath) { Remove-Item -LiteralPath $zipPath -Force }
Compress-Archive -Path (Join-Path $staging "*") -DestinationPath $zipPath

Write-Host "Release artifact: $zipPath"
if (Test-Path $installerPath) {
  Write-Host "Installer artifact: $installerPath"
}
