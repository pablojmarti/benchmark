"""Hidden tests for add-feature-medium. Grade: all must pass."""

import importlib
import json

import pytest

TODAY = "2027-03-10"


@pytest.fixture
def cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TODO_TODAY", TODAY)
    monkeypatch.delenv("TODO_FILE", raising=False)
    mod = importlib.import_module("todo.cli")
    path = tmp_path / "todo.json"

    def run(*args):
        try:
            code = mod.main(["--file", str(path), *args])
        except SystemExit as e:  # argparse errors
            code = e.code
        out = capsys.readouterr()
        return code, out.out, out.err

    run.path = path
    return run


def lines(out):
    return out.splitlines()


# --- add --due and value formats -----------------------------------------------------

@pytest.mark.parametrize("value, expected", [
    ("2027-04-01", "2027-04-01"), ("today", "2027-03-10"), ("tomorrow", "2027-03-11"),
    ("+0", "2027-03-10"), ("+3", "2027-03-13"), ("+30", "2027-04-09"),
])
def test_add_due_values(cli, value, expected):
    assert cli("add", "Pay", "rent", "--due", value) == (0, "Added 1: Pay rent\n", "")
    assert lines(cli("list")[1]) == [f"  1 [ ] Pay rent (due {expected})"]
    saved = json.loads(cli.path.read_text())["tasks"][0]
    assert saved["due"] == expected


@pytest.mark.parametrize("value", ["2027-02-30", "next week", "+x", "-1", "+-2", "27-03-01", "yesterday", ""])
def test_add_invalid_due(cli, value):
    code, out, err = cli("add", "Pay rent", "--due", value)
    assert code == 1
    assert err == f"Invalid due date: {value}\n"
    assert not cli.path.exists()


def test_add_without_due_saves_null(cli):
    cli("add", "Buy milk")
    assert json.loads(cli.path.read_text())["tasks"][0]["due"] is None
    assert lines(cli("list")[1]) == ["  1 [ ] Buy milk"]


# --- due command ---------------------------------------------------------------------

def test_due_command_set_and_clear(cli):
    cli("add", "Pay rent")
    assert cli("due", "1", "2027-03-15") == (0, "Due 1: 2027-03-15\n", "")
    assert lines(cli("list")[1]) == ["  1 [ ] Pay rent (due 2027-03-15)"]
    assert cli("due", "1", "+2") == (0, "Due 1: 2027-03-12\n", "")
    assert cli("due", "1", "none") == (0, "Cleared due date for 1\n", "")
    assert lines(cli("list")[1]) == ["  1 [ ] Pay rent"]
    assert json.loads(cli.path.read_text())["tasks"][0]["due"] is None


def test_due_command_errors(cli):
    cli("add", "Pay rent", "--due", "2027-03-15")
    assert cli("due", "9", "today") == (1, "", "No task 9\n")
    code, _, err = cli("due", "1", "soon")
    assert code == 1 and err.strip() == "Invalid due date: soon"
    assert json.loads(cli.path.read_text())["tasks"][0]["due"] == "2027-03-15"


# --- list: overdue marking, sorting, --overdue ----------------------------------------

@pytest.fixture
def mixed(cli):
    cli("add", "No date A")                          # 1
    cli("add", "Late", "--due", "2027-03-01")         # 2 overdue
    cli("add", "Today", "--due", "today")             # 3 due today, not overdue
    cli("add", "Later", "--due", "2027-05-01")        # 4
    cli("add", "Done late", "--due", "2027-02-01")    # 5 -> done, never overdue
    cli("done", "5")
    cli("add", "No date B")                          # 6
    cli("add", "Same day", "--due", "2027-03-01")     # 7 overdue, same date as 2
    return cli


def test_list_sorted_and_marked(mixed):
    assert lines(mixed("list")[1]) == [
        "  2 [ ] Late (OVERDUE 2027-03-01)",
        "  7 [ ] Same day (OVERDUE 2027-03-01)",
        "  3 [ ] Today (due 2027-03-10)",
        "  4 [ ] Later (due 2027-05-01)",
        "  1 [ ] No date A",
        "  6 [ ] No date B",
    ]


def test_list_all_sorted(mixed):
    assert lines(mixed("list", "--all")[1]) == [
        "  5 [x] Done late (due 2027-02-01)",
        "  2 [ ] Late (OVERDUE 2027-03-01)",
        "  7 [ ] Same day (OVERDUE 2027-03-01)",
        "  3 [ ] Today (due 2027-03-10)",
        "  4 [ ] Later (due 2027-05-01)",
        "  1 [ ] No date A",
        "  6 [ ] No date B",
    ]


def test_list_overdue(mixed):
    assert lines(mixed("list", "--overdue")[1]) == [
        "  2 [ ] Late (OVERDUE 2027-03-01)",
        "  7 [ ] Same day (OVERDUE 2027-03-01)",
    ]


def test_list_overdue_none(cli):
    cli("add", "Later", "--due", "tomorrow")
    cli("add", "No date")
    assert cli("list", "--overdue")[1] == "No tasks.\n"


def test_overdue_depends_on_today(cli, monkeypatch):
    cli("add", "Pay rent", "--due", "2027-03-12")
    assert lines(cli("list")[1]) == ["  1 [ ] Pay rent (due 2027-03-12)"]
    monkeypatch.setenv("TODO_TODAY", "2027-03-13")
    assert lines(cli("list")[1]) == ["  1 [ ] Pay rent (OVERDUE 2027-03-12)"]


# --- old files and existing behaviour ------------------------------------------------

def test_loads_file_without_due_key(cli):
    cli.path.write_text(json.dumps({"version": 1, "tasks": [
        {"id": 1, "title": "Old task", "done": False},
        {"id": 2, "title": "Old done", "done": True},
    ]}))
    assert lines(cli("list", "--all")[1]) == ["  1 [ ] Old task", "  2 [x] Old done"]
    assert cli("add", "New", "--due", "today")[0] == 0
    assert cli("due", "1", "tomorrow")[0] == 0
    tasks = json.loads(cli.path.read_text())["tasks"]
    assert [(t["id"], t["title"], t["done"], t["due"]) for t in tasks] == [
        (1, "Old task", False, "2027-03-11"), (2, "Old done", True, None), (3, "New", False, "2027-03-10"),
    ]


def test_existing_commands_unchanged(cli):
    assert cli("add", "Buy", "milk") == (0, "Added 1: Buy milk\n", "")
    cli("add", "Call mum")
    assert cli("done", "1") == (0, "Done 1: Buy milk\n", "")
    assert lines(cli("list")[1]) == ["  2 [ ] Call mum"]
    assert lines(cli("list", "--all")[1]) == ["  1 [x] Buy milk", "  2 [ ] Call mum"]
    assert cli("remove", "2") == (0, "Removed 2: Call mum\n", "")
    assert cli("done", "7") == (1, "", "No task 7\n")
    cli("remove", "1")
    assert cli("list")[1] == "No tasks.\n"
    assert json.loads(cli.path.read_text())["version"] == 1
