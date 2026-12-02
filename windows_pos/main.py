"""TRD Smart POS Pro - main window and application entry point."""
import ctypes
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtGui import QIcon, QPixmap  # noqa: E402
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QListWidget,  # noqa: E402
                               QMainWindow, QMessageBox, QPushButton, QStackedWidget, QVBoxLayout,
                               QWidget)

import database as db  # noqa: E402
import ui_common as ui  # noqa: E402
from barcode import ScannersPage, local_ips  # noqa: E402
from billing import BillingPage  # noqa: E402
from dashboard import DashboardPage  # noqa: E402
from inventory import InventoryPage  # noqa: E402
from products import ProductsPage  # noqa: E402
from reports import ReportsPage  # noqa: E402
from server import ScannerServer  # noqa: E402
from settings import SettingsPage  # noqa: E402


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{db.APP_NAME}  v{db.APP_VERSION}")
        self.resize(1360, 820)
        self.setMinimumSize(1100, 680)
        icon = ui.resource_path(os.path.join("assets", "icon.ico"))
        if os.path.exists(icon):
            self.setWindowIcon(QIcon(icon))

        self.server = ScannerServer(self)
        self.dashboard = DashboardPage()
        self.billing = BillingPage()
        self.products = ProductsPage()
        self.inventory = InventoryPage()
        self.reports = ReportsPage()
        self.scanners = ScannersPage(self.server)
        self.settings = SettingsPage()
        self.pages = [("📊   Dashboard", self.dashboard), ("🧾   Billing", self.billing),
                      ("📦   Products", self.products), ("🗃   Inventory", self.inventory),
                      ("📈   Reports", self.reports), ("📱   Scanners", self.scanners),
                      ("⚙   Settings", self.settings)]

        central = QWidget()
        h = QHBoxLayout(central)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(240)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 18, 0, 12)
        head = QHBoxLayout()
        head.setContentsMargins(18, 0, 10, 8)
        logo = QLabel()
        lp = ui.resource_path(os.path.join("assets", "logo.png"))
        if os.path.exists(lp):
            logo.setPixmap(QPixmap(lp).scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        title = QLabel(f"<b>TRD Smart POS</b><br><span style='color:gray'>Pro  v{db.APP_VERSION}</span>")
        head.addWidget(logo)
        head.addWidget(title, 1)
        sl.addLayout(head)
        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        for text, _ in self.pages:
            self.nav.addItem(text)
        sl.addWidget(self.nav, 1)
        self.low_btn = QPushButton()
        self.low_btn.setCursor(Qt.PointingHandCursor)
        self.low_btn.clicked.connect(lambda: self.nav.setCurrentRow(3))
        self.low_btn.setStyleSheet("margin:0 14px; color:#CA5010; font-weight:600;")
        sl.addWidget(self.low_btn)
        self.dev_lbl = QLabel()
        self.dev_lbl.setObjectName("Sub")
        self.dev_lbl.setContentsMargins(18, 6, 8, 0)
        sl.addWidget(self.dev_lbl)
        by = QLabel(f"{db.COMPANY}")
        by.setObjectName("Sub")
        by.setContentsMargins(18, 0, 8, 0)
        sl.addWidget(by)

        self.stack = QStackedWidget()
        for _, page in self.pages:
            self.stack.addWidget(page)
        h.addWidget(side)
        h.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.nav.currentRowChanged.connect(self.on_nav)
        self.billing.sale_done.connect(self.data_changed)
        self.products.changed.connect(self.data_changed)
        self.inventory.changed.connect(self.data_changed)
        self.settings.saved.connect(self.on_settings_saved)
        self.settings.data_replaced.connect(self.on_settings_saved)
        self.server.barcode_received.connect(self.on_scan)
        self.server.device_connected.connect(self.on_device_change)
        self.server.device_disconnected.connect(self.on_device_change)
        self.server.server_status.connect(self.on_server_status)

        self.start_server()
        self.nav.setCurrentRow(0)
        self.update_indicators()

    # ------------------------------------------------------------ navigation
    def on_nav(self, row):
        if row < 0:
            return
        self.stack.setCurrentIndex(row)
        page = self.pages[row][1]
        if hasattr(page, "refresh"):
            page.refresh()

    def current_page(self):
        return self.pages[self.stack.currentIndex()][1]

    def data_changed(self):
        self.update_indicators()
        page = self.current_page()
        if hasattr(page, "refresh") and page is not self.billing:
            page.refresh()

    def update_indicators(self):
        low = len(db.list_products(low_only=True))
        self.low_btn.setText(f"⚠  {low} low-stock item(s)" if low else "")
        self.low_btn.setVisible(bool(low))
        n = len(self.server.connected_ids())
        if self.server.running:
            self.dev_lbl.setText(f"● {n} scanner(s) connected" if n else "○ No scanner connected")
        else:
            self.dev_lbl.setText("✕ Scanner server stopped")

    # --------------------------------------------------------------- scanner
    def start_server(self):
        port = int(db.get_setting("server_port", "8765"))
        if not self.server.start(port):
            QTimer.singleShot(600, lambda: QMessageBox.warning(
                self, "Scanner server",
                (self.server.error or "The scanner server could not start.") +
                "\n\nChoose another port in Settings. You can still use a USB scanner or type barcodes."))
        ips = ", ".join(local_ips())
        self.statusBar().showMessage(f"Phone scanner server: ws://{ips}:{port}")

    def on_server_status(self, running, msg):
        self.update_indicators()
        self.scanners.refresh()

    def on_device_change(self, *args):
        self.update_indicators()
        self.scanners.refresh()
        if len(args) == 3:
            self.statusBar().showMessage(f"Scanner connected: {args[1]} ({args[2]})", 6000)

    def on_scan(self, device_id, name, code):
        result = self.billing.add_scanned(code, name)
        if db.get_setting("switch_on_scan", "1") == "1" and self.nav.currentRow() != 1:
            self.nav.setCurrentRow(1)
        self.server.send_to(device_id, result)
        self.scanners.refresh()
        self.statusBar().showMessage(f"{name}: {code} - {result.get('message', '')}", 5000)

    # -------------------------------------------------------------- settings
    def on_settings_saved(self):
        ui.apply_theme(QApplication.instance())
        ui.refresh_currency()
        port = int(db.get_setting("server_port", "8765"))
        if port != self.server.port or not self.server.running:
            db.new_pair_token()
            self.start_server()
        self.scanners.refresh()
        self.products._load_categories()
        self.update_indicators()
        self.on_nav(self.stack.currentIndex())

    def closeEvent(self, e):
        self.server.stop()
        super().closeEvent(e)


def main():
    db.init()
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TRD.SmartPOSPro.1")
        except Exception:  # noqa: BLE001
            pass
    app = QApplication(sys.argv)
    app.setApplicationName(db.APP_NAME)
    ui.apply_theme(app)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
