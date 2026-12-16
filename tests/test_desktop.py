import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import win32event
from PySide6.QtWidgets import QApplication
from desktop import NexusDesktop, QSystemTrayIcon
import start_nexus


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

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

    def test_second_launch(self):
        event = win32event.CreateEvent(None, False, False, r"Local\NEXUS.Controller.Show")
        result = subprocess.run([sys.executable, str(Path(start_nexus.__file__).with_name("desktop.py"))],
                                timeout=20, check=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(win32event.WaitForSingleObject(event, 1000), win32event.WAIT_OBJECT_0)

    @patch("start_nexus.get_network_info", return_value={"ip": None})
    @patch("start_nexus.create_job")
    @patch("start_nexus.check_ports")
    @patch("start_nexus.trusted.hostname", return_value=None)
    @patch("start_nexus.shutil.which", return_value="caddy")
    def test_offline_retry_code(self, *args):
        self.assertEqual(start_nexus.start_nexus(), 75)

