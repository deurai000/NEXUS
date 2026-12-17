import json
import os
import secrets
import subprocess
import sys
import urllib.request
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode

import qrcode
from PySide6.QtCore import QProcess, QProcessEnvironment, Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from controllers import exchange, startup, trusted

BASE_DIR = Path(__file__).resolve().parent


class NexusDesktop(QWidget):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("NEXUS Control · 4.1.0")
        self.setWindowIcon(QIcon(str(BASE_DIR / "static/icons/icon-192.png")))
        self.quitting = False
        self.retry = QTimer(self)
        self.retry.setSingleShot(True)
        self.retry.timeout.connect(self.start_server)
        self.retry_delay = 3000
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.menu = QMenu(self)
        self.menu.addAction("Show NEXUS", self.restore_window)
        self.stop_share_action = self.menu.addAction("Stop sharing", self.stop_sharing)
        self.stop_share_action.setVisible(False)
        self.menu.addAction("Quit NEXUS", self.quit_app)
        self.tray.setContextMenu(self.menu)
        self.tray.setToolTip("NEXUS · PC Controller")
        self.tray.activated.connect(self.tray_click)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        self.resize(600, 500)

        self.server = QProcess(self)
        self.management_token = secrets.token_urlsafe(32)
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
        self.autostart = QCheckBox("Start NEXUS and its server at Windows sign-in")
        self.autostart.setChecked(startup.enabled())
        self.autostart.clicked.connect(self.toggle_startup)
        layout.addWidget(self.autostart)
        self.allow_input = QCheckBox("Allow paired devices to control mouse and keyboard")
        self.allow_clipboard = QCheckBox("Allow paired devices to read and replace clipboard text")
        self.allow_routines = QCheckBox("Allow paired devices to schedule workspace launches on this PC")
        self.allow_files = QCheckBox("Allow paired devices to send files and read Outbox")
        self.transfer_button = QPushButton("Open Inbox and Outbox folder")
        self.transfer_button.clicked.connect(self.open_transfer)
        for control in (self.allow_input, self.allow_files, self.allow_clipboard, self.allow_routines, self.transfer_button):
            layout.addWidget(control)
        self.dns_button = QPushButton("Configure DuckDNS HTTPS")
        self.dns_button.clicked.connect(self.configure_dns)
        layout.addWidget(self.dns_button)
        layout.addWidget(self.start_button)
        layout.addWidget(self.pair_button)
        self.share_button = QPushButton("Share Screen")
        self.share_button.setEnabled(False)
        self.share_button.clicked.connect(self.toggle_sharing)
        self.share_timer = QTimer(self)
        self.share_timer.setSingleShot(True)
        self.share_timer.timeout.connect(self.clear_sharing)
        layout.addWidget(self.share_button)
        layout.addWidget(self.stop_button)
        layout.addWidget(self.logs)

        self.setLayout(layout)

        self.start_button.clicked.connect(self.start_server)

        self.stop_button.clicked.connect(self.stop_server)

        self.pair_button.clicked.connect(self.show_pairing_qr)

        self.server.started.connect(self.server_started)

        self.server.finished.connect(self.server_stopped)

        self.server.readyReadStandardOutput.connect(self.read_logs)

        self.server.errorOccurred.connect(self.server_error)

        self.setStyleSheet("""
            QWidget {
                background-color: #111827;
                color: white;
                font-size: 16px;
            }

            QPushButton {
                background-color: #2563eb;
                border: none;
                border-radius: 10px;
                padding: 15px;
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
        """)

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
        self.retry.stop()
        if self.close():
            QApplication.quit()
        else:
            self.quitting = False

    def configure_dns(self):
        host, ok = QInputDialog.getText(self, "Trusted HTTPS", "Your DuckDNS hostname",
                                        text=trusted.hostname() or "")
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

        if trusted.hostname() and not trusted.SECRET.exists():
            if not self.configure_dns():
                return
        self.retry.stop()
        self.allow_input.setEnabled(False)
        self.allow_clipboard.setEnabled(False)
        self.allow_routines.setEnabled(False)
        self.allow_files.setEnabled(False)
        self.dns_button.setEnabled(False)
        self.logs.clear()

        self.status.setText("Starting Server...")
        self.status.setStyleSheet("color: #f59e0b;")

        self.start_button.setEnabled(False)

        self.management_token = secrets.token_urlsafe(32)

        environment = QProcessEnvironment.systemEnvironment()

        environment.insert("NEXUS_MANAGEMENT_TOKEN", self.management_token)

        environment.insert("NEXUS_INPUT", "1" if self.allow_input.isChecked() else "0")
        environment.insert("NEXUS_FILES", "1" if self.allow_files.isChecked() else "0")
        environment.insert("NEXUS_CLIPBOARD", "1" if self.allow_clipboard.isChecked() else "0")
        environment.insert("NEXUS_ROUTINES", "1" if self.allow_routines.isChecked() else "0")
        self.server.setProcessEnvironment(environment)

        self.server.start(str(Path(sys.executable).with_name("pythonw.exe")), ["-u", str(BASE_DIR / "start_nexus.py")])

    # Server process started

    def server_started(self):

        self.status.setText("Initializing Server...")
        self.status.setStyleSheet("color: #f59e0b;")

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

            title = QLabel("Scan to connect to NEXUS")

            title.setAlignment(Qt.AlignmentFlag.AlignCenter)

            title.setStyleSheet("font-size: 22px; font-weight: bold;")

            qr_label = QLabel()
            qr_label.setPixmap(pixmap)

            qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

            instruction = QLabel("This pairing code expires after 120 seconds.")

            instruction.setWordWrap(True)

            instruction.setAlignment(Qt.AlignmentFlag.AlignCenter)

            close_button = QPushButton("Close")

            close_button.clicked.connect(dialog.accept)

            layout.addWidget(title)
            layout.addWidget(qr_label)
            layout.addWidget(instruction)
            layout.addWidget(close_button)

            dialog.exec()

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
        self.tray.setToolTip("NEXUS · PC Controller")

    def stop_sharing(self):
        try:
            self.screen_request({"stop": True})
        except OSError:
            self.stop_server()
        self.clear_sharing()

    def toggle_sharing(self):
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

            if self.share_timer.isActive() and not result.get("sharing"):
                self.clear_sharing()
            pending = result.get("requests", [])

            if not pending:
                return

            self.approval_active = True

            device = pending[0]

            message = QMessageBox(self)
            message.setWindowTitle("NEXUS Device Authorization")
            message.setTextFormat(Qt.TextFormat.PlainText)
            message.setText(
                f"Device: {device['device_name']}\n\n"
                "Allow this device to control your computer?"
            )
            message.setStandardButtons(
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            message.setDefaultButton(QMessageBox.StandardButton.No)

            approved = message.exec() == QMessageBox.StandardButton.Yes

            payload = json.dumps(
                {"request_id": device["request_id"], "approved": approved}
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
            self.logs.appendPlainText(f"Pairing check: {error}")

        finally:
            self.approval_active = False

    # Stop NEXUS and its child processes

    def stop_server(self):

        if self.retry.isActive():
            self.retry.stop()
            self.server_stopped()
            return
        self.status.setText("Stopping Server...")
        self.status.setStyleSheet("color: #f59e0b;")

        self.stop_button.setEnabled(False)
        self.pair_button.setEnabled(False)

        pid = self.server.processId()

        if not pid:
            self.server_stopped()
            return

        try:

            result = subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True,
                text=True,
                timeout=10,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )

            if result.returncode != 0:

                if self.server.state() != QProcess.ProcessState.NotRunning:
                    raise RuntimeError(
                        result.stderr.strip()
                        or result.stdout.strip()
                        or "Unable to stop server."
                    )

        except Exception as error:

            self.logs.appendPlainText(f"Shutdown error: {error}")

            self.status.setText("Shutdown Failed")
            self.status.setStyleSheet("color: #ef4444;")

            self.stop_button.setEnabled(True)

    # Server stopped

    def server_stopped(self, code=0, *args):
        self.share_button.setEnabled(False)
        self.clear_sharing()
        if code == 75 and not self.quitting and self.stop_button.isEnabled():
            self.status.setText("Network unavailable · reconnecting")
            self.pair_button.setEnabled(False)
            self.retry.start(self.retry_delay)
            self.retry_delay = min(60000, self.retry_delay * 2)
            return
        self.allow_input.setEnabled(True)
        self.allow_clipboard.setEnabled(True)
        self.allow_routines.setEnabled(True)
        self.allow_files.setEnabled(True)
        self.dns_button.setEnabled(True)

        self.status.setText("Server Offline")
        self.status.setStyleSheet("color: #ef4444;")

        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.pair_button.setEnabled(False)

    # Display server logs

    def read_logs(self):

        output = bytes(self.server.readAllStandardOutput()).decode(
            "utf-8", errors="replace"
        )

        self.logs.appendPlainText(output.rstrip())

        if "NEXUS_READY" in self.logs.toPlainText():

            if self.stop_button.isEnabled():

                self.retry_delay = 3000
                self.status.setText("Server Online")
                self.status.setStyleSheet("color: #22c55e;")

                self.share_button.setEnabled(True)
                self.pair_button.setEnabled(True)

    # Handle server errors

    def server_error(self, error):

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


if __name__ == "__main__":

    import win32api
    import win32event
    import winerror

    # A second launch signals the existing controller instead of competing for ports.
    wake = win32event.CreateEvent(None, False, False, r"Local\NEXUS.Controller.Show")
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
    if "--startup" in sys.argv:
        if not window.tray.isVisible():
            window.show()
        QTimer.singleShot(0, window.start_server)
    else:
        window.show()

    sys.exit(app.exec())
