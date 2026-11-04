"""Display history and reduction tests; no serial port or Tk window is opened."""

from collections import defaultdict, deque
import math
from types import SimpleNamespace
import unittest

from host import app
from host.core import FullAcquisitionParameters, Sample
from host.i18n import mode_label


class Value:
    def __init__(self, value=None): self.value = value
    def get(self): return self.value
    def set(self, value): self.value = value


class Progress(dict):
    def configure(self, **values): self.update(values)


class PlotHistoryTests(unittest.TestCase):
    def plot(self):
        plot = object.__new__(app.TracePlot)
        plot.channel, plot.view_led = 1, None
        plot.draw = lambda: None
        return plot

    def test_capacity_tracks_configured_rate_and_stays_bounded(self):
        self.assertTrue(hasattr(app, 'history_capacity'), 'Rate-aware display history is missing')
        for hz in (0.0625, 24.995, 256, 1024):
            self.assertEqual(app.history_capacity(hz), math.ceil(hz * 12) + 2)

    def test_plot_keeps_twelve_seconds_at_maximum_supported_output_rate(self):
        plot = self.plot()
        self.assertTrue(hasattr(plot, 'configure_history'), 'Plot history is still fixed at1500 points')
        plot.configure_history(1024)
        for index in range(14 * 1024):
            plot.add(Sample(index, int(index * 1000 / 1024), 1, 660, 1, 1, index))
        self.assertEqual(len(plot.data[1]), 12290)
        self.assertGreaterEqual(plot.data[1][-1][0] - plot.data[1][0][0], 12)
        self.assertEqual(plot.data[1][-1][1], 14 * 1024 - 1)

    def test_start_configures_plot_and_statistics_before_clearing_history(self):
        application = object.__new__(app.Application)
        application.connected, application.busy, application.closing = True, False, False
        application.args = SimpleNamespace(demo=True)
        application.ack, application.mode = Value(True), Value(mode_label('led1'))
        application.seconds, application.output = Value('1'), Value('.')
        application.parameters = FullAcquisitionParameters(sample_rate_code=19, average_code=2,
                                                          tint=0, low_power=False)
        application.plots = [self.plot(), self.plot()]
        for plot in application.plots: plot.data = defaultdict(lambda: deque(maxlen=1500))
        application.samples = defaultdict(lambda: deque(maxlen=1500))
        application.samples[(1, 1)].append(123)
        application.count, application.path, application.state = Value(), Value(), Value()
        application.temperature, application.temperature_deadline = Value('31.25'), 10
        application.progress, application.buttons = Progress(), lambda: None
        sent = []
        application.worker = SimpleNamespace(submit=lambda *args, **kwargs: sent.append((args, kwargs)))
        application.start(safety_prompt=False)
        self.assertEqual(application.samples[(1, 1)].maxlen, 12290)
        self.assertEqual(list(application.samples[(1, 1)]), [])
        self.assertEqual(application.temperature.get(), '--')
        self.assertIsNone(application.temperature_deadline)
        self.assertTrue(all(plot.data[1].maxlen == 12290 for plot in application.plots))
        self.assertEqual(sent[0][1]['settings'].output_rate_hz, 1024)

    def test_display_reduction_preserves_original_times_order_and_bucket_extrema(self):
        self.assertTrue(hasattr(app, 'display_points'), 'Display-only pixel reduction is missing')
        points = [(i / 1024, (-1 if i % 2 else 1) * (i % 37)) for i in range(10000)]
        original = list(points)
        pixels, xmin, xmax = 37, points[0][0], points[-1][0]
        result = app.display_points(points, xmin, xmax, pixels)
        self.assertLessEqual(len(result), 2 * pixels + 2)
        self.assertEqual((result[0], result[-1]), (points[0], points[-1]))
        self.assertEqual(result, sorted(result, key=lambda point: point[0]))
        self.assertTrue(all(point in points for point in result))
        self.assertEqual(points, original)
        def bucket(point): return min(pixels - 1, int((point[0] - xmin) / (xmax - xmin) * pixels))
        for index in range(pixels):
            source = [point[1] for point in points if bucket(point) == index]
            reduced = [point[1] for point in result if bucket(point) == index]
            self.assertEqual((min(reduced), max(reduced)), (min(source), max(source)))

    def test_display_reduction_keeps_sparse_points_and_repeated_time_order(self):
        self.assertTrue(hasattr(app, 'display_points'), 'Display-only pixel reduction is missing')
        sparse = [(0, 1), (1, 3), (2, 2)]
        self.assertEqual(app.display_points(sparse, 0, 2, 10), sparse)
        repeated = [(0, value) for value in (2, 3, 100, 4, 5, -100, 6, 7)]
        result = app.display_points(repeated, 0, 1, 1)
        self.assertEqual(result, [repeated[i] for i in (0, 2, 5, 7)])

    def test_high_rate_canvas_uses_bounded_display_points_not_full_history(self):
        plot = self.plot()
        self.assertTrue(hasattr(plot, 'configure_history'), 'Rate-aware canvas history is missing')
        plot.configure_history(1024)
        for index in range(13 * 1024):
            plot.add(Sample(index, int(index * 1000 / 1024), 1, 660, 1, 1, index % 100))
        calls = []
        plot.winfo_width, plot.winfo_height = lambda: 600, lambda: 205
        plot.delete, plot.create_text = lambda *_: None, lambda *_, **__: None
        plot.create_line = lambda *coords, **_: calls.append(coords)
        app.TracePlot.draw(plot)
        trace = max(calls, key=len)
        self.assertGreater(len(trace), 100)
        self.assertLessEqual(len(trace), 2 * (2 * (600 - 20 - 74) + 2))
        self.assertGreaterEqual(min(trace[::2]), 74)
        self.assertLessEqual(max(trace[::2]), 580)


if __name__ == '__main__': unittest.main()
