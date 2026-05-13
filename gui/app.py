import logging
import copy
import sys
from typing import Callable, Dict, Optional

from PyQt5.QtCore import QRegExp, QSettings, QSortFilterProxyModel, Qt, QTimer, QUrl
from PyQt5.QtGui import (
    QColor,
    QDesktopServices,
    QDragEnterEvent,
    QDropEvent,
    QFont,
    QIcon,
    QKeySequence,
    QStandardItem,
    QStandardItemModel,
)
from PyQt5.QtWidgets import (
    QAction,
    QApplication,
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QShortcut,
    QSpinBox,
    QStyle,
    QMenu,
    QSystemTrayIcon,
    QTabWidget,
    QTableView,
    QTextBrowser,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from logic.cart import Cart
from logic.config import (
    APP_DATA_ROOT,
    APP_NAME,
    APP_ORG,
    APP_VERSION,
    BACKUP_DIR,
    BACKUPS_ROOT,
    BILLS_DIR,
    ICONS_DIR,
    INVENTORY_FILE,
    LOGO_FILE,
    LOW_STOCK_LIMIT,
    LOG_DIR,
    APP_STATE_FILE,
    RECOVERY_FILE,
    SESSION_FILE,
    TAX_ENABLED_DEFAULT,
    TAX_RATE,
    ensure_app_dirs,
)
from logic.inventory import Inventory
from logic.pdf_receipt import backup_bill, generate_receipt
from logic.storage import FileOperationError, atomic_write_json, read_json
from logic.startup import is_startup_enabled, set_startup_enabled

LOGGER = logging.getLogger(__name__)
CART_INDEX_ROLE = Qt.UserRole + 1


class CartFilterProxy(QSortFilterProxyModel):
    def filterAcceptsRow(self, source_row: int, source_parent) -> bool:
        # Match the search field against Name and Code columns only.
        pattern = self.filterRegExp()
        if pattern.isEmpty():
            return True
        model = self.sourceModel()
        for column in (0, 1):
            index = model.index(source_row, column, source_parent)
            if pattern.indexIn(str(model.data(index, Qt.DisplayRole))) >= 0:
                return True
        return False


class CartTable(QTableView):
    def __init__(self, drop_handler: Callable[[str], None]) -> None:
        # Accept dropped product codes/names while using a model-based table.
        super().__init__()
        self.drop_handler = drop_handler
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DropOnly)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        # Accept plain text drops only.
        if event.mimeData().hasText():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        # Route dropped text to the main window for inventory lookup.
        text = event.mimeData().text().strip()
        if text:
            self.drop_handler(text)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)


class POSWindow(QMainWindow):
    def __init__(self) -> None:
        # Initialize app state, persistent settings, models, and widgets.
        super().__init__()
        self.settings = QSettings(APP_ORG, APP_NAME)
        self.inventory = Inventory()
        self.carts = [Cart()]
        self.edit_row: Optional[int] = None
        self._restoring_session = False
        self._last_save_error: Optional[str] = None
        self._exit_requested = False
        self.theme = str(self.settings.value("theme", "light")).lower()
        if self.theme not in {"light", "dark"}:
            self.theme = "light"

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(self._icon("logo", QStyle.SP_ComputerIcon))
        self.setWindowFlags(Qt.Window | Qt.WindowMinimizeButtonHint | Qt.WindowMaximizeButtonHint | Qt.WindowCloseButtonHint)

        self.cart_model = QStandardItemModel(0, 5, self)
        self.cart_model.setHorizontalHeaderLabels(["Name", "Code", "Quantity", "Unit Price", "Total"])
        self.proxy_model = CartFilterProxy(self)
        self.proxy_model.setSourceModel(self.cart_model)
        self.proxy_model.setFilterCaseSensitivity(Qt.CaseInsensitive)

        self._build_ui()
        self._build_actions()
        self._build_tray()
        self._setup_shortcuts()
        self._apply_style()
        self._restore_window_state()
        self.resume_saved_bills(show_message=False)
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setInterval(30000)
        self.autosave_timer.timeout.connect(self.save_all_draft_bills)
        self.autosave_timer.start()
        self._refresh_table()
        self._refresh_stock_alerts()
        self.name_input.setFocus()
        LOGGER.info("POS window initialized")

    @property
    def cart(self) -> Cart:
        # Return the cart for the selected bill tab.
        return self.carts[self.tabs.currentIndex()]

    def _build_ui(self) -> None:
        # Build the cashier screen while keeping widgets reusable.
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel(APP_NAME)
        title.setObjectName("title")
        self.stock_alert = QLabel()
        self.stock_alert.setObjectName("stockAlert")
        self.stock_alert.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        header.addWidget(title, 2)
        header.addWidget(self.stock_alert, 3)
        layout.addLayout(header)

        self.tabs = QTabWidget()
        self.tabs.addTab(QWidget(), "Bill 1")
        self.tabs.currentChanged.connect(self._tab_changed)
        self.tabs.setToolTip("Open separate bill tabs for multiple customers.")
        self.tabs.setMaximumHeight(44)
        layout.addWidget(self.tabs)

        form = QGridLayout()
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(8)
        self.name_input = QLineEdit()
        self.code_input = QLineEdit()
        self.qty_input = QSpinBox()
        self.price_input = QDoubleSpinBox()
        self.search_input = QLineEdit()
        self.tax_checkbox = QCheckBox("Apply tax")

        self.qty_input.setRange(1, 9999)
        self.price_input.setRange(0, 9999999)
        self.price_input.setDecimals(2)
        self.tax_checkbox.setChecked(TAX_ENABLED_DEFAULT)
        self.tax_checkbox.setToolTip("Tax is off by default. Enable only when you intentionally want tax on this bill.")
        self.name_input.setPlaceholderText("Product name")
        self.code_input.setPlaceholderText("Code / barcode")
        self.search_input.setPlaceholderText("Filter cart by Name/Code or press Enter to search inventory")
        self.name_input.setToolTip("Enter product name. Focus returns here after adding.")
        self.code_input.setToolTip("Enter item code used for inventory and receipts.")
        self.qty_input.setToolTip("Quantity to sell.")
        self.price_input.setToolTip("Unit price in Pakistani rupees.")
        self.search_input.setToolTip("Filters cart rows in real time. Press Enter or Search to load inventory.")

        form.addWidget(QLabel("Name"), 0, 0)
        form.addWidget(self.name_input, 0, 1)
        form.addWidget(QLabel("Code"), 0, 2)
        form.addWidget(self.code_input, 0, 3)
        form.addWidget(QLabel("Quantity"), 1, 0)
        form.addWidget(self.qty_input, 1, 1)
        form.addWidget(QLabel("Unit Price"), 1, 2)
        form.addWidget(self.price_input, 1, 3)
        form.addWidget(QLabel("Search"), 2, 0)
        form.addWidget(self.search_input, 2, 1, 1, 3)
        form.addWidget(self.tax_checkbox, 3, 1, 1, 3)
        layout.addLayout(form)

        buttons = QGridLayout()
        self.add_btn = self._button("Add", "add", QStyle.SP_DialogApplyButton, self.add_item, "Ctrl+A")
        self.remove_btn = self._button("Remove", "remove", QStyle.SP_TrashIcon, self.remove_item, "Delete")
        self.bill_btn = self._button("Generate Bill", "bill", QStyle.SP_FileDialogDetailedView, self.generate_bill, "Ctrl+G / Ctrl+S")
        self.search_btn = self._button("Search", "search", QStyle.SP_FileDialogContentsView, self.search_item)
        self.new_tab_btn = self._button("New Bill", "tab", QStyle.SP_FileDialogNewFolder, self.new_bill_tab)
        self.close_tab_btn = self._button("Close Bill", "close", QStyle.SP_DialogCloseButton, self.close_bill_tab)
        for column, button in enumerate([self.add_btn, self.remove_btn, self.bill_btn, self.search_btn, self.new_tab_btn, self.close_tab_btn]):
            buttons.addWidget(button, 0, column)
        layout.addLayout(buttons)

        self.table = CartTable(self.handle_drop_text)
        self.table.setModel(self.proxy_model)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self.table.clicked.connect(self.load_selected_row)
        self.table.doubleClicked.connect(self.load_selected_row)
        self.table.setToolTip("Click a row to load it into the fields. Drop a product code here to add it.")
        layout.addWidget(self.table)

        self.totals = QLabel()
        self.totals.setObjectName("totals")
        self.totals.setAlignment(Qt.AlignRight)
        layout.addWidget(self.totals)

        self.setCentralWidget(root)
        self.search_input.returnPressed.connect(self.search_item)
        self.search_input.textChanged.connect(self._apply_filter)
        self.tax_checkbox.toggled.connect(self.tax_toggled)

    def _build_actions(self) -> None:
        # Add reliable Windows controls through menu and toolbar actions.
        file_menu = self.menuBar().addMenu("&File")
        window_menu = self.menuBar().addMenu("&Window")
        view_menu = self.menuBar().addMenu("&View")
        help_menu = self.menuBar().addMenu("&Help")
        toolbar = QToolBar("Main")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        self.minimize_action = QAction("Minimize", self)
        self.minimize_action.triggered.connect(self.showMinimized)
        self.maximize_action = QAction("Maximize", self)
        self.maximize_action.triggered.connect(self.showMaximized)
        self.restore_action = QAction("Restore", self)
        self.restore_action.triggered.connect(self.showNormal)
        self.fullscreen_action = QAction("Fullscreen", self)
        self.fullscreen_action.setShortcut(QKeySequence("F11"))
        self.fullscreen_action.triggered.connect(self.toggle_fullscreen)
        self.exit_fullscreen_action = QAction("Exit Fullscreen", self)
        self.exit_fullscreen_action.setShortcut(QKeySequence("Esc"))
        self.exit_fullscreen_action.triggered.connect(self.exit_fullscreen)
        self.close_action = QAction("Close", self)
        self.close_action.triggered.connect(self.close)
        self.save_draft_action = QAction("Save Bill Draft", self)
        self.save_draft_action.setShortcut(QKeySequence("Ctrl+D"))
        self.save_draft_action.triggered.connect(self.save_bill_draft)
        self.save_all_action = QAction("Save All Drafts", self)
        self.save_all_action.setShortcut(QKeySequence("Ctrl+Shift+S"))
        self.save_all_action.triggered.connect(self.save_all_draft_bills)
        self.resume_action = QAction("Resume Saved Bills", self)
        self.resume_action.setShortcut(QKeySequence("Ctrl+R"))
        self.resume_action.triggered.connect(self.resume_saved_bills)
        self.save_now_action = QAction("Save Now", self)
        self.save_now_action.setShortcut(QKeySequence("Ctrl+Alt+S"))
        self.save_now_action.triggered.connect(self.save_now)
        self.theme_action = QAction("Dark Mode", self)
        self.theme_action.setShortcut(QKeySequence("Ctrl+T"))
        self.theme_action.setCheckable(True)
        self.theme_action.setChecked(self.theme == "dark")
        self.theme_action.setText("Light Mode" if self.theme == "dark" else "Dark Mode")
        self.theme_action.triggered.connect(self.toggle_theme)
        self.help_action = QAction("Help", self)
        self.help_action.triggered.connect(self.show_help)
        self.open_data_action = QAction("Open Data Folder", self)
        self.open_data_action.triggered.connect(self.open_data_folder)
        self.open_backup_action = QAction("Open Backup Folder", self)
        self.open_backup_action.triggered.connect(self.open_backup_folder)
        self.open_logs_action = QAction("Open Logs Folder", self)
        self.open_logs_action.triggered.connect(self.open_logs_folder)
        self.background_action = QAction("Run in Background / Tray", self)
        self.background_action.setCheckable(True)
        self.background_action.setChecked(self.settings.value("background_mode", False, type=bool))
        self.background_action.triggered.connect(self.toggle_background_mode)
        self.startup_action = QAction("Run on Windows Startup", self)
        self.startup_action.setCheckable(True)
        self.startup_action.setChecked(is_startup_enabled())
        self.startup_action.triggered.connect(self.toggle_startup)
        self.about_action = QAction(f"About {APP_NAME}", self)
        self.about_action.triggered.connect(self.show_about)

        for action in [self.save_draft_action, self.save_all_action, self.resume_action, self.save_now_action]:
            file_menu.addAction(action)
        file_menu.addSeparator()
        file_menu.addAction(self.close_action)
        for action in [self.minimize_action, self.maximize_action, self.restore_action, self.fullscreen_action, self.exit_fullscreen_action, self.close_action]:
            window_menu.addAction(action)
        view_menu.addAction(self.theme_action)
        view_menu.addAction(self.background_action)
        view_menu.addAction(self.startup_action)
        help_menu.addAction(self.help_action)
        help_menu.addAction(self.about_action)
        help_menu.addAction(self.open_data_action)
        help_menu.addAction(self.open_backup_action)
        help_menu.addAction(self.open_logs_action)
        toolbar.addAction(self._toolbar_action("Add", "add", QStyle.SP_DialogApplyButton, self.add_item))
        toolbar.addAction(self._toolbar_action("Remove", "remove", QStyle.SP_TrashIcon, self.remove_item))
        toolbar.addAction(self._toolbar_action("Generate Bill", "bill", QStyle.SP_FileDialogDetailedView, self.generate_bill))
        toolbar.addAction(self._toolbar_action("Search", "search", QStyle.SP_FileDialogContentsView, self.search_item))
        toolbar.addSeparator()
        toolbar.addAction(self.save_now_action)
        toolbar.addAction(self.fullscreen_action)
        toolbar.addAction(self.theme_action)
        toolbar.addAction(self.help_action)
        toolbar.addAction(self.open_data_action)

    def _build_tray(self) -> None:
        self.tray_icon = QSystemTrayIcon(self._icon("logo", QStyle.SP_ComputerIcon), self)
        self.tray_icon.setToolTip(APP_NAME)
        tray_menu = QMenu(self)
        tray_menu.addAction("Open Punjab Electric", self.show_from_tray)
        tray_menu.addAction(self.save_now_action)
        tray_menu.addAction(self.open_data_action)
        tray_menu.addAction(self.open_backup_action)
        tray_menu.addSeparator()
        tray_menu.addAction("Exit", self.exit_application)
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self.tray_activated)
        if QSystemTrayIcon.isSystemTrayAvailable() and self.settings.value("background_mode", False, type=bool):
            self.tray_icon.show()

    def _setup_shortcuts(self) -> None:
        # Add cashier keyboard shortcuts for speed.
        QShortcut(QKeySequence("Ctrl+A"), self, self.add_item)
        QShortcut(QKeySequence("Delete"), self, self.remove_item)
        QShortcut(QKeySequence("Ctrl+G"), self, self.generate_bill)
        QShortcut(QKeySequence("Ctrl+S"), self, self.generate_bill)
        QShortcut(QKeySequence("Ctrl+F"), self, self.focus_search)

    def _button(self, text: str, icon_name: str, fallback: QStyle.StandardPixmap, handler, shortcut: str = "") -> QPushButton:
        # Create a consistent button with icon fallback and tooltip.
        button = QPushButton(text)
        button.setIcon(self._icon(icon_name, fallback))
        button.clicked.connect(handler)
        button.setToolTip(text if not shortcut else f"{text} ({shortcut})")
        return button

    def _toolbar_action(self, text: str, icon_name: str, fallback: QStyle.StandardPixmap, handler) -> QAction:
        # Create toolbar actions without reparenting the main command buttons.
        action = QAction(self._icon(icon_name, fallback), text, self)
        action.setToolTip(text)
        action.triggered.connect(handler)
        return action

    def _icon(self, name: str, fallback: QStyle.StandardPixmap) -> QIcon:
        # Load a resource icon safely; fall back to a native Qt icon on any failure.
        try:
            path = ICONS_DIR / f"{name}.svg"
            if path.exists():
                icon = QIcon(str(path))
                if not icon.isNull():
                    return icon
            if name == "logo" and LOGO_FILE.exists():
                icon = QIcon(str(LOGO_FILE))
                if not icon.isNull():
                    return icon
            LOGGER.warning("Icon missing or invalid: %s", name)
        except Exception:
            LOGGER.exception("Failed to load icon: %s", name)
        return self.style().standardIcon(fallback)

    def _apply_style(self) -> None:
        # Apply high-contrast light or dark styling with clear focus states.
        palette = self._theme_palette()
        self.setStyleSheet(
            """
            QWidget { background: %s; color: %s; font-family: Segoe UI; font-size: 14px; }
            QLabel#title { font-size: 27px; font-weight: 800; color: %s; }
            QLabel#stockAlert { color: %s; font-weight: 700; padding: 8px; }
            QLabel#totals {
                background: %s; color: %s; border: 1px solid %s;
                border-radius: 8px; font-size: 18px; font-weight: 800; padding: 11px;
            }
            QLineEdit, QSpinBox, QDoubleSpinBox {
                background: %s; color: %s; border: 1px solid %s; border-radius: 8px;
                padding: 8px; min-height: 24px;
            }
            QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus { border: 2px solid %s; }
            QPushButton {
                background: %s; color: %s; border: 0; border-radius: 8px;
                padding: 10px 14px; font-weight: 700;
            }
            QPushButton:hover { background: %s; }
            QPushButton:pressed { background: %s; }
            QToolBar { background: %s; border: 0; spacing: 6px; padding: 6px; }
            QToolButton {
                background: %s; color: %s; border: 0; border-radius: 4px;
                padding: 8px 10px; font-weight: 700;
            }
            QToolButton:hover { background: %s; }
            QToolButton:pressed { background: %s; }
            QMenuBar, QMenu { background: %s; color: %s; }
            QMenuBar::item:selected, QMenu::item:selected { background: %s; color: %s; }
            QTabWidget::pane { border: 1px solid %s; border-radius: 8px; background: %s; }
            QTabBar::tab {
                background: %s; color: %s; border-top-left-radius: 7px;
                border-top-right-radius: 7px; padding: 8px 18px; margin-right: 3px;
            }
            QTabBar::tab:hover { background: %s; }
            QTabBar::tab:selected { background: %s; color: %s; }
            QTableView {
                background: %s; color: %s; border: 1px solid %s; border-radius: 8px;
                gridline-color: %s; selection-background-color: %s;
                selection-color: %s; alternate-background-color: %s;
            }
            QTableView::item { padding: 6px; }
            QTableView::item:hover { background: %s; }
            QHeaderView::section {
                background: %s; color: %s; border: 0; padding: 8px; font-weight: 800;
            }
            """
            % (
                palette["bg"],
                palette["text"],
                palette["title"],
                palette["warning"],
                palette["total_bg"],
                palette["total_text"],
                palette["total_border"],
                palette["input_bg"],
                palette["text"],
                palette["border"],
                palette["focus"],
                palette["button"],
                palette["button_text"],
                palette["button_hover"],
                palette["button_pressed"],
                palette["toolbar"],
                palette["button"],
                palette["button_text"],
                palette["button_hover"],
                palette["button_pressed"],
                palette["menu"],
                palette["text"],
                palette["menu_selected"],
                palette["selected_text"],
                palette["border"],
                palette["panel"],
                palette["tab"],
                palette["muted_text"],
                palette["tab_hover"],
                palette["button"],
                palette["button_text"],
                palette["table_bg"],
                palette["text"],
                palette["border"],
                palette["grid"],
                palette["selection"],
                palette["selected_text"],
                palette["alternate"],
                palette["hover"],
                palette["header_bg"],
                palette["header_text"],
            )
        )
        self.table.setFont(QFont("Segoe UI", 10))

    def _theme_palette(self) -> Dict[str, str]:
        if self.theme == "dark":
            return {
                "bg": "#111827",
                "panel": "#1f2937",
                "table_bg": "#172033",
                "alternate": "#202b3d",
                "text": "#f9fafb",
                "muted_text": "#d1d5db",
                "title": "#5eead4",
                "warning": "#fbbf24",
                "border": "#4b5563",
                "grid": "#374151",
                "focus": "#2dd4bf",
                "button": "#0f766e",
                "button_hover": "#0d9488",
                "button_pressed": "#14b8a6",
                "button_text": "#ffffff",
                "toolbar": "#1f2937",
                "menu": "#111827",
                "menu_selected": "#0f766e",
                "selection": "#5eead4",
                "selected_text": "#0f172a",
                "tab": "#374151",
                "tab_hover": "#4b5563",
                "hover": "#263548",
                "header_bg": "#0f172a",
                "header_text": "#ffffff",
                "total_bg": "#102a2d",
                "total_text": "#f9fafb",
                "total_border": "#2dd4bf",
                "input_bg": "#0f172a",
            }
        return {
            "bg": "#f5f7fb",
            "panel": "#ffffff",
            "table_bg": "#ffffff",
            "alternate": "#f8fafc",
            "text": "#111827",
            "muted_text": "#334155",
            "title": "#0f766e",
            "warning": "#92400e",
            "border": "#cbd5e1",
            "grid": "#e5e7eb",
            "focus": "#0f766e",
            "button": "#0f766e",
            "button_hover": "#115e59",
            "button_pressed": "#134e4a",
            "button_text": "#ffffff",
            "toolbar": "#e2e8f0",
            "menu": "#f8fafc",
            "menu_selected": "#ccfbf1",
            "selection": "#99f6e4",
            "selected_text": "#0f172a",
            "tab": "#e2e8f0",
            "tab_hover": "#cbd5e1",
            "hover": "#f0fdfa",
            "header_bg": "#111827",
            "header_text": "#ffffff",
            "total_bg": "#ecfeff",
            "total_text": "#0f172a",
            "total_border": "#0f766e",
            "input_bg": "#ffffff",
        }

    def add_item(self) -> None:
        # Add or update the current form entry after validating stock.
        try:
            name = self._safe_text(self.name_input.text())
            code = self._safe_text(self.code_input.text())
            qty = self.qty_input.value()
            price = self.price_input.value()
            extra_qty = self.cart.quantity_for_code(code, self.edit_row)
            if not self.inventory.can_sell(code, qty + extra_qty):
                raise ValueError("Not enough stock available for this item.")
            category = self.inventory.category_for(code)
            stock_after = self.inventory.stock_after_sale(code, qty + extra_qty)
            if self.edit_row is None:
                self.cart.add_item(name, code, qty, price, category, stock_after)
                LOGGER.info("Added item code=%s qty=%s", code, qty)
            else:
                self.cart.update_at(self.edit_row, name, code, qty, price, category, stock_after)
                LOGGER.info("Updated row=%s code=%s qty=%s", self.edit_row, code, qty)
            self._clear_inputs()
            self._refresh_table()
            self._refresh_stock_alerts()
            self.autosave_session("item change")
        except ValueError as error:
            LOGGER.warning("Add item validation failed: %s", error)
            QMessageBox.warning(self, "Cannot Add Item", str(error))
        except Exception as error:
            LOGGER.exception("Could not add item")
            self._show_error("Unexpected Error", "Could not add or update this item.", error)

    def remove_item(self) -> None:
        # Remove the selected source row from the active bill.
        row = self._selected_cart_row()
        if row is None:
            QMessageBox.information(self, "Select Row", "Please select an item to remove.")
            return
        self.cart.remove_at(row)
        self.edit_row = None
        self._refresh_table()
        self.autosave_session("item removed")
        LOGGER.info("Removed cart row=%s", row)

    def generate_bill(self) -> None:
        # Update stock transactionally around receipt generation, then reset the bill.
        if not self.cart.items:
            QMessageBox.information(self, "Empty Cart", "Add items before generating a bill.")
            return
        stock_snapshot = copy.deepcopy(self.inventory.products)
        pdf_path = None
        json_path = None
        try:
            self.inventory.decrease_stock(self.cart.items)
            pdf_path = generate_receipt(self.cart)
            json_path = pdf_path.with_suffix(".json")
            backup_path = backup_bill(pdf_path)
            self.inventory.load()
            self.cart.clear()
            self.edit_row = None
            self._refresh_table()
            self._refresh_stock_alerts()
            self.autosave_session("bill generated")
            LOGGER.info("Generated bill receipt=%s backup=%s", pdf_path, backup_path)
            QMessageBox.information(self, "Bill Generated", f"Receipt:\n{pdf_path}\n\nBackup:\n{backup_path}")
        except Exception as error:
            self.inventory.products = stock_snapshot
            try:
                self.inventory.save()
            except Exception:
                LOGGER.exception("Could not roll back inventory after bill failure")
            for path in (pdf_path, json_path):
                if path and path.exists():
                    try:
                        path.unlink()
                    except OSError:
                        LOGGER.exception("Could not remove incomplete bill file: %s", path)
            LOGGER.exception("Bill generation failed")
            self._show_error("Bill Error", "The receipt was not completed. Inventory was rolled back where possible.", error)

    def search_item(self) -> None:
        # Search inventory and load the first matched product into the sale fields.
        query = self._safe_text(self.search_input.text())
        if not query:
            self.name_input.setFocus()
            return
        try:
            results = self.inventory.find(query)
        except Exception as error:
            LOGGER.exception("Inventory search failed")
            QMessageBox.critical(self, "Search Error", str(error))
            return
        if not results:
            QMessageBox.information(self, "No Result", "No matching item found.")
            return
        self._load_product(results[0])

    def handle_drop_text(self, text: str) -> None:
        # Add an inventory product when a product code or name is dropped onto the table.
        query = self._safe_text(text, 40)
        if not query:
            return
        results = self.inventory.find(query)
        if not results:
            QMessageBox.information(self, "Drop Not Found", f"No product found for: {query}")
            return
        self._load_product(results[0])
        self.add_item()

    def new_bill_tab(self) -> None:
        # Open another cart tab for parallel billing.
        self.carts.append(Cart(tax_enabled=self.tax_checkbox.isChecked(), tax_rate=TAX_RATE))
        index = len(self.carts)
        self.tabs.addTab(QWidget(), f"Bill {index}")
        self.tabs.setCurrentIndex(index - 1)
        self.name_input.setFocus()
        self.autosave_session("new bill tab")

    def close_bill_tab(self) -> None:
        # Close the active bill tab; leave one empty bill available.
        if len(self.carts) == 1:
            self.cart.clear()
            self.edit_row = None
            self._refresh_table()
            self.name_input.setFocus()
            self.autosave_session("bill cleared")
            return
        index = self.tabs.currentIndex()
        self.carts.pop(index)
        self.tabs.removeTab(index)
        self.edit_row = None
        self._rename_tabs()
        self._refresh_table()
        self.autosave_session("bill tab closed")

    def toggle_fullscreen(self) -> None:
        # Toggle fullscreen and normal window modes.
        if self.isFullScreen():
            self.showNormal()
            self.settings.setValue("fullscreen", False)
        else:
            self.showFullScreen()
            self.settings.setValue("fullscreen", True)

    def exit_fullscreen(self) -> None:
        # Exit fullscreen when Esc is pressed; leave normal/maximized windows unchanged.
        if self.isFullScreen():
            self.showNormal()
            self.settings.setValue("fullscreen", False)

    def tax_toggled(self, enabled: bool) -> None:
        self.cart.tax_enabled = bool(enabled)
        self.cart.tax_rate = TAX_RATE
        self._refresh_table()
        self.autosave_session("tax changed")

    def toggle_background_mode(self, enabled: bool) -> None:
        self.settings.setValue("background_mode", bool(enabled))
        if enabled and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon.show()
        elif hasattr(self, "tray_icon"):
            self.tray_icon.hide()

    def toggle_startup(self, enabled: bool) -> None:
        try:
            set_startup_enabled(bool(enabled))
        except Exception as error:
            self.startup_action.setChecked(is_startup_enabled())
            LOGGER.exception("Could not update startup registration")
            self._show_error("Startup Setting Failed", "Could not update Windows startup registration.", error)

    def tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.show_from_tray()

    def show_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def exit_application(self) -> None:
        self._exit_requested = True
        self.autosave_session("exit")
        QApplication.quit()

    def toggle_theme(self, *_args) -> None:
        # Switch between saved light and dark cashier themes.
        self.theme = "dark" if self.theme != "dark" else "light"
        self.settings.setValue("theme", self.theme)
        if hasattr(self, "theme_action"):
            self.theme_action.setChecked(self.theme == "dark")
            self.theme_action.setText("Light Mode" if self.theme == "dark" else "Dark Mode")
        self._apply_style()
        self._refresh_table()
        self.autosave_session("theme changed")

    def focus_search(self) -> None:
        # Focus and select the search field for quick filtering.
        self.search_input.setFocus()
        self.search_input.selectAll()

    def load_selected_row(self, *_args) -> None:
        # Load the selected row into form fields for easy editing.
        row = self._selected_cart_row()
        if row is None or row >= len(self.cart.items):
            return
        item = self.cart.items[row]
        self.edit_row = row
        self.name_input.setText(item.name)
        self.code_input.setText(item.code)
        self.qty_input.setValue(item.quantity)
        self.price_input.setValue(item.unit_price)
        self.name_input.setFocus()

    def show_help(self) -> None:
        # Show scrollable cashier help without opening external docs.
        dialog = self._help_dialog()
        dialog.exec_()

    def open_data_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(APP_DATA_ROOT)))

    def open_backup_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(BACKUP_DIR)))

    def open_logs_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(LOG_DIR)))

    def show_about(self) -> None:
        QMessageBox.information(
            self,
            f"About {APP_NAME}",
            f"{APP_NAME}\nVersion {APP_VERSION}\n\n"
            "Electrical-shop POS for billing, inventory, receipts, drafts, and recovery.\n\n"
            f"Data folder:\n{APP_DATA_ROOT}\n\n"
            f"Logs:\n{LOG_DIR / 'pos.log'}",
        )

    def _help_dialog(self) -> QDialog:
        dialog = QDialog(self)
        dialog.setWindowTitle("Punjab Electric Help")
        dialog.resize(720, 560)
        layout = QVBoxLayout(dialog)
        browser = QTextBrowser()
        browser.setOpenExternalLinks(False)
        browser.setHtml(self._help_html())
        layout.addWidget(browser)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok)
        buttons.accepted.connect(dialog.accept)
        layout.addWidget(buttons)
        return dialog

    def _help_html(self) -> str:
        return f"""
        <h2>Punjab Electric Help</h2>
        <p><b>No automatic tax:</b> totals equal the sum of line items unless you intentionally enable Apply tax for the active bill.</p>
        <h3>Daily Billing</h3>
        <ol>
          <li>Enter or scan the product code, then confirm name, quantity, and unit price.</li>
          <li>Click <b>Add</b> or press <b>Ctrl+A</b>. Existing item codes are merged automatically.</li>
          <li>Review subtotal, tax, and total at the bottom before taking payment.</li>
          <li>Click <b>Generate Bill</b> or press <b>Ctrl+G</b> / <b>Ctrl+S</b>.</li>
        </ol>
        <h3>Searching Inventory</h3>
        <ul>
          <li>Type a name or code in Search to filter cart rows.</li>
          <li>Press Enter in Search to load the first matching inventory item.</li>
          <li>Drag a product name or code into the table to add it quickly.</li>
        </ul>
        <h3>Editing And Removing</h3>
        <ul>
          <li>Click a table row to load it into the fields, change values, then press Add to update.</li>
          <li>Select a row and press Delete to remove it.</li>
          <li>Use New Bill for another customer and Close Bill to close or clear the current tab.</li>
        </ul>
        <h3>Stock Rules</h3>
        <ul>
          <li>The app blocks sales that exceed inventory stock.</li>
          <li>Low-stock products appear in the header when stock is at or below {LOW_STOCK_LIMIT}.</li>
          <li>Manual item codes not found in inventory are allowed, but they do not reduce stock.</li>
        </ul>
        <h3>Theme And Window Controls</h3>
        <ul>
          <li>Use <b>Ctrl+T</b> or View &gt; Dark Mode to switch light/dark mode.</li>
          <li>Use <b>F11</b> for fullscreen and <b>Esc</b> to leave fullscreen.</li>
        </ul>
        <h3>Files</h3>
        <ul>
          <li>All mutable POS data is stored outside the install folder in <b>{APP_DATA_ROOT}</b>.</li>
          <li>Inventory is stored in <b>{INVENTORY_FILE}</b>.</li>
          <li>Receipts and JSON bill data are saved in <b>{BILLS_DIR}</b>.</li>
          <li>Extra PDF backups are saved in <b>{BACKUP_DIR}</b>.</li>
          <li>Draft bills and recovery state are saved in <b>{SESSION_FILE}</b>.</li>
        </ul>
        <h3>Background And Startup</h3>
        <ul>
          <li>Use <b>View &gt; Run in Background / Tray</b> to keep Punjab Electric available in the system tray.</li>
          <li>Tray menu: Open Punjab Electric, Save Now, Open Data Folder, Open Backup Folder, Exit.</li>
          <li><b>Run on Windows Startup</b> is off by default and uses a per-user Windows startup entry.</li>
        </ul>
        <h3>Autosave And Recovery</h3>
        <ul>
          <li>The app autosaves after add, edit, remove, tab changes, every 30 seconds, and on close.</li>
          <li>Use <b>File &gt; Save Bill Draft</b>, <b>Save All Drafts</b>, <b>Resume Saved Bills</b>, or <b>Save Now</b>.</li>
          <li>If Windows closes the app unexpectedly, reopen the app and use Resume Saved Bills if drafts are not already restored.</li>
        </ul>
        <h3>Install And Uninstall</h3>
        <ul>
          <li>The installed app runs without Python and stores shop data in Local AppData.</li>
          <li>Uninstall removes program files and shortcuts but keeps POS data unless the uninstaller is run with RemoveData.</li>
        </ul>
        <h3>Shortcuts</h3>
        <p><b>Ctrl+A</b> Add/update, <b>Delete</b> remove, <b>Ctrl+G</b> generate bill,
        <b>Ctrl+S</b> save/generate, <b>Ctrl+F</b> focus search, <b>Ctrl+T</b> theme,
        <b>F11</b> fullscreen.</p>
        <h3>Troubleshooting</h3>
        <ul>
          <li>If search cannot find an item, check the product code/name in inventory JSON.</li>
          <li>If PDF generation fails, check write permission for the bill folder.</li>
          <li>If the app opens fullscreen, press F11 once and close normally.</li>
          <li>Technical logs are saved in <b>{LOG_DIR / 'pos.log'}</b>.</li>
        </ul>
        """

    def _load_product(self, product: Dict[str, object]) -> None:
        # Copy one inventory product into the input fields.
        self.name_input.setText(str(product.get("name", "")))
        self.code_input.setText(str(product.get("code", "")))
        self.price_input.setValue(float(product.get("price", 0)))
        stock = int(product.get("stock", 0))
        if stock <= LOW_STOCK_LIMIT:
            QMessageBox.warning(self, "Low Stock", f"{product.get('name')} stock is low: {stock}")
        self.qty_input.setFocus()

    def _refresh_table(self, *_args) -> None:
        # Refill the model only when cart data changes; filtering stays in the proxy.
        self.cart_model.removeRows(0, self.cart_model.rowCount())
        for row, item in enumerate(self.cart.items):
            values = [item.name, item.code, str(item.quantity), f"{item.unit_price:,.2f}", f"{item.total:,.2f}"]
            color = self._row_color(item.category, item.stock_after_sale)
            model_items = []
            for column, value in enumerate(values):
                model_item = QStandardItem(value)
                model_item.setEditable(False)
                model_item.setData(row, CART_INDEX_ROLE)
                model_item.setBackground(color)
                if column >= 2:
                    model_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                model_items.append(model_item)
            self.cart_model.appendRow(model_items)
        self.totals.setText(
            f"Subtotal: Rs. {self.cart.subtotal():,.2f}    "
            f"Tax: {'Off' if not self.cart.tax_enabled else f'Rs. {self.cart.tax():,.2f}'}    "
            f"Total: Rs. {self.cart.total():,.2f}"
        )
        self._apply_filter(self.search_input.text())

    def _tab_changed(self, *_args) -> None:
        # Reset edit state when switching bills, then redraw the active cart.
        self.edit_row = None
        if hasattr(self, "tax_checkbox"):
            self.tax_checkbox.blockSignals(True)
            self.tax_checkbox.setChecked(self.cart.tax_enabled)
            self.tax_checkbox.blockSignals(False)
        self._refresh_table()
        self.autosave_session("tab changed")

    def _row_color(self, category: str, stock_after_sale) -> QColor:
        # Color-code rows by category and make low-stock rows stand out.
        if stock_after_sale is not None and stock_after_sale <= LOW_STOCK_LIMIT:
            return QColor("#78350f" if self.theme == "dark" else "#fef3c7")
        palette = self._dark_row_palette() if self.theme == "dark" else self._light_row_palette()
        return QColor(palette.get(category, palette["General"]))

    @staticmethod
    def _light_row_palette() -> Dict[str, str]:
        return {
            "Dairy": "#ecfeff",
            "Grocery": "#f0fdf4",
            "Beverage": "#eff6ff",
            "Household": "#fdf2f8",
            "General": "#ffffff",
        }

    @staticmethod
    def _dark_row_palette() -> Dict[str, str]:
        return {
            "Dairy": "#164e63",
            "Grocery": "#14532d",
            "Beverage": "#1e3a8a",
            "Household": "#831843",
            "General": "#172033",
        }

    def _apply_filter(self, text: str) -> None:
        # Update proxy filtering for Name and Code columns.
        self.proxy_model.setFilterRegExp(QRegExp(self._safe_text(text), Qt.CaseInsensitive, QRegExp.FixedString))

    def _selected_cart_row(self) -> Optional[int]:
        # Map the selected proxy row back to the source cart index.
        selected = self.table.selectionModel().selectedRows()
        if not selected:
            return None
        source_index = self.proxy_model.mapToSource(selected[0])
        value = self.cart_model.item(source_index.row(), 0).data(CART_INDEX_ROLE)
        return int(value) if value is not None else None

    def _refresh_stock_alerts(self) -> None:
        # Show low-stock products in the header for quick restocking attention.
        low_items = self.inventory.low_stock_products()
        if not low_items:
            self.stock_alert.setText("")
            return
        preview = ", ".join(str(item.get("code", "")) for item in low_items[:4])
        extra = "" if len(low_items) <= 4 else f" +{len(low_items) - 4} more"
        self.stock_alert.setText(f"Low stock: {preview}{extra}")

    def _rename_tabs(self) -> None:
        # Keep bill tab names simple after closing tabs.
        for index in range(self.tabs.count()):
            self.tabs.setTabText(index, f"Bill {index + 1}")

    def _clear_inputs(self) -> None:
        # Reset entry controls for the next scan or product entry.
        self.edit_row = None
        self.name_input.clear()
        self.code_input.clear()
        self.qty_input.setValue(1)
        self.price_input.setValue(0)
        self.name_input.setFocus()

    def save_bill_draft(self) -> None:
        self.save_all_draft_bills()
        QMessageBox.information(self, "Draft Saved", f"Current bill draft saved to:\n{SESSION_FILE}")

    def save_all_draft_bills(self) -> None:
        self.autosave_session("manual save")

    def save_now(self) -> None:
        self.autosave_session("save now")
        self.inventory.save()
        QMessageBox.information(self, "Saved", f"POS data saved in:\n{APP_DATA_ROOT}")

    def resume_saved_bills(self, show_message: bool = True) -> None:
        try:
            data = read_json(SESSION_FILE, {}, BACKUPS_ROOT / "corrupt")
            if not data:
                if show_message:
                    QMessageBox.information(self, "No Drafts", "No saved bill drafts were found.")
                return
            carts = [Cart.from_dict(item) for item in data.get("carts", []) if isinstance(item, dict)]
            if not carts:
                if show_message:
                    QMessageBox.information(self, "No Drafts", "Saved session does not contain open bill drafts.")
                return
            self._restoring_session = True
            self.carts = carts
            self.tabs.clear()
            for index, _cart in enumerate(self.carts, start=1):
                self.tabs.addTab(QWidget(), f"Bill {index}")
            current_index = int(data.get("current_index", 0))
            self.tabs.setCurrentIndex(max(0, min(current_index, len(self.carts) - 1)))
            saved_theme = str(data.get("theme", self.theme)).lower()
            if saved_theme in {"light", "dark"}:
                self.theme = saved_theme
                self.settings.setValue("theme", self.theme)
                self.theme_action.setChecked(self.theme == "dark")
                self.theme_action.setText("Light Mode" if self.theme == "dark" else "Dark Mode")
                self._apply_style()
            self.edit_row = None
            self._refresh_table()
            self._refresh_stock_alerts()
            self.tax_checkbox.blockSignals(True)
            self.tax_checkbox.setChecked(self.cart.tax_enabled)
            self.tax_checkbox.blockSignals(False)
            if show_message:
                QMessageBox.information(self, "Drafts Resumed", f"Restored {len(self.carts)} saved bill draft(s).")
        except Exception as error:
            LOGGER.exception("Could not resume saved bills")
            if show_message:
                self._show_error("Resume Failed", "Saved drafts could not be restored.", error)
        finally:
            self._restoring_session = False

    def autosave_session(self, reason: str) -> None:
        if self._restoring_session:
            return
        try:
            data = self._session_payload(reason)
            atomic_write_json(SESSION_FILE, data, BACKUPS_ROOT / "session", keep_backups=30)
            atomic_write_json(RECOVERY_FILE, data, BACKUPS_ROOT / "recovery", keep_backups=30)
            atomic_write_json(APP_STATE_FILE, self._app_state_payload(), BACKUPS_ROOT / "app-state", keep_backups=20)
            self._last_save_error = None
            LOGGER.info("Saved POS session: %s", reason)
        except Exception as error:
            self._last_save_error = str(error)
            LOGGER.exception("Could not save POS session: %s", reason)
            self.statusBar().showMessage(f"Save failed: {error}", 8000)

    def _app_state_payload(self) -> Dict[str, object]:
        return {
            "theme": self.theme,
            "fullscreen": self.isFullScreen(),
            "size": [self.size().width(), self.size().height()],
            "data_root": str(APP_DATA_ROOT),
            "bills_dir": str(BILLS_DIR),
            "backup_dir": str(BACKUP_DIR),
            "last_save_error": self._last_save_error,
        }

    def _show_error(self, title: str, user_message: str, error: Exception) -> None:
        detail = str(error)
        if isinstance(error, FileOperationError):
            detail = f"{detail}\n\nCheck folder permissions or choose a writable data folder."
        QMessageBox.critical(self, title, f"{user_message}\n\nDetails:\n{detail}\n\nLog:\n{LOG_DIR / 'pos.log'}")

    def _session_payload(self, reason: str) -> Dict[str, object]:
        return {
            "version": 1,
            "reason": reason,
            "saved_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
            "current_index": self.tabs.currentIndex(),
            "theme": self.theme,
            "carts": [cart.to_dict() for cart in self.carts],
            "recovery": {
                "last_save_error": self._last_save_error,
                "bill_count": len(self.carts),
                "has_unsaved_work": any(cart.items for cart in self.carts),
            },
            "startup_enabled": is_startup_enabled(),
            "background_mode": self.settings.value("background_mode", False, type=bool),
        }

    @staticmethod
    def _safe_text(text: str, limit: int = 80) -> str:
        # Keep UI-provided text compact and remove line breaks before saving/printing.
        return " ".join(text.strip().split())[:limit]

    def _restore_window_state(self) -> None:
        # Restore size/fullscreen preferences from QSettings.
        size = self.settings.value("size")
        if size:
            self.resize(size)
        else:
            self.resize(1100, 720)
        if self.settings.value("fullscreen", False, type=bool):
            self.showFullScreen()

    def closeEvent(self, event) -> None:
        # Save the last window size and fullscreen mode before closing.
        self.autosave_session("close")
        if (
            not self._exit_requested
            and self.settings.value("background_mode", False, type=bool)
            and QSystemTrayIcon.isSystemTrayAvailable()
        ):
            event.ignore()
            self.hide()
            self.tray_icon.showMessage(APP_NAME, "Punjab Electric is still running in the system tray.", QSystemTrayIcon.Information, 2500)
            return
        if not self.isFullScreen():
            self.settings.setValue("size", self.size())
        self.settings.setValue("fullscreen", self.isFullScreen())
        LOGGER.info("POS window closed")
        super().closeEvent(event)


def configure_logging() -> None:
    # Configure file and console logging once at startup.
    try:
        ensure_app_dirs()
        handlers = [
            logging.FileHandler(LOG_DIR / "pos.log", encoding="utf-8"),
            logging.StreamHandler(),
        ]
    except OSError:
        handlers = [logging.StreamHandler()]
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", handlers=handlers)


def install_global_exception_hook(app: QApplication) -> None:
    def handle_exception(exc_type, exc_value, exc_traceback) -> None:
        LOGGER.exception("Unhandled desktop exception", exc_info=(exc_type, exc_value, exc_traceback))
        QMessageBox.critical(
            None,
            "Unexpected Error",
            f"{APP_NAME} hit an unexpected error.\n\n"
            f"Your data was not intentionally changed. Reopen the app and use Resume Saved Bills if needed.\n\n"
            f"Details: {exc_value}\n\nLog: {LOG_DIR / 'pos.log'}",
        )

    sys.excepthook = handle_exception
    app.setProperty("exception_hook_installed", True)


def run_app() -> None:
    # Start the PyQt5 event loop with required folders created.
    configure_logging()
    QApplication.setOrganizationName(APP_ORG)
    QApplication.setApplicationName(APP_NAME)
    app = QApplication(sys.argv)
    install_global_exception_hook(app)
    try:
        ensure_app_dirs()
        window = POSWindow()
    except Exception as error:
        LOGGER.exception("Startup failed")
        QMessageBox.critical(None, "Startup Error", f"POS could not start:\n{error}")
        sys.exit(1)
    window.show()
    sys.exit(app.exec_())
