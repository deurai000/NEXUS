import subprocess
import uuid
import tempfile
from controllers import auth, preferences
from PySide6.QtWidgets import QMessageBox
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import win32event
from PySide6.QtWidgets import QApplication

import start_nexus
from desktop import NexusDesktop


class DesktopTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(preferences, "FILE", Path(folder) / "preferences.json"))
        settings = patch("start_nexus.load_settings")
        self.load_settings = settings.start()
        self.addCleanup(settings.stop)

    def window(self):
        w = NexusDesktop()
        self.addCleanup(w.tray.hide)
        self.addCleanup(w.hide)
        return w

    def test_local_mode_survives_restart(self):
        w = self.window()
        w.connection.setCurrentIndex(w.connection.findData("lan"))
        w.choose_connection()
        restored = self.window()
        self.assertEqual(restored.connection.currentData(), "lan")
        self.assertTrue(restored.dns_button.isHidden())
        with patch("desktop.trusted.hostname", side_effect=AssertionError), patch.object(restored.server, "start"):
            restored.start_server()
            self.assertFalse(restored.connection.isEnabled())
            self.assertEqual(restored.server.processEnvironment().value("NEXUS_CONNECTION"), "lan")
            restored.server_stopped()
            self.assertTrue(restored.connection.isEnabled())

    def test_preferences_survive_reopen(self):
        w = self.window()
        w.theme.setCurrentText("Light")
        w.retry_choice.setCurrentIndex(1)
        w.history.setCurrentIndex(0)
        w.auto_server.click()
        w.allow_power.click()
        self.assertFalse(self.window().allow_power.isChecked())
        w.remember.click()
        restored = self.window()
        self.assertTrue(restored.allow_power.isChecked())
        self.assertFalse(restored.allow_input.isChecked())
        self.assertEqual(restored.theme.currentText(), "Light")
        self.assertEqual(restored.logs.maximumBlockCount(), 100)
        self.assertEqual(restored.retry_delay, 5000)
        with patch.object(restored, "start_server") as start, patch("desktop.trusted") as dns:
            dns.hostname.return_value = "test.duckdns.org"
            restored.begin(True)
            start.assert_not_called()
        restored.remember.click()
        self.assertTrue(restored.allow_power.isChecked())
        self.assertEqual(preferences.load()["grants"], [])
        self.assertFalse(self.window().allow_power.isChecked())

    def test_reject_invalid_preferences(self):
        for fields in (dict(theme="blue"), dict(retry=True), dict(history=0),
                       dict(auto_server=1), dict(remember="false"), dict(grants=["files"]),
                       dict(remember=True, grants=["admin"]), dict(token="private")):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                preferences.save({**preferences.defaults(), **fields})
        preferences.FILE.write_text("{broken")
        w = self.window()
        with patch.object(w, "start_server") as start, patch("desktop.trusted"):
            w.begin(True)
            start.assert_not_called()
        self.assertEqual(w.tabs.currentIndex(), 4)
        self.assertFalse(any(box.isChecked() for box in w.grant_boxes.values()))
        self.assertIn("preferences.json", w.logs.toPlainText())
        self.assertEqual(preferences.FILE.read_text(), "{broken")

    def test_save_failure_restores_previous_choices(self):
        w = self.window()
        w.allow_input.click()
        self.assertFalse(preferences.FILE.exists())
        w.remember.click()
        with patch.object(Path, "replace", side_effect=OSError), patch.object(QMessageBox, "warning") as warning:
            w.allow_input.click()
            warning.assert_called_once()
        self.assertTrue(w.allow_input.isChecked())
        self.assertEqual(preferences.load()["grants"], ["input"])

    def test_access_editor_applies_read_only(self):
        from PySide6.QtWidgets import QCheckBox, QDialog
        with tempfile.TemporaryDirectory() as folder, patch.object(auth, "DB_PATH", Path(folder) / "test.db"):
            auth.initialize_database()
            token = auth.authorize_device("Test")
            w = self.window()
            w.tabs.setCurrentIndex(2)
            w.device_list.setCurrentRow(0)
            def accept(dialog):
                next(box for box in dialog.findChildren(QCheckBox) if box.text().startswith("Read-only")).click()
                return QDialog.Accepted
            with patch.object(QDialog, "exec", accept):
                w.edit_access()
            self.assertEqual(auth.validate_device(token)["policy"], "")
            self.assertIn("Read-only", w.device_list.item(0).text())

    def test_device_selection_and_confirmation(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(auth, "DB_PATH", Path(folder) / "test.db"):
            w = NexusDesktop()
            self.addCleanup(w.tray.hide)
            w.tabs.setCurrentIndex(2)
            self.assertFalse(w.revoke.isEnabled())
            auth.initialize_database()
            tokens = [auth.authorize_device("Phone") for _ in range(2)]
            w.refresh_devices()
            self.assertEqual(w.device_list.count(), 2)
            w.device_list.setCurrentRow(0)
            w.show()
            w.update_presence([1, 2])
            self.assertIn("2 active", w.device_summary.text())
            self.assertIn("Active now", w.device_list.currentItem().text())
            w.update_presence([])
            self.assertIn("Last seen", w.device_list.currentItem().text())
            w.hide()
            with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
                w.revoke.click()
            self.assertEqual(len(auth.get_devices()), 2)
            selected = auth.get_devices()[0]["id"]
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
                w.revoke.click()
            self.assertEqual(w.device_list.count(), 1)
            self.assertFalse(w.revoke.isEnabled())
            for token in tokens:
                self.assertEqual(bool(auth.validate_device(token)), tokens.index(token) + 1 != selected)

    def test_tray_controls_follow_server(self):
        w = NexusDesktop()
        self.addCleanup(w.tray.hide)
        w.sync_tray()
        self.assertTrue(w.tray_start.isEnabled())
        self.assertFalse(w.tray_stop.isEnabled())
        w.start_button.setEnabled(False)
        w.server_started()
        w.sync_tray()
        self.assertFalse(w.tray_start.isEnabled())
        self.assertTrue(w.tray_stop.isEnabled())
        self.assertIn(w.status.text(), w.tray.toolTip())
        w.server_stopped()
        self.assertIn("Offline", w.tray.toolTip())

    def test_power_and_projection_start_disabled(self):
        w = NexusDesktop()
        self.addCleanup(lambda: w.tray.hide())
        self.assertFalse(w.allow_power.isChecked())
        self.assertFalse(w.allow_projection.isChecked())

    def test_invalid_settings_stop_before_launch(self):
        self.load_settings.side_effect = RuntimeError("Invalid settings")
        with patch("start_nexus.subprocess.Popen") as child:
            self.assertEqual(start_nexus.start_nexus(), 1)
            child.assert_not_called()

    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def test_manual_retry_cancels_scheduled_restart(self):
        w = self.window()
        w.server_stopped(75)
        self.assertFalse(w.retry_now.isHidden())
        self.assertTrue(w.retry.isActive())
        with patch("desktop.trusted.hostname", return_value=None), patch.object(w.server, "start") as start:
            w.retry_now.click()
            start.assert_called_once()
        self.assertTrue(w.retry_now.isHidden())
        self.assertFalse(w.retry.isActive())
        w.server_stopped(75)
        w.stop_server()
        self.assertTrue(w.retry_now.isHidden())
        self.assertFalse(w.retry.isActive())
        self.assertTrue(w.start_button.isEnabled())

    def test_retry_and_stop(self):
        w = NexusDesktop()
        w.server_started()
        w.server_stopped(75)
        self.assertTrue(w.retry.isActive())
        self.assertFalse(w.pair_button.isEnabled())
        w.stop_server()
        self.assertFalse(w.retry.isActive())
        self.assertTrue(w.start_button.isEnabled())
        w.tray.hide()

    def test_retry_exit_code_reaches_supervisor(self):
        result = subprocess.run(
            [sys.executable, "-B", "-c",
             "import start_nexus; start_nexus.create_job(); raise SystemExit(75)"],
            cwd=Path(start_nexus.__file__).parent, timeout=15)
        self.assertEqual(result.returncode, 75)

    def test_auto_start_and_manual_stop(self):
        w = NexusDesktop()
        self.addCleanup(lambda: w.tray.hide())
        with patch("desktop.trusted.hostname", return_value="pc.duckdns.org"), \
                patch("desktop.trusted.SECRET") as secret, patch.object(w, "start_server") as start:
            secret.is_file.return_value = True
            with patch.object(w, "show"):
                w.begin()
                w.begin(True)
                self.assertEqual(start.call_count, 2)
                secret.is_file.return_value = False
                w.begin()
                self.assertEqual(start.call_count, 2)
            w.server_started()
            w.server_stopped(75)
            self.assertTrue(w.retry.isActive())
            w.stop_server()
            self.assertFalse(w.retry.isActive())

    def test_ip_change_restarts_services(self):
        old = dict(ip="192.168.1.2", hostname="test", url="https://test.invalid")
        with patch.object(start_nexus, "create_job"), patch.object(start_nexus, "check_ports"), \
                patch.object(start_nexus, "configure_caddy", return_value=old), \
                patch.object(start_nexus.trusted, "hostname", return_value="pc.duckdns.org"), \
                patch.object(start_nexus.trusted, "CADDY"), \
                patch.object(start_nexus.trusted, "proxy_environment", return_value={}), \
                patch.object(start_nexus.trusted, "wait_trusted"), \
                patch.object(start_nexus, "wait_for_port"), \
                patch.object(start_nexus, "get_network_info", return_value={"ip": "192.168.2.7"}), \
                patch.object(start_nexus.subprocess, "Popen") as child:
            child.return_value.poll.return_value = None
            self.assertEqual(start_nexus.start_nexus(), 75)
            self.assertEqual(child.return_value.terminate.call_count, 2)

    def test_second_launch(self):
        # A running NEXUS instance must not consume this test's wake signal.
        name = "Local\\NEXUS.Test." + uuid.uuid4().hex
        event = win32event.CreateEvent(None, False, False, name)
        result = subprocess.run(
            [sys.executable, "-B", "-c", "import desktop,sys; desktop.main(sys.argv[1])", name],
            cwd=Path(start_nexus.__file__).parent, timeout=20, check=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(win32event.WaitForSingleObject(event, 1000), win32event.WAIT_OBJECT_0)

    @patch("start_nexus.get_network_info", return_value={"ip": None})
    @patch("start_nexus.create_job")
    @patch("start_nexus.check_ports")
    @patch("start_nexus.trusted.hostname", return_value=None)
    @patch("start_nexus.shutil.which", return_value="caddy")
    def test_offline_retry_code(self, *args):
        self.assertEqual(start_nexus.start_nexus(), 75)

