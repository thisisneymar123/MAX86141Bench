"""Serial read chunks must not split or invent device records."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
try:
    from capture_dark import DeviceLines
except ImportError:
    DeviceLines = None


class DarkHostLines(unittest.TestCase):
    def reader(self):
        self.assertIsNotNone(DeviceLines, "A persistent byte-line accumulator is required")
        return DeviceLines()

    def test_completion_split_across_reads_is_retained_once(self):
        reader = self.reader()
        self.assertEqual(reader.feed(b"PASS cap"), [])
        self.assertEqual(reader.feed(b"ture count1=50\r\nnext\n"),
                         ["PASS capture count1=50", "next"])
        self.assertEqual(reader.tail, b"")

    def test_repeated_rows_and_partial_tail_are_preserved(self):
        reader = self.reader()
        self.assertEqual(reader.feed(b"1,0,0\n1,0,0\npartial"), ["1,0,0", "1,0,0"])
        self.assertEqual(reader.tail, b"partial")

    def test_invalid_non_ascii_data_is_not_silently_replaced(self):
        reader = self.reader()
        with self.assertRaises(UnicodeDecodeError):
            reader.feed(b"bad\xff\n")


if __name__ == "__main__":
    unittest.main()
