import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from todo.cli import main


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = str(Path(self.tmp.name) / "todo.json")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(["--file", self.file, *args])
        return code, out.getvalue(), err.getvalue()

    def test_add_and_list(self):
        self.assertEqual(self.run_cli("add", "Buy", "milk"), (0, "Added 1: Buy milk\n", ""))
        self.run_cli("add", "Call mum")
        self.assertEqual(self.run_cli("list")[1], "  1 [ ] Buy milk\n  2 [ ] Call mum\n")

    def test_done_and_all(self):
        self.run_cli("add", "Buy milk")
        self.run_cli("add", "Call mum")
        self.assertEqual(self.run_cli("done", "1")[1], "Done 1: Buy milk\n")
        self.assertEqual(self.run_cli("list")[1], "  2 [ ] Call mum\n")
        self.assertEqual(self.run_cli("list", "--all")[1], "  1 [x] Buy milk\n  2 [ ] Call mum\n")

    def test_remove_and_empty(self):
        self.run_cli("add", "Buy milk")
        self.assertEqual(self.run_cli("remove", "1")[1], "Removed 1: Buy milk\n")
        self.assertEqual(self.run_cli("list")[1], "No tasks.\n")

    def test_unknown_id(self):
        self.assertEqual(self.run_cli("done", "7"), (1, "", "No task 7\n"))

    def test_file_format(self):
        self.run_cli("add", "Buy milk")
        data = json.loads(Path(self.file).read_text())
        self.assertEqual(data["version"], 1)
        self.assertEqual(data["tasks"][0]["title"], "Buy milk")


if __name__ == "__main__":
    unittest.main()
