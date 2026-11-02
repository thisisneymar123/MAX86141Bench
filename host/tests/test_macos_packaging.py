import argparse
import json
import os
from pathlib import Path
import plistlib
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
BUILDER = ROOT / "packaging" / "build_macos.py"


class MacOSPackagingTests(unittest.TestCase):
    def test_bundle_includes_supplementary_python_incorporated_code_notices(self):
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run(
                [sys.executable, str(BUILDER), "--output", folder, "--dry-run"],
                capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        command = json.loads(result.stdout)
        notice = (Path(sys.base_prefix) / "Resources" / "English.lproj" /
                  "Documentation" / "_sources" / "license.rst.txt")
        data_sources = [command[index + 1] for index, item in enumerate(command)
                        if item == "--add-data"]
        self.assertIn(f"{notice}:licenses/Python", data_sources)

    def test_final_bundle_identifies_mac_preview_not_historical_project_version(self):
        builder = runpy.run_path(str(BUILDER))
        self.assertIn("finalize_bundle", builder,
                      "Bundle needs explicit current app and matching firmware metadata")
        with tempfile.TemporaryDirectory() as folder:
            app = Path(folder) / "Recorder.app"
            contents = app / "Contents"
            contents.mkdir(parents=True)
            plist_path = contents / "Info.plist"
            with plist_path.open("wb") as stream:
                plistlib.dump({"CFBundleShortVersionString": "0.0.0",
                              "MAX86141SourceVersion": "20261030-v2"}, stream)
            build_info = {"source_commit": "6958ddb13e78614d4c31d1722f410c984ab94dcd",
                          "packaging_local_changes": True, "target_architecture": "arm64"}
            builder["finalize_bundle"](app, build_info)
            with plist_path.open("rb") as stream:
                info = plistlib.load(stream)
            self.assertEqual(info["CFBundleShortVersionString"], "0.3.1")
            self.assertEqual(info["CFBundleVersion"], "20261102.1")
            self.assertEqual(info["MAX86141SourceVersion"], "20261030-v3-preview1 + local macOS packaging")
            self.assertEqual(info["MAX86141MatchingFirmwareRelease"], "20261030-v3-preview1")
            self.assertEqual(info["MAX86141MatchingFirmwareSHA256"],
                             "3d55a188c3e2d67b21759111d947d715696043c7fa795b9ecd81f90695a61e04")
            self.assertEqual(json.loads((contents / "Resources" / "build-info.json").read_text()),
                             build_info)

    def test_dry_run_builds_standalone_bundle_from_unrelated_cwd(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder).resolve() / "bundle output"
            result = subprocess.run(
                [sys.executable, str(BUILDER), "--output", str(output), "--dry-run"],
                cwd=folder, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            command = json.loads(result.stdout)
            self.assertEqual(command[:3], [sys.executable, "-m", "PyInstaller"])
            self.assertIn("--onedir", command)
            self.assertIn("--windowed", command)
            self.assertNotIn("--onefile", command)
            self.assertNotIn("--argv-emulation", command)
            for flag, value in (
                ("--name", "MAX86141 Raw Recorder"),
                ("--osx-bundle-identifier", "com.thisisneymar123.max86141.recorder"),
                ("--target-architecture", "arm64"),
                ("--distpath", str(output / "dist")),
                ("--workpath", str(output / "work")),
                ("--specpath", str(output / "spec")),
                ("--paths", str(ROOT)),
            ):
                self.assertEqual(command[command.index(flag) + 1], value)
            self.assertIn("serial.tools.list_ports_osx", command)
            self.assertIn("PIL.ImageGrab", command)
            self.assertEqual(command[-1], str(ROOT / "wear_host.py"))
            self.assertFalse(output.exists(), "Dry run must not write build artifacts")

    def test_builder_rejects_generated_output_inside_source(self):
        output = ROOT / "outputs" / "should-not-be-created"
        result = subprocess.run(
            [sys.executable, str(BUILDER), "--output", str(output), "--dry-run"],
            capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("outside the source checkout", result.stderr)
        self.assertFalse(output.exists())

    def test_entrypoint_help_imports_package_from_unrelated_cwd(self):
        for inherited_encoding in ("utf-8", "cp1252"):
            with self.subTest(inherited_encoding=inherited_encoding):
                with patch.dict(os.environ, {"PYTHONIOENCODING": inherited_encoding}):
                    child_env = dict(os.environ, PYTHONIOENCODING="utf-8")
                    with tempfile.TemporaryDirectory() as folder:
                        result = subprocess.run(
                            [sys.executable, "-X", "utf8", str(ROOT / "wear_host.py"), "--help"],
                            cwd=folder, capture_output=True, text=True, encoding="utf-8",
                            errors="strict", env=child_env,
                        )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("--demo", result.stdout)
                self.assertIn("\u5b9e\u9a8c\u6027", result.stdout)

    @unittest.skipUnless(sys.platform == "darwin", "Native macOS Quit integration")
    def test_native_quit_requests_ordered_shutdown_before_destroying_window(self):
        import tkinter as tk
        from host.app import Application

        root = tk.Tk()
        root.withdraw()
        if root.tk.call("info", "commands", "tk::mac::Quit"):
            root.tk.call("rename", "tk::mac::Quit", "")
        args = argparse.Namespace(demo=True, seconds=2, auto_start=False,
                                  screenshot=None, quit_after=None)
        app = Application(root, args)
        try:
            self.assertTrue(root.tk.call("info", "commands", "tk::mac::Quit"),
                            "Native Quit must be registered to ordered shutdown")
            root.tk.call("tk::mac::Quit")
            self.assertTrue(app.closing)
            self.assertTrue(app.worker.close_requested.is_set())
            self.assertTrue(app.worker.stop_requested.is_set())
            self.assertTrue(root.winfo_exists(), "Worker OFF result must precede window destruction")
        finally:
            app.worker.close()
            app.worker.thread.join(timeout=2)
            root.destroy()


if __name__ == "__main__":
    unittest.main()
