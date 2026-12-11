import tempfile
import unittest
from pathlib import Path

from kvlog import CorruptLogError, KVStore


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "data.log"

    def tearDown(self):
        self.tmp.cleanup()

    def test_set_get_delete(self):
        s = KVStore(self.path)
        s.set("a", 1)
        s.set("b", {"x": [1, 2]})
        self.assertEqual(s.get("a"), 1)
        self.assertEqual(s.get("b"), {"x": [1, 2]})
        self.assertIsNone(s.get("zzz"))
        s.delete("a")
        self.assertNotIn("a", s)
        self.assertEqual(len(s), 1)
        with self.assertRaises(KeyError):
            s.delete("a")

    def test_persists(self):
        s = KVStore(self.path)
        s.set("a", 1)
        s.set("a", 2)
        s.set("b", 3)
        s.delete("b")
        self.assertEqual(KVStore(self.path).keys(), ["a"])
        self.assertEqual(KVStore(self.path).get("a"), 2)

    def test_compact(self):
        s = KVStore(self.path)
        for i in range(10):
            s.set("k", i)
        s.compact()
        self.assertEqual(len(self.path.read_text().splitlines()), 1)
        self.assertEqual(KVStore(self.path).get("k"), 9)

    def test_incomplete_last_line_ignored(self):
        s = KVStore(self.path)
        s.set("a", 1)
        s.set("b", 2)
        data = self.path.read_bytes()
        self.path.write_bytes(data[:-4])  # crash in the middle of writing "b"
        s2 = KVStore(self.path)
        self.assertEqual(s2.keys(), ["a"])
        s2.set("c", 3)
        self.assertEqual(KVStore(self.path).keys(), ["a", "c"])

    def test_corrupt_middle_line(self):
        self.path.write_text('{"op":"set","key":"a","value":1}\nnot json\n{"op":"set","key":"b","value":2}\n')
        with self.assertRaises(CorruptLogError):
            KVStore(self.path)

    def test_key_type(self):
        with self.assertRaises(TypeError):
            KVStore(self.path).set(1, "x")


if __name__ == "__main__":
    unittest.main()
