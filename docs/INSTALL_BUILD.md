# Punjab Electric Install And Build Guide

## User Install Flow

1. Run `PunjabElectric-1.3.0-Setup.exe`.
2. Choose the install location.
3. Keep or change the Start Menu folder.
4. Optionally select the Desktop shortcut task.
5. Launch Punjab Electric from Start Menu or Desktop.

The app runs on Windows 10/11 x64 without Python.

## Uninstall Flow

Use Windows Apps/Programs or the generated uninstaller. Program files and shortcuts are removed. POS data is kept in `%LOCALAPPDATA%\PunjabElectric` so receipts, inventory, and drafts are not accidentally deleted.

## Storage

Mutable data is never stored in the install folder. Data is stored under:

```text
%LOCALAPPDATA%\PunjabElectric
```

Important folders:

- `data`: inventory
- `bills`: PDFs and JSON transactions
- `bills\backups`: copied receipt PDFs
- `state`: session and app state
- `recovery`: recovery metadata
- `backups`: rotating backups and corrupt-file quarantine
- `logs`: technical logs

## No Automatic Tax

Tax is disabled by default. The total equals the sum of line items unless the cashier explicitly enables Apply tax for a bill.

## Build Commands

```powershell
cd D:\HIS\POS
python -m venv .venv-build
.\.venv-build\Scripts\python.exe -m pip install -r requirements.txt -r requirements-build.txt
.\.venv-build\Scripts\python.exe tools\generate_brand_assets.py
.\.venv-build\Scripts\python.exe -m PyInstaller --noconfirm --clean PunjabElectric.spec
powershell.exe -ExecutionPolicy Bypass -File .\build_release.ps1
```

The release builder creates `.venv-build` when needed, regenerates logo assets, builds PyInstaller, and compiles the Inno Setup installer from `installer\PunjabElectric.iss`.

## Smoke Tests

```powershell
dist\PunjabElectric\PunjabElectric.exe --smoke-session
dist\PunjabElectric\PunjabElectric.exe --smoke-receipt .\smoke_receipts
dist\PunjabElectric\PunjabElectric.exe --smoke-reportlab
dist\PunjabElectric\PunjabElectric.exe --smoke-startup
```

These confirm draft persistence, receipt PDF generation, JSON transaction output, and the ReportLab barcode package fix.
