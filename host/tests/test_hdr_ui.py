"""Dual-current controls and display selection stay separate from existing modes."""

import importlib
import importlib.util
import io
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from host import app
from host.core import FullAcquisitionParameters, Settings
from host.hdr import HdrParameters, HdrSession, HdrSettings
from host.i18n import mode_label, mode_value
from host.tests.test_hdr import wire


class HdrUiTests(unittest.TestCase):
    def setUp(self):
        try: self.root = tk.Tk()
        except tk.TclError as exc: self.skipTest(str(exc))
        self.root.withdraw(); self.addCleanup(self.cleanup_root)

    def cleanup_root(self):
        for callback in self.root.tk.call("after", "info"): self.root.after_cancel(callback)
        self.root.destroy()

    def application(self, demo=True, mode=None):
        args = SimpleNamespace(demo=demo, seconds=1, mode=mode, auto_start=False, screenshot=None, quit_after=None)
        with patch.object(app.DemoWorker if demo else app.SerialWorker, "start_thread"):
            return app.Application(self.root, args)

    def test_mode_selects_independent_snapshot_and_preserves_full_controls(self):
        self.assertEqual(mode_value("远近双电流"), "hdr")
        application = self.application(mode="hdr")
        self.assertEqual(application.mode.get(), "远近双电流")
        self.assertIsInstance(application.build_settings(1), HdrSettings)
        self.assertEqual(application.hdr_parameters, HdrParameters())
        application.mode.set(mode_label("wear"))
        self.assertIsInstance(application.build_settings(1), Settings)
        self.assertEqual(application.parameters, FullAcquisitionParameters())

    def test_offbody_rejection_does_not_submit_hdr_capture(self):
        application = self.application(demo=False)
        application.mode.set("远近双电流")
        application.connected = True; application.ack.set(True)
        with patch("host.app.messagebox.askokcancel", side_effect=(True, False)) as prompt, patch("host.app.messagebox.showerror"):
            application.start()
        self.assertEqual(prompt.call_count, 2)
        self.assertFalse(application.busy)
        self.assertTrue(application.worker.commands.empty())

    def test_all_rows_count_but_only_selected_phase_enters_plots_and_statistics(self):
        application = self.application(mode="hdr")
        application.connected = True
        application.start(safety_prompt=False)
        session = HdrSession(HdrSettings(1))
        for line in wire():
            sample = session.consume(line)
            if sample is not None: application.events.put(("sample", sample))
        application.poll()
        self.assertEqual(application.total_rows, 300)
        self.assertEqual(sum(len(v) for v in application.samples.values()), 150)
        self.assertEqual(sum(len(v) for plot in application.plots for v in plot.data.values()), 150)
        for plot in application.plots:
            labels = [plot.itemcget(item, "text") for item in plot.find_all() if plot.type(item) == "text"]
            self.assertIn("PD1 / 低电流" if plot.channel == 1 else "PD2 / 高电流", labels)
        self.assertEqual(application.temperature.get(), "--")

    def test_compact_dialog_roundtrip_bounds_cancel_and_reset(self):
        self.assertIsNotNone(importlib.util.find_spec("host.hdr_parameter_dialog"), "HDR parameter controls missing")
        ui = importlib.import_module("host.hdr_parameter_dialog")
        params = HdrParameters(low_range_ma=31, high_range_ma=93, low_pa=(1, 2, 3), high_pa=(8, 9, 10), adc1=1, adc2=3)
        self.assertEqual(ui.decode_inputs(ui.encode_inputs(params)), params)
        values = ui.encode_inputs(params); values["low_pa1"] = "256"
        with self.assertRaises(ValueError): ui.decode_inputs(values)
        dialog = ui.HdrParameterDialog(self.root, params)
        self.assertLessEqual(dialog.winfo_reqwidth(), 720)
        self.assertLessEqual(dialog.winfo_reqheight(), 600)
        dialog.reset(); self.assertEqual(dialog.selected_parameters(), HdrParameters())
        dialog.confirm(); self.assertEqual(dialog.result, HdrParameters())
        cancelled = ui.HdrParameterDialog(self.root, params)
        cancelled.destroy(); self.assertIsNone(cancelled.result)

    def test_mode_cli_requires_demo_before_any_window_is_created(self):
        with patch("sys.argv", ["host.app", "--mode", "hdr"]), patch("host.app.tk.Tk") as window, patch("sys.stderr", new_callable=io.StringIO):
            with self.assertRaises(SystemExit) as error: app.main()
        self.assertEqual(error.exception.code, 2)
        window.assert_not_called()

    def test_demo_mode_cli_selects_hdr(self):
        with patch("sys.argv", ["host.app", "--demo", "--mode", "hdr"]), patch("host.app.tk.Tk"), patch("host.app.Application") as application:
            app.main()
        self.assertEqual(application.call_args.args[1].mode, "hdr")


if __name__ == "__main__": unittest.main()
