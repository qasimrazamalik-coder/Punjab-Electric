import os
import shutil
import sys
from pathlib import Path

APP_ORG = "PunjabElectric"
APP_NAME = "Punjab Electric"
APP_ID = "PunjabElectric"
APP_VERSION = "1.3.0"
SHOP_NAME = "Punjab Electric"
SHOP_ADDRESS = "Main Bazaar, Punjab, Pakistan"
SHOP_PHONE = "+92 300 0000000"
FOOTER_NOTE = "Electrical items checked before sale. Warranty as per manufacturer terms."

TAX_RATE = 0.05
TAX_ENABLED_DEFAULT = False
LOW_STOCK_LIMIT = 5

IS_FROZEN = getattr(sys, "frozen", False)
ROOT_DIR = Path(sys.executable).resolve().parent if IS_FROZEN else Path(__file__).resolve().parents[1]
PACKAGE_DIR = Path(getattr(sys, "_MEIPASS", ROOT_DIR))
LOCAL_APPDATA = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
APP_DATA_ROOT = Path(os.environ.get("POS_APP_DATA_DIR", str(LOCAL_APPDATA / APP_ID)))
DATA_DIR = APP_DATA_ROOT / "data"
PACKAGE_DATA_DIR = PACKAGE_DIR / "data"
RESOURCES_DIR = PACKAGE_DIR / "resources" if IS_FROZEN else ROOT_DIR / "resources"
ICONS_DIR = RESOURCES_DIR / "icons"
LOGO_FILE = RESOURCES_DIR / "logo.svg"
LOGO_PNG_FILE = RESOURCES_DIR / "logo.png"
ICON_FILE = RESOURCES_DIR / "punjab-electric.ico"

STATE_DIR = APP_DATA_ROOT / "state"
LOG_DIR = APP_DATA_ROOT / "logs"
RECOVERY_DIR = APP_DATA_ROOT / "recovery"
BACKUPS_ROOT = APP_DATA_ROOT / "backups"
BILLS_DIR = Path(os.environ.get("POS_BILLS_DIR", str(APP_DATA_ROOT / "bills")))
BACKUP_DIR = Path(os.environ.get("POS_BACKUP_DIR", str(BILLS_DIR / "backups")))
INVENTORY_FILE = DATA_DIR / "inventory.json"
SESSION_FILE = STATE_DIR / "session.json"
RECOVERY_FILE = RECOVERY_DIR / "last_session.json"
APP_STATE_FILE = STATE_DIR / "app_state.json"
MIGRATION_MARKER = STATE_DIR / ".migration-complete"
LEGACY_BILLS_DIR = Path("D:/POS_Bills")
LEGACY_APP_DATA_ROOT = LOCAL_APPDATA / "PunjabShopPOS"
LEGACY_SOURCE_DATA_DIR = ROOT_DIR / "data"


def ensure_app_dirs() -> None:
    from .storage import check_writable_dir, ensure_dir

    for path in [APP_DATA_ROOT, DATA_DIR, STATE_DIR, LOG_DIR, RECOVERY_DIR, BACKUPS_ROOT, BILLS_DIR, BACKUP_DIR]:
        ensure_dir(path)
    for path in [APP_DATA_ROOT, DATA_DIR, STATE_DIR, BILLS_DIR]:
        check_writable_dir(path)
    _migrate_legacy_data()


def _copy_first_existing_inventory() -> None:
    if INVENTORY_FILE.exists():
        return
    for source in [LEGACY_SOURCE_DATA_DIR / "inventory.json", PACKAGE_DATA_DIR / "inventory.json"]:
        try:
            if source.exists() and source.resolve() != INVENTORY_FILE.resolve():
                shutil.copy2(source, INVENTORY_FILE)
                return
        except OSError:
            continue


def _migrate_legacy_data() -> None:
    _copy_first_existing_inventory()
    if MIGRATION_MARKER.exists():
        return
    migrated_bills = 0
    if LEGACY_APP_DATA_ROOT.exists() and LEGACY_APP_DATA_ROOT.resolve() != APP_DATA_ROOT.resolve():
        old_inventory = LEGACY_APP_DATA_ROOT / "data" / "inventory.json"
        if old_inventory.exists() and not INVENTORY_FILE.exists():
            shutil.copy2(old_inventory, INVENTORY_FILE)
        old_session = LEGACY_APP_DATA_ROOT / "state" / "session.json"
        if old_session.exists() and not SESSION_FILE.exists():
            shutil.copy2(old_session, SESSION_FILE)
    if LEGACY_BILLS_DIR.exists() and LEGACY_BILLS_DIR.resolve() != BILLS_DIR.resolve():
        for source in LEGACY_BILLS_DIR.glob("BILL-*.*"):
            target = BILLS_DIR / source.name
            if not target.exists():
                shutil.copy2(source, target)
                migrated_bills += 1
        legacy_backup = LEGACY_BILLS_DIR / "backups"
        if legacy_backup.exists() and legacy_backup.resolve() != BACKUP_DIR.resolve():
            for source in legacy_backup.glob("*.pdf"):
                target = BACKUP_DIR / source.name
                if not target.exists():
                    shutil.copy2(source, target)
                    migrated_bills += 1
    MIGRATION_MARKER.write_text(f"migrated_bills={migrated_bills}\n", encoding="utf-8")
