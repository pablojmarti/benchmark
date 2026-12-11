import unittest

from slugs import slugify, unique_slug


class SlugifyTest(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(slugify("Hello, World!"), "hello-world")
        self.assertEqual(slugify("  many   spaces  "), "many-spaces")

    def test_accents(self):
        self.assertEqual(slugify("Crème Brûlée, for two!"), "creme-brulee-for-two")

    def test_separator(self):
        self.assertEqual(slugify("a b c", separator="_"), "a_b_c")

    def test_nothing_left(self):
        self.assertEqual(slugify("!!!"), "")


class UniqueSlugTest(unittest.TestCase):
    def test_free(self):
        self.assertEqual(unique_slug("Hello", set()), "hello")

    def test_taken(self):
        self.assertEqual(unique_slug("Hello", {"hello"}), "hello-2")
        self.assertEqual(unique_slug("Hello", {"hello", "hello-2"}), "hello-3")

    def test_empty_raises(self):
        with self.assertRaises(ValueError):
            unique_slug("???", set())


if __name__ == "__main__":
    unittest.main()
