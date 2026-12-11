import unittest

from shipping.compare import cheapest, quotes
from shipping.rates import Unsupported, quote


class QuoteTest(unittest.TestCase):
    def test_postal(self):
        self.assertEqual(quote("postal", 750, "eu"), 1000)
        self.assertEqual(quote("postal", 500, "domestic"), 350)
        with self.assertRaises(Unsupported):
            quote("postal", 2001, "domestic")

    def test_swiftship(self):
        self.assertEqual(quote("swiftship", 750, "eu"), 1057)
        self.assertEqual(quote("swiftship", 750, "domestic", express=True), 1505)
        with self.assertRaises(Unsupported):
            quote("swiftship", 100, "world")

    def test_cargo(self):
        self.assertEqual(quote("cargo", 2500, "world"), 6900)
        with self.assertRaises(Unsupported):
            quote("cargo", 999, "domestic")

    def test_errors(self):
        for args in [("postal", 0, "eu"), ("postal", 10, "mars"), ("ufo", 10, "eu")]:
            with self.assertRaises(ValueError):
                quote(*args)


class CompareTest(unittest.TestCase):
    def test_quotes(self):
        self.assertEqual(quotes(1500, "domestic"), {"cargo": 2150, "postal": 550, "swiftship": 825})

    def test_cheapest(self):
        self.assertEqual(cheapest(750, "domestic"), ("postal", 450))
        self.assertEqual(cheapest(3000, "world", express=True), ("cargo", 11025))
        self.assertIsNone(cheapest(500, "world", express=True))


if __name__ == "__main__":
    unittest.main()
