import unittest
from pathlib import Path
from unittest.mock import patch

from controllers import applications as apps, windows_apps as native


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.multiple(apps, _apps={}, _expires=0, _degraded=False))
        self.program = Path("C:/Programs/Example/Example.exe")
        self.packaged = "Vendor.Reader_123456789abcd!Reader"
        self.scan = self.enterContext(patch.object(native, "installed", return_value=[
            ("Example", self.program, None),
            ("Duplicate shortcut", self.program, None),
            ("Reader", self.packaged, b"shell-id"),
        ]))
        self.enterContext(patch.object(apps, "APPLICATIONS", {}))

    def test_private_stable_ids_and_refresh(self):
        first = apps.listing()
        self.assertEqual(first, apps.listing())
        self.scan.assert_called_once()
        rows = [item for item in first["apps"] if not item["web"]]
        self.assertEqual([item["name"] for item in rows], ["Example", "Reader"])
        for row in rows:
            self.assertEqual(set(row), {"name", "id", "web"})
            self.assertRegex(row["id"], r"^app-[0-9a-f]{24}$")
        self.scan.return_value.pop(1)
        self.scan.return_value.reverse()
        self.assertEqual(first, apps.listing(refresh=True))
        self.scan.return_value.clear()
        apps.listing(refresh=True)
        self.assertFalse(apps.listed(rows[0]["id"]))

    def test_existing_ids(self):
        with patch.object(apps, "APPLICATIONS", {"vscode": ("VS Code", [self.program])}), \
                patch.object(native, "executable", return_value=self.program):
            self.scan.return_value.append(("Calculator", "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App", b"calc"))
            catalog = apps.catalog()
            self.assertEqual(catalog["vscode"].source, self.program)
            self.assertEqual(catalog["calculator"].source, b"calc")
            self.assertEqual(len(catalog), 3)

    def test_only_registered_targets(self):
        with patch.object(apps.subprocess, "Popen") as run, \
                patch.object(native, "open_package") as activate, \
                patch.object(native, "executable", return_value=self.program) as resolve:
            for raw in (str(self.program), self.packaged, "app-unknown", "https://example.org"):
                self.assertFalse(apps.launch_application(raw)["success"])
                self.assertIsNone(apps.app_icon(raw))
            run.assert_not_called()
            activate.assert_not_called()
            ids = {row["name"]: row["id"] for row in apps.listing()["apps"]}
            self.assertTrue(apps.launch_application(ids["Reader"])["success"])
            activate.assert_called_once_with(b"shell-id")
            self.assertTrue(apps.launch_application(ids["Example"])["success"])
            run.assert_called_once_with([str(self.program)], cwd=str(self.program.parent), shell=False)
            resolve.return_value = None
            self.assertFalse(apps.launch_application(ids["Example"])["success"])
            self.assertEqual(run.call_count, 1)

    def test_discovery_failure_preserves_last_catalog(self):
        self.scan.side_effect = OSError()
        self.assertTrue(apps.listing()["limited"])
        self.scan.side_effect = None
        healthy = apps.listing(refresh=True)
        self.assertFalse(healthy["limited"])
        self.scan.side_effect = OSError()
        self.assertEqual(apps.listing(refresh=True)["apps"], healthy["apps"])

    def test_workspace_requires_present_targets(self):
        with patch.object(apps, "APPLICATIONS", {"missing": ("Missing", [self.program])}), \
                patch.object(native, "executable", return_value=None):
            self.assertFalse(apps.listed("missing"))
            self.assertTrue(apps.listed("github"))
            self.assertTrue(apps.listed(apps._identifier(self.program)))

    def test_ignore_invalid_executables(self):
        for item in (None, "file.exe", "D:example.exe", "C:/run.cmd", r"\\server\app.exe",
                     "C:/app.exe:stream.exe", "https://example.org/test.exe"):
            self.assertIsNone(native.executable(item))
