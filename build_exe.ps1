$ErrorActionPreference = "Stop"

Set-Location -Path $PSScriptRoot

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

Write-Host "Built: $PSScriptRoot\dist\PunjabElectric\PunjabElectric.exe"
