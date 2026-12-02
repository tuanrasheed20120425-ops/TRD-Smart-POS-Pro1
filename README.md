# TRD Smart POS Pro  v1.0.0
**Developer:** Tuwan Rasheed Deen  |  **Company:** TRD DIGITAL STUDIO

A free point-of-sale system for Windows with an Android phone that works as a wireless barcode scanner.
No cloud, no subscription, no paid API. Currency: LKR (Rs.).

```
TRD-Smart-POS-Pro/
├── windows_pos/        Windows POS (Python + PySide6 + SQLite)
│   ├── main.py         app window + navigation
│   ├── database.py     SQLite tables, transactions, reports queries
│   ├── server.py       WebSocket server for phones
│   ├── barcode.py      QR pairing + Scanners page
│   ├── billing.py      checkout screen
│   ├── products.py     products + categories
│   ├── inventory.py    stock levels, stock updates, history
│   ├── dashboard.py    dashboard + chart
│   ├── reports.py      reports + PDF/CSV export
│   ├── printing.py     58mm / 80mm / A4 receipts, preview
│   ├── settings.py     settings, backup/restore, theme
│   └── assets/         logo.png, icon.ico
├── android_scanner/    Android Studio project (Kotlin)
├── requirements.txt
├── build_exe.bat       one-click EXE builder
└── README.md
```

---
## PART 1 - Windows POS

### A) Build the EXE (one click)
1. Install **Python 3.10 - 3.13 (64-bit)** from python.org. Tick **"Add python.exe to PATH"**.
2. Double-click **`build_exe.bat`**. First run downloads PySide6 (~5 min).
3. When it says DONE, **`TRD-Smart-POS.exe`** is in the same folder. Copy it anywhere and run it.

### B) Or run without building
```
pip install -r requirements.txt
python windows_pos\main.py
```
Data is stored in `%APPDATA%\TRD-Smart-POS-Pro\` (database, product images, backups).

### First steps
1. **Settings** - enter business name, address, logo, paper size (58mm / 80mm / A4), printer, tax. Press **Save settings**.
2. **Products** - *Add product*. Use **Generate** to create your own EAN-13 barcode for items that have none.
3. **Billing** - scan (USB scanner types into the box) or type name/barcode + Enter, enter cash, **Complete Sale**.

### Windows Firewall
The first time the app starts, Windows asks to allow network access. Tick **Private networks** and **Allow**.
If you missed it: Windows Security > Firewall > Allow an app > TRD-Smart-POS.

---
## PART 2 - Android scanner APK

### A) Build the APK (Android Studio - free)
1. Install **Android Studio** (developer.android.com/studio). 
2. *File > Open* -> choose the **`android_scanner`** folder. Wait for the Gradle sync to finish (needs internet the first time; Android Studio may offer to install SDK 34 - accept).
3. Menu **Build > Build Bundle(s) / APK(s) > Build APK(s)**.
4. Click **locate** in the popup, or open `android_scanner\app\build\outputs\apk\debug\app-debug.apk`.

Command line alternative (JDK 17 + Android SDK installed): `gradle assembleDebug` inside `android_scanner`.

### B) Install on the phone
1. Copy `app-debug.apk` to the phone (USB, WhatsApp "document", Google Drive...).
2. Open it on the phone. When asked, allow **Install unknown apps** for that app (file manager / Chrome).
3. Tap **Install**, open **TRD Scanner**, allow **Camera**.

(Or with USB debugging: `adb install app-debug.apk`.)

---
## PART 3 - Connect phone <-> laptop
1. Laptop and phone on the **same Wi-Fi**.
2. On the POS open **Scanners** - a QR code is shown (pick the right Wi-Fi address from the list if you have several).
3. On the phone: **Pair via QR** -> scan that QR. Status turns green *Connected*.
4. Tap **SCAN BARCODE**. Each barcode is sent instantly; the POS finds the product, adds it to the cart and the phone shows the product name and price.

* Several phones can be connected at once (each appears in the Scanners list).
* If Wi-Fi drops the phone reconnects automatically. *Disconnect / Reconnect* buttons are on the phone's home screen.
* The same barcode is ignored for 2.5 s so one scan cannot add the item twice. To buy two, scan again after moving the code away, or press **+** in the cart.
* **Generate new pairing code** (Scanners page) invalidates old pairings - use it if a phone is lost.
* Security: devices need the secret token from the QR code; traffic stays inside your local network.

## Receipts
Paper size and printer are in **Settings**. After each sale choose *Print Receipt* or *Preview*. Reports > Invoices > *Reprint invoice* reprints old bills. For 58/80 mm roll printers install the printer driver and select it in Settings.

## Reports
Daily / weekly / monthly (or custom dates): sales by day, profit by day, product sales, invoice list. **Export CSV** (opens in Excel) and **Export PDF**.
Profit = selling price - discount - purchase price (tax excluded).

## Backup
Settings > **Back up database** / **Restore from backup**. A safety copy is made automatically before every restore.

## Troubleshooting
| Problem | Fix |
|---|---|
| Phone says "Cannot reach the POS" | Same Wi-Fi? Allow the app in Windows Firewall (Private). Guest/"AP isolation" Wi-Fi blocks phone-to-PC traffic - use the normal network or the PC's mobile hotspot. |
| "Cannot start scanner server on port..." | Another program uses the port. Change it in Settings, then re-pair. |
| Scanned item "not found" | Add the product with exactly that barcode in Products. |
| Windows SmartScreen warns about the EXE | Click *More info > Run anyway* (the EXE is unsigned). |

Default database user: `admin` / `admin123` (stored hashed; reserved for future multi-user login).
