import unittest
from datetime import date

from budget import Subscription, format_report, monthly_totals, occurrences
from budget.dates import add_months


class AddMonthsTest(unittest.TestCase):
    def test_simple(self):
        self.assertEqual(add_months(date(2027, 1, 15), 1), date(2027, 2, 15))
        self.assertEqual(add_months(date(2027, 11, 10), 3), date(2028, 2, 10))
        self.assertEqual(add_months(date(2027, 5, 1), 0), date(2027, 5, 1))


class OccurrencesTest(unittest.TestCase):
    def test_monthly_mid_month(self):
        sub = Subscription("Gym", 3000, date(2027, 1, 15))
        got = list(occurrences(sub, date(2027, 1, 1), date(2027, 4, 30)))
        self.assertEqual(got, [date(2027, m, 15) for m in range(1, 5)])

    def test_quarterly(self):
        sub = Subscription("Insurance", 12000, date(2027, 2, 1), every_months=3)
        got = list(occurrences(sub, date(2027, 1, 1), date(2027, 12, 31)))
        self.assertEqual(got, [date(2027, 2, 1), date(2027, 5, 1), date(2027, 8, 1), date(2027, 11, 1)])


class ReportTest(unittest.TestCase):
    def test_totals_and_format(self):
        subs = [Subscription("Music", 999, date(2027, 1, 15)), Subscription("Cloud", 299, date(2027, 6, 3))]
        totals = monthly_totals(subs, 2027)
        self.assertEqual(totals[1], 999)
        self.assertEqual(totals[6], 999 + 299)
        report = format_report(subs, 2027)
        self.assertIn("Jan 2027       9.99", report)
        self.assertTrue(report.endswith("Total        140.81"))


if __name__ == "__main__":
    unittest.main()
