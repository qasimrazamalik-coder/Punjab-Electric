import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from PyQt5.QtWidgets import QApplication

from gui.app import POSWindow


def save_widget(widget, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    QApplication.processEvents()
    widget.grab().save(str(path))


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    screenshots_dir = ROOT_DIR / "docs" / "screenshots"

    window = POSWindow()
    window.theme = "light"
    if hasattr(window, "theme_action"):
        window.theme_action.setChecked(False)
        window.theme_action.setText("Dark Mode")
    window._apply_style()
    window.resize(1200, 760)
    window.cart.add_item("LED Bulb 12W", "LED12W", 4, 350.0, "Lighting", 42)
    window.cart.add_item("Copper Wire 1.5mm", "WIRE15", 2, 1250.0, "Cable", 18)
    window.cart.add_item("Switch Socket", "SWT001", 3, 180.0, "Fittings", 6)
    window._refresh_table()
    window._refresh_stock_alerts()
    window.show()
    QApplication.processEvents()

    save_widget(window, screenshots_dir / "01-light-mode.png")

    window.toggle_theme()
    QApplication.processEvents()
    save_widget(window, screenshots_dir / "02-dark-mode.png")

    help_dialog = window._help_dialog()
    help_dialog.show()
    QApplication.processEvents()
    save_widget(help_dialog, screenshots_dir / "03-help-dialog.png")
    help_dialog.close()
    window._exit_requested = True
    window.close()
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
