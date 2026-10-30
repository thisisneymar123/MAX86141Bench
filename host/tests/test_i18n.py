import unittest

from host.i18n import (MODE_LABELS, VIEW_LABELS, mode_label, mode_value,
                       power_label, state_label, view_value)


class ChineseLabelsTests(unittest.TestCase):
    def test_mode_display_round_trip_never_changes_protocol(self):
        for value in ("wear", "led1", "led2", "led3", "dark"):
            label = mode_label(value)
            self.assertEqual(mode_value(label), value)
            self.assertIn(label, MODE_LABELS)
            self.assertNotEqual(label, value)
        with self.assertRaises(ValueError): mode_value("wear")

    def test_view_labels_only_select_display_channel(self):
        self.assertEqual([view_value(label) for label in VIEW_LABELS], [None, 1, 2, 3, 0])
        with self.assertRaises(ValueError): view_value("not a display option")

    def test_simulated_and_unverified_states_cannot_imply_hardware_pass(self):
        self.assertIn("未连接设备", state_label("SIMULATED ACQUIRING"))
        self.assertIn("未连接设备", power_label(True, simulated=True))
        self.assertEqual(power_label(False), "供电关闭未确认")
        self.assertEqual(power_label(True), "供电关闭已确认")
        self.assertEqual(state_label("unknown-state"), "未知状态")
        self.assertEqual(state_label("COMPLETE"), "采集完成")


if __name__ == "__main__": unittest.main()
