import unittest

from toolkit.report import format_row, progress_bar, summary
from toolkit.utils import clamp, mean, normalize_whitespace, percent, round_half_up, title_case, truncate


class UtilsTest(unittest.TestCase):
    def test_text(self):
        self.assertEqual(truncate("A very long title", 10), "A very lo…")
        self.assertEqual(truncate("short", 10), "short")
        self.assertEqual(normalize_whitespace("  a \n b\t c "), "a b c")
        self.assertEqual(title_case("the lord of the rings"), "The Lord of the Rings")

    def test_numeric(self):
        self.assertEqual(clamp(5, 0, 3), 3)
        self.assertEqual(round_half_up(2.5), 3.0)
        self.assertEqual(percent(1, 3), "33.3%")
        self.assertEqual(percent(1, 0), "n/a")
        self.assertEqual(mean([1, 2, 3, 4]), 2.5)

    def test_errors(self):
        with self.assertRaises(ValueError):
            truncate("x", -1)
        with self.assertRaises(ValueError):
            round_half_up(1.0, -1)
        with self.assertRaises(ValueError):
            mean([])


class ReportTest(unittest.TestCase):
    def test_report(self):
        self.assertEqual(format_row("the  state of things", 1, 8, width=12), "The State o…   12.5%")
        self.assertEqual(progress_bar(0.4), "[####------]")
        self.assertEqual(summary([1.0, 2.0]), "n=2 mean=1.50")


if __name__ == "__main__":
    unittest.main()
