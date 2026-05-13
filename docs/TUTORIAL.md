# Punjab Electric Tutorial

## Quick Start

1. Search or enter an electrical item.
2. Enter code, quantity, and unit price.
3. Click **Add** or press `Ctrl+A`.
4. Review the total.
5. Click **Generate Bill** or press `Ctrl+G`.

## Billing Workflow

Use **New Bill** for another customer and **Close Bill** to close or clear the active bill. Click any row to edit it, then press **Add** to update.

## Inventory

Inventory is stored in `%LOCALAPPDATA%\PunjabElectric\data\inventory.json`. Product codes must be unique. Stock is reduced only after a receipt is generated successfully.

## No Automatic Tax

Punjab Electric does not add tax automatically. The total equals the sum of line items unless **Apply tax** is intentionally enabled for the active bill.

## Drafts And Recovery

Use:

- **Save Bill Draft**
- **Save All Drafts**
- **Resume Saved Bills**
- **Save Now**

Autosave runs after cart edits, tab changes, every 30 seconds, and close. If the app is forced closed, reopen it and use **Resume Saved Bills**.

## Background Tray

When background mode is enabled, closing the window hides Punjab Electric to the system tray. The tray menu can reopen the app, save now, open data/backup folders, or exit.

## Startup

`View > Run on Windows Startup` registers a safe per-user Windows startup entry. It is off by default.

## Receipts

Receipts are generated as PDFs with a Punjab Electric logo and QR reference. JSON transaction data is saved beside each PDF.

## Data And Logs

Open folders from the Help menu:

- Open Data Folder
- Open Backup Folder
- Open Logs Folder

Logs are stored in `%LOCALAPPDATA%\PunjabElectric\logs\pos.log`.

## Shortcuts

```text
Ctrl+A   Add/update item
Delete   Remove selected row
Ctrl+G   Generate bill
Ctrl+S   Generate bill
Ctrl+F   Focus search
Ctrl+T   Toggle light/dark mode
Ctrl+D   Save current bill draft
Ctrl+R   Resume saved bills
F11      Fullscreen
Esc      Exit fullscreen
```
