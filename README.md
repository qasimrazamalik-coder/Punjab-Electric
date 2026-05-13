# Punjab Electric

Punjab Electric is a professional Windows POS application for electrical shops. It supports fast billing, JSON inventory, PDF receipts, draft recovery, safe storage, system tray mode, and a Windows setup wizard.

Version: `1.3.0`

## Features

- Electrical-shop POS branding, logo, receipts, installer, and shortcuts
- Multi-tab billing for multiple customers
- JSON inventory with stock checks and low-stock alerts
- PDF receipts with Punjab Electric logo and QR reference
- No automatic tax by default: totals equal line-item sums unless Apply tax is intentionally enabled
- Save Bill Draft, Save All Drafts, Resume Saved Bills, Save Now
- Autosave on add/edit/delete, tab changes, timer, and close
- Crash/restart recovery metadata
- System tray mode with quick actions
- Optional per-user Windows startup registration
- AppData storage outside the install folder
- Atomic writes, rotating backups, corrupt-file quarantine, and detailed logs
- PyInstaller packaging fix for ReportLab barcode modules
- Inno Setup installer with install location selection and optional Desktop shortcut

## Install

Run:

```text
release\PunjabElectric-1.3.0-Setup.exe
```

The installer lets you choose:

- install location
- Start Menu folder
- optional Desktop shortcut

Default install location:

```text
%LOCALAPPDATA%\Programs\PunjabElectric
```

## Uninstall

Use Windows Apps/Programs or run the uninstaller from the install folder. Uninstall removes app binaries and shortcuts. Shop data under `%LOCALAPPDATA%\PunjabElectric` is kept for safety.

## Data Locations

```text
Data root:        %LOCALAPPDATA%\PunjabElectric
Inventory:        %LOCALAPPDATA%\PunjabElectric\data\inventory.json
Bills:            %LOCALAPPDATA%\PunjabElectric\bills
Receipt backups:  %LOCALAPPDATA%\PunjabElectric\bills\backups
Draft session:    %LOCALAPPDATA%\PunjabElectric\state\session.json
Recovery state:   %LOCALAPPDATA%\PunjabElectric\recovery\last_session.json
Logs:             %LOCALAPPDATA%\PunjabElectric\logs\pos.log
Rotating backups: %LOCALAPPDATA%\PunjabElectric\backups
```

Optional overrides before launch:

```powershell
$env:POS_APP_DATA_DIR = "D:\PunjabElectricData"
$env:POS_BILLS_DIR = "D:\PunjabElectricBills"
$env:POS_BACKUP_DIR = "D:\PunjabElectricBills\backups"
```

## Autosave And Recovery

Autosave runs after cart edits, tab changes, every 30 seconds, and on close. Use `File > Resume Saved Bills` to recover drafts after restart or forced close.

## Background Mode And Startup

Use `View > Run in Background / Tray` to keep Punjab Electric running in the system tray. Tray actions include Open, Save Now, Open Data Folder, Open Backup Folder, and Exit.

`View > Run on Windows Startup` is off by default. When enabled, it registers a per-user startup entry and does not need admin rights.

## Backup And Restore

To back up the shop, copy:

```text
%LOCALAPPDATA%\PunjabElectric
```

Restore by copying that folder back before launching the app.

## Build

```powershell
cd D:\HIS\POS
python -m venv .venv-build
.\.venv-build\Scripts\python.exe -m pip install -r requirements.txt -r requirements-build.txt
.\.venv-build\Scripts\python.exe tools\generate_brand_assets.py
.\.venv-build\Scripts\python.exe -m PyInstaller --noconfirm --clean PunjabElectric.spec
```

Build release and installer:

```powershell
powershell.exe -ExecutionPolicy Bypass -File .\build_release.ps1
```

The release script creates `.venv-build` when needed, refreshes logo assets, builds PyInstaller, compiles the Inno Setup installer when `ISCC.exe` is installed, and creates a zip fallback.

Outputs:

```text
dist\PunjabElectric\PunjabElectric.exe
release\PunjabElectric-1.3.0-Setup.exe
release\PunjabElectric-1.3.0-win-x64.zip
```

## Tests And Smoke Tests

```powershell
python -m unittest discover -v
python -m compileall main.py gui logic hooks installer
dist\PunjabElectric\PunjabElectric.exe --smoke-session
dist\PunjabElectric\PunjabElectric.exe --smoke-receipt .\smoke_receipts
dist\PunjabElectric\PunjabElectric.exe --smoke-reportlab
dist\PunjabElectric\PunjabElectric.exe --smoke-startup
```

## Troubleshooting

- Missing receipt/PDF: check write permission for the bill folder.
- Corrupt inventory: the file is quarantined under backups and the error dialog shows the log path.
- App hidden after close: it may be running in the tray; use tray Exit to fully quit.
- Logs: `%LOCALAPPDATA%\PunjabElectric\logs\pos.log`
