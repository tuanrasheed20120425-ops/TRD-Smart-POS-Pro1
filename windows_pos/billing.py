"""Billing / checkout screen. Accepts USB scanners (keyboard), typing and phone scans."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QVBoxLayout, QWidget)

import database as db
import printing
from ui_common import button, card, cell, label, make_table, money, warn


class BillingPage(QWidget):
    sale_done = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("Page")
        self.cart = []
        root = QHBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(18)

        left = QVBoxLayout()
        left.addWidget(label("Billing", "H1"))
        sc = card()
        sl = QVBoxLayout(sc)
        sl.setContentsMargins(16, 14, 16, 14)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Scan barcode, or type product name / SKU and press Enter")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.on_text)
        self.search.returnPressed.connect(self.on_enter)
        self.results = QListWidget()
        self.results.setMaximumHeight(170)
        self.results.hide()
        self.results.itemClicked.connect(self.result_clicked)
        self.status = label("Ready - scan a product", "Sub")
        sl.addWidget(self.search)
        sl.addWidget(self.results)
        sl.addWidget(self.status)
        left.addWidget(sc)
        self.table = make_table(["Item", "Price", "Quantity", "Total", ""], 0)
        self.table.verticalHeader().setDefaultSectionSize(48)
        left.addWidget(self.table, 1)

        right = card()
        right.setFixedWidth(350)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(20, 18, 20, 18)
        rl.setSpacing(8)
        rl.addWidget(label("Payment", "H2"))
        self.sub_lbl = self._row(rl, "Subtotal")
        drow = QHBoxLayout()
        drow.addWidget(QLabel("Discount"))
        self.disc = QDoubleSpinBox()
        self.disc.setMaximum(1e9)
        self.disc.setDecimals(2)
        self.disc.valueChanged.connect(self.recompute)
        self.disc_type = QComboBox()
        self.disc_type.addItems(["Amount", "%"])
        self.disc_type.currentIndexChanged.connect(self.recompute)
        drow.addWidget(self.disc, 1)
        drow.addWidget(self.disc_type)
        rl.addLayout(drow)
        self.disc_lbl = self._row(rl, "Discount applied")
        self.tax_lbl = self._row(rl, "Tax")
        rl.addSpacing(6)
        rl.addWidget(label("Grand Total", "Sub"))
        self.total_lbl = label(money(0), "Big")
        rl.addWidget(self.total_lbl)
        rl.addSpacing(6)
        crow = QHBoxLayout()
        crow.addWidget(QLabel("Cash received"))
        self.cash = QDoubleSpinBox()
        self.cash.setMaximum(1e9)
        self.cash.setDecimals(2)
        self.cash.setGroupSeparatorShown(True)
        self.cash.valueChanged.connect(self.recompute)
        crow.addWidget(self.cash, 1)
        crow.addWidget(button("Exact", slot=self.exact))
        rl.addLayout(crow)
        self.change_title = label("Change", "Sub")
        self.change_lbl = label(money(0), "H2")
        rl.addWidget(self.change_title)
        rl.addWidget(self.change_lbl)
        rl.addStretch()
        self.done_btn = button("Complete Sale", "primary", self.complete)
        self.done_btn.setMinimumHeight(46)
        rl.addWidget(self.done_btn)
        rl.addWidget(button("Clear cart", slot=self.clear_cart))
        root.addLayout(left, 1)
        root.addWidget(right)
        self.refresh_cart()

    @staticmethod
    def _row(layout, text):
        row = QHBoxLayout()
        row.addWidget(QLabel(text))
        val = QLabel(money(0))
        val.setAlignment(Qt.AlignRight)
        row.addWidget(val)
        layout.addLayout(row)
        return val

    # ----------------------------------------------------------------- input
    def focus_input(self):
        self.search.setFocus()

    def refresh(self):
        self.recompute()
        self.focus_input()

    def on_text(self, text):
        text = text.strip()
        self.results.clear()
        if not text:
            self.results.hide()
            return
        for p in db.list_products(text)[:8]:
            it = QListWidgetItem(f"{p['name']}   |   {money(p['selling_price'])}   |   stock {p['quantity']}")
            it.setData(Qt.UserRole, p["id"])
            self.results.addItem(it)
        self.results.setVisible(self.results.count() > 0)

    def on_enter(self):
        text = self.search.text().strip()
        if not text:
            return
        p = db.find_product(text)
        if p is None and self.results.count():
            p = db.get_product(self.results.item(0).data(Qt.UserRole))
        if p is None:
            self.set_status(f"No product found for '{text}'", bad=True)
            return
        ok, _ = self.add_product(p)
        if ok:
            self.search.clear()

    def result_clicked(self, item):
        p = db.get_product(item.data(Qt.UserRole))
        if p and self.add_product(p)[0]:
            self.search.clear()
        self.focus_input()

    def set_status(self, text, bad=False):
        self.status.setObjectName("Warn" if bad else "Sub")
        self.status.setStyleSheet("")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self.status.setText(text)

    # ------------------------------------------------------------------ cart
    def add_product(self, p, qty=1):
        p = db.get_product(p["id"]) or p      # fresh stock level
        in_cart = next((c for c in self.cart if c["id"] == p["id"]), None)
        have = in_cart["qty"] if in_cart else 0
        if p["quantity"] <= 0:
            msg = f"'{p['name']}' is out of stock"
            self.set_status(msg, bad=True)
            return False, msg
        if have + qty > p["quantity"]:
            msg = f"Only {p['quantity']} of '{p['name']}' in stock"
            self.set_status(msg, bad=True)
            return False, msg
        if in_cart:
            in_cart["qty"] += qty
            in_cart["stock"] = p["quantity"]
        else:
            self.cart.append({"id": p["id"], "name": p["name"], "barcode": p["barcode"],
                              "price": p["selling_price"], "qty": qty, "stock": p["quantity"]})
        self.set_status(f"Added: {p['name']}")
        self.refresh_cart()
        return True, "Added"

    def change_qty(self, i, delta):
        c = self.cart[i]
        new = c["qty"] + delta
        if new <= 0:
            self.remove(i)
            return
        if new > c["stock"]:
            self.set_status(f"Only {c['stock']} of '{c['name']}' in stock", bad=True)
            return
        c["qty"] = new
        self.refresh_cart()

    def remove(self, i):
        del self.cart[i]
        self.refresh_cart()

    def clear_cart(self):
        self.cart.clear()
        self.disc.setValue(0)
        self.cash.setValue(0)
        self.refresh_cart()
        self.focus_input()

    def refresh_cart(self):
        t = self.table
        t.setRowCount(len(self.cart))
        for i, c in enumerate(self.cart):
            t.setItem(i, 0, cell(c["name"], bold=True))
            t.setItem(i, 1, cell(money(c["price"]), right=True))
            t.setItem(i, 3, cell(money(c["price"] * c["qty"]), right=True, bold=True))
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(4, 4, 4, 4)
            minus = button("−", "small", lambda _=False, k=i: self.change_qty(k, -1))
            plus = button("+", "small", lambda _=False, k=i: self.change_qty(k, 1))
            q = QLabel(str(c["qty"]))
            q.setAlignment(Qt.AlignCenter)
            q.setMinimumWidth(32)
            h.addWidget(minus)
            h.addWidget(q)
            h.addWidget(plus)
            t.setCellWidget(i, 2, w)
            wx = QWidget()
            hx = QHBoxLayout(wx)
            hx.setContentsMargins(4, 4, 4, 4)
            hx.addWidget(button("✕", "danger", lambda _=False, k=i: self.remove(k), "Remove"))
            t.setCellWidget(i, 4, wx)
        self.recompute()

    # ---------------------------------------------------------------- totals
    def subtotal(self):
        return round(sum(c["price"] * c["qty"] for c in self.cart), 2)

    def discount_amount(self):
        sub = self.subtotal()
        v = self.disc.value()
        amt = sub * v / 100.0 if self.disc_type.currentIndex() == 1 else v
        return round(min(max(amt, 0), sub), 2)

    def totals(self):
        sub, disc = self.subtotal(), self.discount_amount()
        tax, total = db.calc_totals(sub, disc)
        return sub, disc, tax, total

    def recompute(self):
        sub, disc, tax, total = self.totals()
        self.sub_lbl.setText(money(sub))
        self.disc_lbl.setText("- " + money(disc))
        self.tax_lbl.setText(money(tax))
        self.total_lbl.setText(money(total))
        paid = self.cash.value()
        diff = round(paid - total, 2)
        if diff >= 0:
            self.change_title.setText("Change")
            self.change_lbl.setText(money(diff))
            self.change_lbl.setObjectName("Good")
        else:
            self.change_title.setText("Balance due")
            self.change_lbl.setText(money(-diff))
            self.change_lbl.setObjectName("Warn")
        self.change_lbl.style().unpolish(self.change_lbl)
        self.change_lbl.style().polish(self.change_lbl)
        self.done_btn.setEnabled(bool(self.cart))

    def exact(self):
        self.cash.setValue(self.totals()[3])

    # -------------------------------------------------------------- checkout
    def complete(self):
        if not self.cart:
            warn(self, "Add at least one product to the cart.")
            return
        sub, disc, tax, total = self.totals()
        if self.cash.value() + 0.005 < total:
            warn(self, "Cash received is less than the grand total.")
            self.cash.setFocus()
            return
        items = [{"product_id": c["id"], "name": c["name"], "qty": c["qty"], "price": c["price"]}
                 for c in self.cart]
        try:
            sale_id = db.create_sale(items, disc, self.cash.value())
        except ValueError as e:
            warn(self, str(e), "Sale not completed")
            self.refresh_cart()
            return
        except Exception as e:  # noqa: BLE001
            warn(self, f"Unexpected database error:\n{e}", "Sale not completed")
            return
        self.clear_cart()
        self.sale_done.emit()
        printing.after_sale(self, sale_id)
        self.focus_input()

    # ------------------------------------------------------- phone scanning
    def add_scanned(self, code, device_name=""):
        """Called when a phone sends a barcode. Returns the reply for the phone."""
        p = db.find_product(code)
        if p is None:
            self.set_status(f"{device_name}: unknown barcode {code}", bad=True)
            return {"type": "result", "barcode": code, "found": False, "message": "Product not found"}
        ok, msg = self.add_product(p)
        in_cart = next((c["qty"] for c in self.cart if c["id"] == p["id"]), 0)
        if ok:
            self.set_status(f"{device_name}: added {p['name']}")
        return {"type": "result", "barcode": code, "found": True, "added": ok, "name": p["name"],
                "price": p["selling_price"], "cart_qty": in_cart, "message": "Added" if ok else msg}
