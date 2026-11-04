import unittest
from types import SimpleNamespace

from host.parameter_dialog import (ADC_LABELS, TINT_LABELS, decode_parameter_inputs,
                                   encode_parameter_inputs, parameter_summary)


class ParameterInputTests(unittest.TestCase):
    def test_safety_notice_matches_editable_bounded_parameters(self):
        from host.app import SAFETY
        self.assertNotIn("电流设置固定", SAFETY)
        self.assertIn("电流参数受限", SAFETY)

    def params(self):
        return SimpleNamespace(led_range_ma=62, pa=(8, 8, 8), adc1=2, adc2=2,
                               tint=3, add_offset=False)

    def test_default_round_trip_and_bounds(self):
        values = encode_parameter_inputs(self.params())
        self.assertEqual(decode_parameter_inputs(values), {
            "led_range_ma": 62, "pa": (8, 8, 8), "adc1": 2, "adc2": 2,
            "tint": 3, "add_offset": False})
        for key, value in [("led_range_ma", "124"), ("pa1", "9"), ("pa2", "-1"),
                           ("pa3", "2.0"), ("pa1", "8; stop"), ("pa1", "9" * 5000),
                           ("adc1", "16"), ("tint", "117"), ("add_offset", "false")]:
            with self.subTest(key=key, value=value[:20] if isinstance(value, str) else value):
                bad = dict(values); bad[key] = value
                with self.assertRaises(ValueError): decode_parameter_inputs(bad)

    def test_each_adc_and_integration_option_and_zero_pa(self):
        for index in range(4):
            values = encode_parameter_inputs(self.params())
            values.update(adc1=ADC_LABELS[index], adc2=ADC_LABELS[3-index],
                          tint=TINT_LABELS[index], pa1="0", led_range_ma="31", add_offset=True)
            result = decode_parameter_inputs(values)
            self.assertEqual((result["adc1"], result["adc2"], result["tint"], result["pa"][0]),
                             (index, 3-index, index, 0))
            self.assertTrue(result["add_offset"])

    def test_summary_distinguishes_range_from_actual_current(self):
        text = parameter_summary(self.params())
        self.assertIn("62 mA档", text)
        self.assertIn("1.95", text)
        self.assertIn("16.384", text)
        self.assertIn("117.3", text)
        self.assertIn("名义", text)
        dark = self.params(); dark.pa = (0, 0, 0); dark.add_offset = True
        self.assertIn("8192", parameter_summary(dark))
        self.assertIn("0.00", parameter_summary(dark))


if __name__ == "__main__": unittest.main()
