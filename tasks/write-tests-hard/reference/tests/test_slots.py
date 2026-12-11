import unittest

from slots import first_fit, free_slots, merge

DAY = (540, 1020)  # 09:00-17:00


class MergeTest(unittest.TestCase):
    def test_unsorted_and_overlapping(self):
        self.assertEqual(merge([(600, 660), (540, 570), (650, 700)]), [(540, 570), (600, 700)])

    def test_touching(self):
        self.assertEqual(merge([(540, 600), (600, 660)]), [(540, 660)])

    def test_nested(self):
        self.assertEqual(merge([(540, 720), (600, 630)]), [(540, 720)])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            merge([(600, 600)])
        with self.assertRaises(ValueError):
            merge([(600, 590)])

    def test_empty(self):
        self.assertEqual(merge([]), [])


class FreeSlotsTest(unittest.TestCase):
    def test_empty_day(self):
        self.assertEqual(free_slots([], *DAY), [DAY])

    def test_basic(self):
        self.assertEqual(free_slots([(600, 660), (720, 780)], *DAY), [(540, 600), (660, 720), (780, 1020)])

    def test_unsorted_input(self):
        self.assertEqual(free_slots([(720, 780), (600, 660)], *DAY), [(540, 600), (660, 720), (780, 1020)])

    def test_nested_busy(self):
        self.assertEqual(free_slots([(600, 900), (660, 700)], *DAY), [(540, 600), (900, 1020)])

    def test_exact_min_length(self):
        self.assertEqual(free_slots([(570, 1020)], *DAY, min_minutes=30), [(540, 570)])
        self.assertEqual(free_slots([(569, 1020)], *DAY, min_minutes=30), [])

    def test_busy_outside_day(self):
        self.assertEqual(free_slots([(0, 600), (1000, 1440)], *DAY), [(600, 1000)])
        self.assertEqual(free_slots([(100, 200), (1100, 1200)], *DAY), [DAY])

    def test_errors(self):
        with self.assertRaises(ValueError):
            free_slots([], 600, 600)
        with self.assertRaises(ValueError):
            free_slots([], *DAY, min_minutes=0)
        with self.assertRaises(ValueError):
            free_slots([(700, 700)], *DAY)


class FirstFitTest(unittest.TestCase):
    def test_first_fit(self):
        busy = [(560, 600), (630, 700)]
        self.assertEqual(first_fit(busy, *DAY, 20), 540)
        self.assertEqual(first_fit(busy, *DAY, 30), 600)
        self.assertEqual(first_fit(busy, *DAY, 31), 700)
        self.assertIsNone(first_fit([DAY], *DAY, 1))
        with self.assertRaises(ValueError):
            first_fit([], *DAY, 0)


if __name__ == "__main__":
    unittest.main()
