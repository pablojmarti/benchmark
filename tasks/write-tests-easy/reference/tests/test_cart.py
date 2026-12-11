import unittest

from cart import Cart


class AddRemoveTest(unittest.TestCase):
    def test_add_and_items(self):
        c = Cart()
        c.add("b", 250, 2)
        c.add("a", 100)
        self.assertEqual(c.items(), [("a", 1, 100), ("b", 2, 250)])
        self.assertEqual(c.item_count(), 3)
        self.assertEqual(c.subtotal(), 600)

    def test_add_same_sku_increases_qty(self):
        c = Cart()
        c.add("a", 100, 2)
        c.add("a", 100, 3)
        self.assertEqual(c.items(), [("a", 5, 100)])

    def test_add_errors(self):
        c = Cart()
        with self.assertRaises(ValueError):
            c.add("a", 100, 0)
        with self.assertRaises(ValueError):
            c.add("a", -1)
        c.add("a", 100)
        with self.assertRaises(ValueError):
            c.add("a", 200)

    def test_remove(self):
        c = Cart()
        c.add("a", 100, 3)
        c.add("b", 50)
        c.remove("a", 2)
        self.assertEqual(c.items(), [("a", 1, 100), ("b", 1, 50)])
        c.remove("a", 1)
        self.assertEqual(c.items(), [("b", 1, 50)])
        c.remove("b")
        self.assertEqual(c.items(), [])
        with self.assertRaises(KeyError):
            c.remove("a")
        c.add("c", 10, 2)
        with self.assertRaises(ValueError):
            c.remove("c", 3)
        with self.assertRaises(ValueError):
            c.remove("c", 0)


class DiscountTest(unittest.TestCase):
    def test_save10_rounds_down(self):
        c = Cart()
        c.add("a", 1999)
        c.apply_code("SAVE10")
        self.assertEqual(c.discount(), 199)

    def test_flat5(self):
        c = Cart()
        c.add("a", 300)
        c.apply_code("FLAT5")
        self.assertEqual(c.discount(), 300)
        self.assertEqual(c.total(), 0 + 499)
        c.add("b", 1000)
        self.assertEqual(c.discount(), 500)

    def test_code_replaces_and_unknown(self):
        c = Cart()
        c.add("a", 10000)
        c.apply_code("FLAT5")
        c.apply_code("SAVE10")
        self.assertEqual(c.discount(), 1000)
        with self.assertRaises(ValueError):
            c.apply_code("save10")


class ShippingTest(unittest.TestCase):
    def test_empty_cart(self):
        self.assertEqual(Cart().shipping(), 0)
        self.assertEqual(Cart().total(), 0)

    def test_boundary(self):
        c = Cart()
        c.add("a", 4999)
        self.assertEqual(c.shipping(), 499)
        c = Cart()
        c.add("a", 5000)
        self.assertEqual(c.shipping(), 0)
        self.assertEqual(c.total(), 5000)

    def test_after_discount(self):
        c = Cart()
        c.add("a", 5400)
        c.apply_code("FLAT5")
        self.assertEqual(c.total(), 4900 + 499)


if __name__ == "__main__":
    unittest.main()
