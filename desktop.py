import json
import os
import secrets
import sqlite3
import time
from datetime import datetime
import sys
import urllib.request
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode

import qrcode
from controllers.version import VERSION
from controllers.network import TAILSCALE
from controllers.approval import ApprovalGate
from PySide6.QtCore import QProcess, QProcessEnvironment, Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QDialog,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QListWidget,
    QTabWidget,
    QHBoxLayout,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from controllers import auth, exchange, preferences, startup, trusted

BASE_DIR = Path(__file__).resolve().parent


class NexusDesktop(QWidget):

    def __init__(self):
        super().__init__()

        self.setWindowTitle(f"NEXUS Control · {VERSION}")
        self.setWindowIcon(QIcon(str(BASE_DIR / "static/icons/icon-192.png")))
        self.quitting = False
        self.retry = QTimer(self)
        self.retry.setSingleShot(True)
        self.retry.timeout.connect(self.resume_server)
        self.stopping = False
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.menu = QMenu(self)
        self.menu.addAction("Show NEXUS", self.restore_window)
        self.tray_start = self.menu.addAction("Start server", self.start_server)
        self.tray_stop = self.menu.addAction("Stop server", self.stop_server)
        self.menu.aboutToShow.connect(self.sync_tray)
        self.stop_share_action = self.menu.addAction("Stop sharing", self.stop_sharing)
        self.stop_share_action.setVisible(False)
        self.menu.addAction("Quit NEXUS", self.quit_app)
        self.tray.setContextMenu(self.menu)
        self.tray.setToolTip("NEXUS · Server Offline")
        self.tray.activated.connect(self.tray_click)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        self.resize(640, 490)

        self.server = QProcess(self)
        self.management_token = secrets.token_urlsafe(32)
        self.approval_name = "Local\\NEXUS.Approval." + secrets.token_hex(16)
        self.approval_gate = ApprovalGate(self.approval_name)
        self.approval_active = False

        self.pairing_timer = QTimer(self)
        self.pairing_timer.setInterval(2000)
        self.pairing_timer.timeout.connect(self.check_pairing_requests)
        self.pairing_timer.start()

        self.server.setWorkingDirectory(str(BASE_DIR))

        self.server.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)

        layout = QVBoxLayout()

        title = QLabel("NEXUS")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 36px; font-weight: bold;")

        self.status = QLabel("Server Offline")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("background-color: #111827; color: white; padding: 3px;")
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.start_button = QPushButton("Start Server")
        self.pair_button = QPushButton("Pair New Device")
        self.stop_button = QPushButton("Stop Server")

        self.pair_button.setEnabled(False)
        self.stop_button.setEnabled(False)

        self.logs = QPlainTextEdit()
        self.logs.setReadOnly(True)
        self.logs.setMaximumBlockCount(500)

        self.logs.setPlaceholderText("Server activity will appear here...")

        layout.addWidget(title)
        layout.addWidget(self.status)
        controls = QHBoxLayout()
        controls.addWidget(self.start_button)
        self.retry_now = QPushButton("Retry now")
        self.retry_now.hide()
        self.retry_now.clicked.connect(self.resume_server)
        controls.addWidget(self.retry_now)
        controls.addWidget(self.stop_button)
        layout.addLayout(controls)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        pages = []
        for name in ("Overview", "Permissions", "Devices", "Activity", "Settings"):
            page = QWidget()
            pages.append(QVBoxLayout(page))
            self.tabs.addTab(page, name)
        overview, permissions, devices, activity, settings = pages
        hint = QLabel("Stop the server to change access for all paired devices.")
        hint.setWordWrap(True)
        permissions.addWidget(hint)
        self.autostart = QCheckBox("Start NEXUS at Windows sign-in")
        self.autostart.setChecked(startup.enabled())
        self.autostart.clicked.connect(self.toggle_startup)
        settings.addWidget(self.autostart)
        self.allow_power = QCheckBox("PC power controls")
        self.allow_power.setToolTip("Allow lock, sleep, restart and shutdown")
        self.allow_projection = QCheckBox("Display projection")
        self.allow_input = QCheckBox("Control mouse, keyboard and windows")
        self.allow_clipboard = QCheckBox("Read and replace clipboard text")
        self.allow_routines = QCheckBox("Schedule workspace launches")
        self.allow_files = QCheckBox("Send files and read Outbox")
        self.transfer_button = QPushButton("Open Inbox and Outbox folder")
        self.transfer_button.clicked.connect(self.open_transfer)
        for control in (self.allow_power, self.allow_projection, self.allow_input, self.allow_files, self.allow_clipboard, self.allow_routines):
            permissions.addWidget(control)
        self.remember = QCheckBox("Remember permissions on restart")
        permissions.addWidget(self.remember)
        permissions.addStretch()
        overview.addWidget(self.transfer_button)
        self.dns_button = QPushButton("Configure DuckDNS HTTPS")
        self.dns_button.clicked.connect(self.setup_https)
        settings.addWidget(self.dns_button)
        overview.addWidget(self.pair_button)
        self.share_button = QPushButton("Share Screen")
        self.share_button.setEnabled(False)
        self.share_button.clicked.connect(self.toggle_sharing)
        self.share_timer = QTimer(self)
        self.share_timer.setSingleShot(True)
        self.share_timer.timeout.connect(self.clear_sharing)
        overview.addWidget(self.share_button)
        overview.addStretch()
        if auth.DB_PATH.is_file():
            try:
                auth.initialize_database()
            except sqlite3.Error:
                self.logs.appendPlainText("Unable to update the local device database.")
        self.active_ids = set()
        self.device_summary = QLabel()
        self.device_summary.setWordWrap(True)
        devices.addWidget(self.device_summary)
        self.device_list = QListWidget()
        devices.addWidget(self.device_list)
        actions = QHBoxLayout()
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh_devices)
        actions.addWidget(refresh)
        self.access_button = QPushButton("Edit access")
        self.access_button.setEnabled(False)
        self.access_button.clicked.connect(self.edit_access)
        self.device_list.currentRowChanged.connect(lambda row: self.access_button.setEnabled(row >= 0))
        actions.addWidget(self.access_button)
        self.revoke = QPushButton("Revoke access")
        self.revoke.setEnabled(False)
        self.revoke.clicked.connect(self.revoke_selected)
        self.device_list.currentRowChanged.connect(lambda row: self.revoke.setEnabled(row >= 0))
        actions.addWidget(self.revoke)
        devices.addLayout(actions)
        self.tabs.currentChanged.connect(self.tab_changed)
        activity.addWidget(self.logs)
        audit = QPushButton("Security history")
        audit.clicked.connect(self.show_history)
        activity.addWidget(audit)
        clear = QPushButton("Clear activity")
        clear.clicked.connect(self.logs.clear)
        activity.addWidget(clear)

        self.setLayout(layout)

        self.start_button.clicked.connect(self.start_server)

        self.stop_button.clicked.connect(self.stop_server)

        self.pair_button.clicked.connect(self.show_pairing_qr)

        self.server.started.connect(self.server_started)

        self.server.finished.connect(self.server_stopped)

        self.server.readyReadStandardOutput.connect(self.read_logs)

        self.server.errorOccurred.connect(self.server_error)

        self.auto_server = QCheckBox("Auto-start configured server")
        settings.insertWidget(1, self.auto_server)
        options = QFormLayout()
        settings.addLayout(options)
        self.connection = QComboBox()
        self.connection.addItem("Automatic", "auto")
        self.connection.addItem("Local discovery", "lan")
        self.connection.addItem("Tailscale" if TAILSCALE.is_file() else "Tailscale (not installed)", "tailscale")
        options.addRow("Connection", self.connection)
        self.connection.activated.connect(self.choose_connection)
        self.theme = QComboBox()
        self.theme.addItems(["Dark", "Light"])
        self.retry_choice = QComboBox()
        self.history = QComboBox()
        for seconds in preferences.DELAYS:
            self.retry_choice.addItem(f"{seconds} seconds", seconds)
        for lines in preferences.LIMITS:
            self.history.addItem(f"{lines} lines", lines)
        options.addRow("First network retry", self.retry_choice)
        options.addRow("Appearance", self.theme)
        options.addRow("Activity history", self.history)
        self.feedback = QLabel("Changes save automatically on this PC.")
        self.feedback.setWordWrap(True)
        settings.addWidget(self.feedback)
        settings.addStretch()
        self.grant_boxes = {key: getattr(self, "allow_" + key) for key in preferences.PERMISSIONS}
        self.settings_error = False
        try:
            saved = preferences.load()
        except (OSError, ValueError, RecursionError):
            saved = preferences.defaults()
            self.settings_error = True
            self.tabs.setCurrentIndex(4)
            error = "Cannot load data/preferences.json. Using defaults with access off. Check file access or change a setting to replace it."
            self.feedback.setText(error)
            self.logs.appendPlainText(error)
        self.apply_preferences(saved, saved["grants"])
        for box in (self.auto_server, self.remember, *self.grant_boxes.values()):
            box.clicked.connect(self.save_preferences)
        for choice in (self.theme, self.retry_choice, self.history):
            choice.activated.connect(self.save_preferences)

    def choose_connection(self):
        selected = self.connection.currentData()
        if selected == "tailscale" and self.saved["connection"] != selected:
            if not TAILSCALE.is_file():
                QMessageBox.information(self, "Tailscale", "Install Tailscale on Windows and on your phone. Enable MagicDNS and HTTPS in your tailnet.")
                self.connection.setCurrentIndex(self.connection.findData(self.saved["connection"]))
                return
            if QMessageBox.question(self, "Private network",
                    "Allow paired controllers over Tailscale only? Enable MagicDNS and HTTPS. "
                    "The certificate makes this PC's Tailscale hostname public in certificate logs.",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                self.connection.setCurrentIndex(self.connection.findData(self.saved["connection"]))
                return
        self.save_preferences()
        if self.saved["connection"] == "lan":
            self.feedback.setText("LAN discovery advertises a local name. Devices must trust this PC's Caddy root.")
        elif self.saved["connection"] == "tailscale":
            self.feedback.setText("Connect both devices to Tailscale. Enable MagicDNS and HTTPS.")

    def apply_preferences(self, saved, grants):
        self.saved = saved
        self.connection.setCurrentIndex(self.connection.findData(saved["connection"]))
        self.dns_button.setVisible(saved["connection"] == "auto")
        self.session_grants = list(grants)
        self.theme.setCurrentText(saved["theme"])
        self.retry_choice.setCurrentIndex(self.retry_choice.findData(saved["retry"]))
        self.history.setCurrentIndex(self.history.findData(saved["history"]))
        self.logs.setMaximumBlockCount(saved["history"])
        self.auto_server.setChecked(saved["auto_server"])
        self.remember.setChecked(saved["remember"])
        for key, box in self.grant_boxes.items():
            box.setChecked(key in grants)
        if not self.retry.isActive():
            self.retry_delay = saved["retry"] * 1000
        self.apply_theme()

    def save_preferences(self):
        grants = [key for key, box in self.grant_boxes.items() if box.isChecked()]
        remember = self.remember.isChecked()
        if not remember and self.sender() in self.grant_boxes.values():
            self.session_grants = grants
            return
        saved = dict(connection=self.connection.currentData(), theme=self.theme.currentText(), retry=self.retry_choice.currentData(),
                     history=self.history.currentData(), auto_server=self.auto_server.isChecked(),
                     remember=remember, grants=grants if remember else [])
        try:
            preferences.save(saved)
        except (OSError, ValueError):
            self.apply_preferences(self.saved, self.session_grants)
            error = "Change reverted. Check available space and write access to the NEXUS data folder."
            self.logs.appendPlainText(error)
            self.feedback.setText(error)
            QMessageBox.warning(self, "Settings", error)
            return
        self.settings_error = False
        self.apply_preferences(saved, grants)
        self.feedback.setText("Saved on this PC.")
        self.logs.appendPlainText("Desktop preferences saved.")

    def apply_theme(self):
        style = """
            QWidget {
                background-color: #111827;
                color: white;
                font-family: "Segoe UI";
                font-size: 16px;
            }

            QTabWidget::pane { border: 1px solid #374151; }
            QTabBar::tab { font-size: 14px; padding: 10px 7px; background: #1f2937; color: #cbd5e1; }
            QTabBar::tab:selected { background: #4338ca; color: white; }
            QListWidget::item { padding: 9px; }
            QListWidget::item:selected { background: #4338ca; color: white; }
            QPushButton {
                background-color: #2563eb;
                border: none;
                border-radius: 10px;
                padding: 10px;
            }

            QPushButton:hover {
                background-color: #1d4ed8;
            }

            QPushButton:disabled {
                background-color: #374151;
                color: #9ca3af;
            }

            QPlainTextEdit {
                background-color: #030712;
                border: 1px solid #374151;
                border-radius: 10px;
                padding: 10px;
                font-size: 12px;
            }
        """
        if self.theme.currentText() == "Light":
            style += """
                QWidget { background-color: #f8fafc; color: #172554; }
                QPushButton { background-color: #2563eb; color: white; }
                QPlainTextEdit, QListWidget, QComboBox { background-color: white; color: #172554; }
                QTabBar::tab:!selected { background-color: #e2e8f0; color: #334155; }
            """
        self.setStyleSheet(style)

    def set_status(self, text):
        self.status.setText(text)
        self.tray.setToolTip(f"NEXUS · {text}")

    def sync_tray(self):
        self.tray_start.setEnabled(self.start_button.isEnabled())
        self.tray_stop.setEnabled(self.stop_button.isEnabled())

    def tab_changed(self, index):
        if index == 2:
            self.refresh_devices()

    def refresh_devices(self):
        previous = self.device_list.currentItem()
        selected = previous.data(Qt.ItemDataRole.UserRole) if previous else None
        scroll = self.device_list.verticalScrollBar().value()
        self.device_list.clear()
        try:
            rows = auth.get_devices() if auth.DB_PATH.is_file() else []
        except (sqlite3.Error, OSError):
            self.device_summary.setText("Could not load devices. Try Refresh.")
            return
        count = sum(row["id"] in self.active_ids for row in rows)
        self.device_summary.setText(
            f"{count} active · {len(rows)} authorized   (activity in the last 36 seconds)"
            if rows else "No authorized devices")
        for row in rows:
            seen = datetime.fromtimestamp(row["last_seen"]).strftime("%Y-%m-%d %H:%M")
            name = " ".join(row["device_name"].split())
            state = "Active now" if row["id"] in self.active_ids else f"Last seen {seen}"
            access = "Read-only · " if row["policy"] == "" else ""
            self.device_list.addItem(f"#{row['id']}   {access}{state}   ·   {name}")
            item = self.device_list.item(self.device_list.count() - 1)
            item.setData(Qt.ItemDataRole.UserRole, row["id"])
            item.setToolTip(name)
            if row["id"] == selected:
                self.device_list.setCurrentItem(item)
        self.device_list.verticalScrollBar().setValue(scroll)

    def update_presence(self, ids):
        self.active_ids = set(ids)
        if self.tabs.currentIndex() == 2 and self.isVisible():
            self.refresh_devices()

    def show_history(self):
        with self.approval_gate:
            try:
                events = auth.history() if auth.DB_PATH.exists() else []
            except sqlite3.Error:
                QMessageBox.warning(self, "Security history", "Start the updated server to initialize the log.")
                return
            dialog = QDialog(self)
            dialog.setWindowTitle("Security history · Last 100 events")
            layout = QVBoxLayout(dialog)
            view = QPlainTextEdit()
            view.setReadOnly(True)
            lines = []
            for stamp, event, device, result in events:
                when = datetime.fromtimestamp(stamp).strftime("%Y-%m-%d %H:%M:%S")
                source = f"Device #{device}" if device else "—"
                lines.append(f"{when}   {source}   {event}   {result}")
            view.setPlainText(chr(10).join(lines) or "No security events yet.")
            layout.addWidget(view)
            dialog.resize(670, 400)
            dialog.exec()
            dialog.deleteLater()

    def edit_access(self):
        item = self.device_list.currentItem()
        if not item:
            return
        device_id = item.data(Qt.ItemDataRole.UserRole)
        with self.approval_gate:
            try:
                device = next((d for d in auth.get_devices() if d["id"] == device_id), None)
                if device is None:
                    self.refresh_devices()
                    return
                dialog = QDialog(self)
                dialog.setWindowTitle(f"Access · Device #{device_id}")
                layout = QVBoxLayout(dialog)
                expiry = datetime.fromtimestamp(device["expires_at"]).strftime("%Y-%m-%d %H:%M")
                summary = QLabel(f"Expires {expiry}. PC-wide restrictions still apply.")
                summary.setWordWrap(True)
                layout.addWidget(summary)
                readonly = QCheckBox("Read-only · View status without PC control")
                layout.addWidget(readonly)
                boxes = {}
                for key, label in auth.RIGHTS.items():
                    box = QCheckBox(label)
                    box.setChecked(auth.permits(device, key))
                    readonly.toggled.connect(box.setDisabled)
                    boxes[key] = box
                    layout.addWidget(box)
                readonly.setChecked(device["policy"] == "")
                duration = QComboBox()
                duration.addItem("Keep current expiry", None)
                for hours in (1, 12, 24, 168):
                    duration.addItem(f"Limit remaining access to {hours} h", hours)
                layout.addWidget(duration)
                save = QPushButton("Save access")
                save.clicked.connect(dialog.accept)
                layout.addWidget(save)
                if dialog.exec() == QDialog.Accepted:
                    grants = [] if readonly.isChecked() else [k for k, b in boxes.items() if b.isChecked()]
                    auth.set_access(device_id, grants, duration.currentData())
                    self.logs.appendPlainText(f"Access updated for device #{device_id}.")
                    self.refresh_devices()
                dialog.deleteLater()
            except (ValueError, sqlite3.Error):
                QMessageBox.warning(self, "Access", "Device unavailable. Refresh Devices and try again.")

    def revoke_selected(self):
        with self.approval_gate:
            self._revoke_selected()

    def _revoke_selected(self):
        item = self.device_list.currentItem()
        if item is None:
            return
        device_id = item.data(Qt.ItemDataRole.UserRole)
        answer = QMessageBox.question(
            self, "Revoke access", f"Revoke device #{device_id}? It will need to pair again.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        try:
            auth.revoke_device(device_id)
        except sqlite3.Error:
            QMessageBox.warning(self, "Devices", "Could not revoke access. Try again.")
        self.refresh_devices()

    def open_transfer(self):
        try:
            exchange.folder("Inbox")
            exchange.folder("Outbox")
            os.startfile(exchange.ROOT)
        except (ValueError, OSError):
            QMessageBox.warning(self, "File transfer", "Cannot open the transfer folder.")

    def toggle_startup(self, checked):
        try:
            startup.set_enabled(checked)
        except OSError as error:
            self.autostart.setChecked(startup.enabled())
            QMessageBox.warning(self, "Startup", str(error))

    def restore_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def tray_click(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.restore_window()

    def quit_app(self):
        self.quitting = True
        self.retry_now.hide()
        self.retry.stop()
        if self.close():
            QApplication.quit()
        else:
            self.quitting = False

    def begin(self, at_sign_in=False):
        try:
            configured = self.saved["connection"] != "auto" or bool(trusted.hostname() and trusted.SECRET.is_file())
        except (OSError, ValueError):
            configured = False
        if self.settings_error or not self.auto_server.isChecked():
            self.show()
            self.set_status("Check Settings before starting" if self.settings_error else "Server Offline")
            return
        if not at_sign_in or not self.tray.isVisible() or not configured:
            self.show()
        if configured:
            self.start_server()
        else:
            self.set_status("Configure DuckDNS HTTPS to start automatically")
            self.logs.appendPlainText("For local certificate mode, use Start Server.")

    def setup_https(self):
        if self.configure_dns():
            self.start_server()

    def resume_server(self):
        if not self.quitting and not self.stopping:
            self.start_server()

    def configure_dns(self):
        try:
            current = trusted.hostname() or ""
        except (OSError, ValueError):
            current = ""
        host, ok = QInputDialog.getText(self, "Trusted HTTPS", "Your DuckDNS hostname",
                                        text=current)
        if not ok:
            return False
        try:
            host = trusted.validate_host(host)
        except ValueError:
            QMessageBox.warning(self, "DuckDNS", "Enter a full name such as my-pc.duckdns.org")
            return False
        token, ok = QInputDialog.getText(
            self, "NEXUS - Trusted HTTPS",
            f"Enter the DuckDNS token for {host}.\n"
            "Windows encrypts it for your account. Starting the server publishes\n"
            "the hostname and private IP in DNS and requests a public certificate.",
            QLineEdit.EchoMode.Password,
        )
        if not ok:
            return False
        try:
            trusted.store_token(token.strip())
            trusted.HOST_FILE.write_text(host, encoding="ascii")
        except Exception:
            QMessageBox.warning(self, "DuckDNS", "Could not save token. Check the value.")
            return False
        self.logs.appendPlainText("Token saved. Start the server to apply it.")
        return True

    # Start NEXUS server

    def start_server(self):
        if self.quitting or self.server.state() != QProcess.ProcessState.NotRunning:
            return
        self.retry_now.hide()
        self.retry.stop()
        self.stopping = False
        try:
            needs_config = self.saved["connection"] == "auto" and bool(trusted.hostname() and not trusted.SECRET.is_file())
        except (ValueError, OSError):
            needs_config = True
        if needs_config:
            self.server_stopped()
            self.set_status("Check DuckDNS settings")
            return
        self.remember.setEnabled(False)
        self.allow_power.setEnabled(False)
        self.allow_projection.setEnabled(False)
        self.allow_input.setEnabled(False)
        self.allow_clipboard.setEnabled(False)
        self.allow_routines.setEnabled(False)
        self.allow_files.setEnabled(False)
        self.connection.setEnabled(False)
        self.dns_button.setEnabled(False)
        self.ready_buffer = ""
        self.logs.appendPlainText("Starting NEXUS…")

        self.set_status("Starting Server...")
        self.status.setStyleSheet("background-color: #111827; padding: 3px; color: #f59e0b;")

        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)

        self.management_token = secrets.token_urlsafe(32)

        environment = QProcessEnvironment.systemEnvironment()

        environment.insert("NEXUS_CONNECTION", self.saved["connection"])
        environment.insert("NEXUS_MANAGEMENT_TOKEN", self.management_token)
        environment.insert("NEXUS_APPROVAL_GATE", self.approval_name)

        environment.insert("NEXUS_POWER", "1" if self.allow_power.isChecked() else "0")
        environment.insert("NEXUS_PROJECTION", "1" if self.allow_projection.isChecked() else "0")
        environment.insert("NEXUS_INPUT", "1" if self.allow_input.isChecked() else "0")
        environment.insert("NEXUS_FILES", "1" if self.allow_files.isChecked() else "0")
        environment.insert("NEXUS_CLIPBOARD", "1" if self.allow_clipboard.isChecked() else "0")
        environment.insert("NEXUS_ROUTINES", "1" if self.allow_routines.isChecked() else "0")
        self.server.setProcessEnvironment(environment)

        self.server.start(str(Path(sys.executable).with_name("pythonw.exe")), ["-u", str(BASE_DIR / "start_nexus.py")])

    # Server process started

    def server_started(self):
        if self.stopping:
            self.server.kill()
            return

        self.set_status("Initializing Server...")
        self.status.setStyleSheet("background-color: #111827; padding: 3px; color: #f59e0b;")

        self.stop_button.setEnabled(True)
        self.pair_button.setEnabled(False)

    # Generate and display pairing QR code

    def show_pairing_qr(self):

        try:

            request = urllib.request.Request(
                "http://127.0.0.1:5000/api/local/pairing/generate",
                data=b"",
                headers={"X-Nexus-Management-Token": self.management_token},
                method="POST",
            )

            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

            with opener.open(request, timeout=3) as response:

                pairing_data = json.loads(response.read())

            qr = qrcode.QRCode(box_size=6, border=4)

            pairing_url = (
                pairing_data["server"].rstrip("/")
                + "/pair#"
                + urlencode({"token": pairing_data["token"]})
            )

            qr.add_data(pairing_url)
            qr.make(fit=True)

            image = qr.make_image(fill_color="black", back_color="white")

            buffer = BytesIO()
            image.save(buffer, format="PNG")

            pixmap = QPixmap()

            if not pixmap.loadFromData(buffer.getvalue()):
                raise RuntimeError("Unable to load QR code.")

            dialog = QDialog(self)

            dialog.setWindowTitle("Pair New Device")
            dialog.resize(450, 500)

            layout = QVBoxLayout(dialog)

            title = QLabel("Scan to pair · " + pairing_data["server"].split("/")[2])
            title.setWordWrap(True)

            title.setAlignment(Qt.AlignmentFlag.AlignCenter)

            title.setStyleSheet("font-size: 22px; font-weight: bold;")

            qr_label = QLabel()
            qr_label.setPixmap(pixmap)

            qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

            instruction = QLabel()
            timer = QTimer(dialog)

            def countdown():
                remaining = max(0, pairing_data["expires_at"] - int(time.time()))
                if remaining:
                    instruction.setText(f"Scan within {remaining} seconds. Approve the device on this PC.")
                else:
                    timer.stop()
                    qr_label.clear()
                    instruction.setText("Code expired. Close and choose Pair New Device for a new code.")

            timer.timeout.connect(countdown)
            timer.start(1000)
            countdown()

            instruction.setWordWrap(True)

            instruction.setAlignment(Qt.AlignmentFlag.AlignCenter)

            close_button = QPushButton("Close")

            close_button.clicked.connect(dialog.accept)

            layout.addWidget(title)
            layout.addWidget(qr_label)
            layout.addWidget(instruction)
            layout.addWidget(close_button)

            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            self.pair_dialog = dialog
            try:
                dialog.exec()
            finally:
                self.pair_dialog = None

        except Exception as error:

            QMessageBox.critical(self, "Pairing Error", str(error))

    def screen_request(self, payload=None):
        headers = {"X-Nexus-Management-Token": self.management_token,
                   "Content-Type": "application/json"}
        req = urllib.request.Request(
            "http://127.0.0.1:5000/api/local/screen",
            data=None if payload is None else json.dumps(payload).encode(),
            headers=headers,
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=3) as response:
            return json.loads(response.read())

    def clear_sharing(self):
        self.share_timer.stop()
        self.share_button.setText("Share Screen")
        self.share_button.setStyleSheet("")
        self.stop_share_action.setVisible(False)
        self.tray.setToolTip(f"NEXUS · {self.status.text()}")

    def stop_sharing(self):
        try:
            self.screen_request({"stop": True})
        except OSError:
            self.stop_server()
        self.clear_sharing()

    def toggle_sharing(self):
        with self.approval_gate:
            self._toggle_sharing()

    def _toggle_sharing(self):
        if self.share_timer.isActive():
            self.stop_sharing()
            return
        if self.status.text() != "Server Online":
            return
        try:
            choices = self.screen_request()
            viewers = {f"{d['name']} · #{d['id']}": d['id'] for d in choices['devices']}
            monitors = {}
            for d in choices["displays"]:
                l, t, r, b = d["box"]
                monitors[f"{d['name']} · {r-l} × {b-t}"] = d["name"]
            if not viewers or not monitors:
                QMessageBox.information(self, "Screen sharing", "Pair a device and connect a display first.")
                return
            viewer, ok = QInputDialog.getItem(self, "Share Screen", "Choose a paired device",
                                              list(viewers), 0, False)
            if not ok:
                return
            display, ok = QInputDialog.getItem(self, "Share Screen", "Display to share",
                                               list(monitors), 0, False)
            if not ok:
                return
            confirm = QMessageBox(self)
            confirm.setTextFormat(Qt.TextFormat.PlainText)
            confirm.setWindowTitle("Allow screen sharing?")
            confirm.setText(f"Share {display} with {viewer} for 10 minutes?\n\n"
                            "Everything on that display will be visible, including notifications. "
                            "The viewer can save screenshots. Stop sharing here or in the tray.")
            confirm.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
            confirm.setDefaultButton(QMessageBox.No)
            if confirm.exec() != QMessageBox.Yes:
                return
            result = self.screen_request({"device": viewers[viewer], "monitor": monitors[display]})
            self.share_timer.start(result["seconds"] * 1000)
            self.share_button.setText(f"Stop sharing · {viewer[:36]}")
            self.share_button.setStyleSheet("background-color:#ae2048;")
            self.stop_share_action.setVisible(True)
            self.tray.setToolTip("NEXUS · Screen sharing enabled")
            self.tray.showMessage("Screen sharing enabled", "Use Stop sharing in the tray to end access.")
        except (ValueError, KeyError, OSError) as error:
            self.stop_sharing()
            QMessageBox.warning(self, "Screen sharing unavailable", str(error))


    def review_removal(self, item, opener, headers):
        def plain(value):
            return "".join(ch if ch.isprintable() else " " for ch in str(value))[:240]

        manual = item["kind"] == "settings"
        message = QMessageBox(self)
        message.setWindowTitle("NEXUS · Windows uninstall request")
        message.setTextFormat(Qt.TextFormat.PlainText)
        message.setIcon(QMessageBox.Warning)
        action = "Open Windows Settings to remove" if manual else "Uninstall"
        warning = ("Choose the exact app in Installed apps and confirm there." if manual else
                   "This may remove app data or other apps in the same package. Save your work first.")
        message.setText(
            f'{action} {plain(item["product"])}?\n\n'
            f'App: {plain(item["app"])}\nLocation: {plain(item["location"])}\n'
            f'Requested by device #{item["number"]}: {plain(item["device"])}\n\n{warning}'
        )
        message.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        message.setDefaultButton(QMessageBox.No)
        expiry = QTimer(message)
        expiry.setSingleShot(True)
        expiry.timeout.connect(message.reject)
        expiry.start(item["seconds"] * 1000)
        with self.approval_gate:
            approved = message.exec() == QMessageBox.Yes
        expiry.stop()
        message.deleteLater()
        decision = urllib.request.Request(
            "http://127.0.0.1:5000/api/local/uninstall/decide",
            data=json.dumps(dict(request_id=item["request_id"], approved=approved)).encode(),
            headers={**headers, "Content-Type": "application/json"},
        )
        with opener.open(decision, timeout=3) as response:
            self.logs.appendPlainText("Uninstall request: " + json.load(response)["status"])

    def check_pairing_requests(self):
        if self.approval_active:
            return

        if self.server.state() != QProcess.ProcessState.Running:
            return

        if self.status.text() != "Server Online":
            return

        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

            headers = {"X-Nexus-Management-Token": self.management_token}

            request = urllib.request.Request(
                "http://127.0.0.1:5000/api/local/pairing/pending", headers=headers
            )

            with opener.open(request, timeout=2) as response:
                result = json.loads(response.read())

            self.update_presence(result.get("active_devices", []))
            if self.share_timer.isActive() and not result.get("sharing"):
                self.clear_sharing()
            if result.get("uninstall"):
                self.approval_active = True
                self.review_removal(result["uninstall"], opener, headers)
                return
            pending = result.get("requests", [])

            if not pending:
                return

            self.approval_active = True

            if getattr(self, "pair_dialog", None):
                self.pair_dialog.accept()
            device = pending[0]

            message = QMessageBox(self)
            message.setWindowTitle("NEXUS Device Authorization")
            message.setTextFormat(Qt.TextFormat.PlainText)
            message.setText(
                f"Device: {device['device_name']}\n\n"
                "Allow this device to pair with your computer?"
            )
            message.setStandardButtons(
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            message.setDefaultButton(QMessageBox.StandardButton.No)
            read_only = QCheckBox("Read-only · View status without PC control")
            message.setCheckBox(read_only)

            with self.approval_gate:
                approved = message.exec() == QMessageBox.StandardButton.Yes

            payload = json.dumps(
                {"request_id": device["request_id"], "approved": approved, "read_only": read_only.isChecked()}
            ).encode("utf-8")

            request = urllib.request.Request(
                "http://127.0.0.1:5000/api/local/pairing/decide",
                data=payload,
                headers={**headers, "Content-Type": "application/json"},
                method="POST",
            )

            with opener.open(request, timeout=3) as response:
                result = json.loads(response.read())

            self.logs.appendPlainText(
                f"Pairing {result['status']}: " f"{device['device_name']}"
            )

        except Exception as error:
            self.update_presence([])
            self.logs.appendPlainText(f"Pairing check: {error}")

        finally:
            self.approval_active = False

    # Stop NEXUS and its child processes

    def stop_server(self):
        self.stopping = True
        self.retry_now.hide()
        self.retry.stop()
        self.retry_delay = self.saved["retry"] * 1000
        self.set_status("Stopping Server...")
        self.stop_button.setEnabled(False)
        self.pair_button.setEnabled(False)
        if self.server.state() == QProcess.ProcessState.NotRunning:
            self.server_stopped()
        else:
            # Closing the supervisor closes its Windows job and stops only
            # NEXUS services. A recursive taskkill also kills launched apps.
            self.server.kill()

    # Server stopped

    def server_stopped(self, code=0, *args):
        if getattr(self, "pair_dialog", None):
            self.pair_dialog.reject()
        self.update_presence([])
        self.share_button.setEnabled(False)
        self.clear_sharing()
        if code == 75 and not self.quitting and not self.stopping:
            self.set_status(f"Network unavailable · retry in {self.retry_delay // 1000}s")
            self.status.setStyleSheet("background-color: #111827; padding: 3px; color: #f59e0b;")
            self.start_button.setEnabled(False)
            self.retry_now.show()
            self.pair_button.setEnabled(False)
            self.stop_button.setEnabled(True)
            self.logs.appendPlainText(f"Retrying in {self.retry_delay // 1000}s…")
            self.retry.start(self.retry_delay)
            self.retry_delay = min(15000, self.retry_delay * 2)
            return
        self.retry_now.hide()
        self.stopping = False
        self.remember.setEnabled(True)
        self.allow_power.setEnabled(True)
        self.allow_projection.setEnabled(True)
        self.allow_input.setEnabled(True)
        self.allow_clipboard.setEnabled(True)
        self.allow_routines.setEnabled(True)
        self.allow_files.setEnabled(True)
        self.connection.setEnabled(True)
        self.dns_button.setEnabled(True)

        self.set_status("Server Offline")
        self.status.setStyleSheet("background-color: #111827; padding: 3px; color: #ef4444;")

        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.pair_button.setEnabled(False)

    # Display server logs

    def read_logs(self):

        output = bytes(self.server.readAllStandardOutput()).decode(
            "utf-8", errors="replace"
        )

        self.logs.appendPlainText(output.rstrip())

        self.ready_buffer = getattr(self, "ready_buffer", "") + output
        lines = self.ready_buffer.split("\n")
        self.ready_buffer = lines.pop()[-128:]
        if any(line.strip() == "NEXUS_READY" for line in lines):

            if self.stop_button.isEnabled():

                self.retry_delay = self.saved["retry"] * 1000
                self.set_status("Server Online")
                self.status.setStyleSheet("background-color: #111827; padding: 3px; color: #22c55e;")

                self.share_button.setEnabled(True)
                self.pair_button.setEnabled(True)

    # Handle server errors

    def server_error(self, error):

        if self.stopping:
            return
        self.logs.appendPlainText(self.server.errorString())

        if self.server.state() == QProcess.ProcessState.NotRunning:
            self.server_stopped()

    # Handle application closing

    def closeEvent(self, event):
        if not self.quitting and self.tray.isVisible() and QSystemTrayIcon.isSystemTrayAvailable():
            event.ignore()
            self.hide()
            self.tray.showMessage("NEXUS", "Running in the tray. Choose Quit NEXUS to exit.")
            return

        if self.server.state() != QProcess.ProcessState.NotRunning:

            self.stop_server()

            if not self.server.waitForFinished(5000):

                QMessageBox.warning(
                    self,
                    "Shutdown Error",
                    "NEXUS could not stop completely. " "Please try again.",
                )

                event.ignore()
                return

        event.accept()


def main(instance_name=r"Local\NEXUS.Controller.Show"):
    import win32api
    import win32event
    import winerror

    # A second launch signals the existing controller instead of competing for ports.
    wake = win32event.CreateEvent(None, False, False, instance_name)
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        win32event.SetEvent(wake)
        sys.exit(0)
    app = QApplication(sys.argv)

    window = NexusDesktop()
    def check_wake():
        if win32event.WaitForSingleObject(wake, 0) == win32event.WAIT_OBJECT_0:
            window.restore_window()

    wake_timer = QTimer(window)
    wake_timer.timeout.connect(check_wake)
    wake_timer.start(500)
    QTimer.singleShot(0, lambda: window.begin("--startup" in sys.argv))

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
