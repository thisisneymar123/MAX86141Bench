import unittest
from types import SimpleNamespace


class FullParameterInputTests(unittest.TestCase):
    def params(self, **changes):
        values = dict(led_ranges_ma=(62, 62, 62), pa=(8, 8, 8), adc1=2, adc2=2,
                      tint=3, sample_rate_code=0, average_code=0, settle_code=3,
                      pd1_bias=1, pd2_bias=1, alc_disabled=False, add_offset=False,
                      filter_fdm=False, low_power=True, burst_enabled=False, burst_rate_code=0)
        values.update(changes)
        return SimpleNamespace(**values)

    def test_all_inputs_round_trip_without_legacy_ceiling(self):
        from host.full_parameter_dialog import encode_inputs, decode_inputs
        for ranges in ((31, 62, 93), (124, 124, 124)):
            params = self.params(led_ranges_ma=ranges, pa=(0, 128, 255), adc1=0, adc2=3,
                                 tint=0, sample_rate_code=19, average_code=7, settle_code=0,
                                 pd1_bias=7, pd2_bias=5, alc_disabled=True, add_offset=True,
                                 filter_fdm=True, low_power=False, burst_enabled=True, burst_rate_code=3)
            self.assertEqual(decode_inputs(encode_inputs(params)), vars(params))

    def test_invalid_text_enum_and_boolean_fail_explicitly(self):
        from host.full_parameter_dialog import encode_inputs, decode_inputs
        values = encode_inputs(self.params())
        for key, value in [('pa1', '256'), ('pa2', '-1'), ('pa3', '1.5'), ('range1', '94'),
                           ('pa1', '1; stop'), ('pa2', '9'*10000), ('adc1', 'invalid'),
                           ('low_power', 'false'), ('sample_rate_code', '4096')]:
            with self.subTest(key=key):
                bad = dict(values); bad[key] = value
                with self.assertRaises(ValueError): decode_inputs(bad)

    def test_exposure_confirmation_uses_active_channels_and_core_rate(self):
        from host.full_parameter_dialog import needs_exposure_confirmation
        self.assertFalse(needs_exposure_confirmation(self.params(), 'wear'))
        self.assertFalse(needs_exposure_confirmation(self.params(pa=(255,255,255)), 'dark'))
        self.assertFalse(needs_exposure_confirmation(self.params(pa=(8,255,255)), 'led1'))
        self.assertTrue(needs_exposure_confirmation(self.params(pa=(9,8,8)), 'wear'))
        self.assertTrue(needs_exposure_confirmation(self.params(sample_rate_code=1), 'wear'))
        self.assertFalse(needs_exposure_confirmation(self.params(pa=(0,0,0), sample_rate_code=1), 'wear'))
        self.assertTrue(needs_exposure_confirmation(self.params(sample_rate_code=1, average_code=1), 'wear'))

    def test_mode_switch_to_invalid_combo_updates_summary_without_callback_error(self):
        from unittest.mock import Mock
        from host.app import Application
        from host.core import FullAcquisitionParameters
        from host.i18n import mode_label
        app = object.__new__(Application)
        app.parameters = FullAcquisitionParameters(sample_rate_code=17, tint=0, low_power=False)
        app.mode = Mock(); app.mode.get.return_value = mode_label('wear')
        app.parameter_text = Mock()
        app.update_parameter_summary()
        self.assertIn('参数组合无效', app.parameter_text.configure.call_args.kwargs['text'])


if __name__ == '__main__': unittest.main()
