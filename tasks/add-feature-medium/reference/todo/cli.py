from __future__ import annotations

import argparse
import os
import re
import sys
from datetime import date, timedelta

from todo import clock
from todo.models import Task
from todo.store import Store, next_id


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="todo")
    parser.add_argument("--file", default=os.environ.get("TODO_FILE", "todo.json"))
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="add a task")
    add.add_argument("title", nargs="+")
    add.add_argument("--due", help="YYYY-MM-DD, today, tomorrow or +N days")
    lst = sub.add_parser("list", help="list open tasks")
    lst.add_argument("--all", action="store_true", help="include done tasks")
    lst.add_argument("--overdue", action="store_true", help="only overdue tasks")
    done = sub.add_parser("done", help="mark a task done")
    done.add_argument("id", type=int)
    remove = sub.add_parser("remove", help="delete a task")
    remove.add_argument("id", type=int)
    due = sub.add_parser("due", help="set or clear a due date")
    due.add_argument("id", type=int)
    due.add_argument("value", help="YYYY-MM-DD, today, tomorrow, +N or none")
    return parser


def parse_due(value: str, today: date) -> date:
    """Parse a due date value; raise ValueError if it's not valid."""
    if value == "today":
        return today
    if value == "tomorrow":
        return today + timedelta(days=1)
    if re.fullmatch(r"\+\d+", value):
        return today + timedelta(days=int(value[1:]))
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return date.fromisoformat(value)
    raise ValueError(value)


def format_task(task: Task, today: date) -> str:
    line = f"{task.id:>3} [{'x' if task.done else ' '}] {task.title}"
    if task.due is not None:
        label = "OVERDUE" if task.is_overdue(today) else "due"
        line += f" ({label} {task.due.isoformat()})"
    return line


def _sort_key(task: Task) -> tuple:
    return (task.due is None, task.due or date.min, task.id)


def _find(tasks: list[Task], task_id: int) -> Task | None:
    return next((t for t in tasks if t.id == task_id), None)


def _invalid_due(value: str) -> int:
    print(f"Invalid due date: {value}", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    store = Store(args.file)
    tasks = store.load()
    today = clock.today()

    if args.command == "add":
        title = " ".join(args.title).strip()
        if not title:
            print("Title must not be empty", file=sys.stderr)
            return 1
        due = None
        if args.due is not None:
            try:
                due = parse_due(args.due, today)
            except ValueError:
                return _invalid_due(args.due)
        task = Task(next_id(tasks), title, due=due)
        tasks.append(task)
        store.save(tasks)
        print(f"Added {task.id}: {task.title}")
        return 0

    if args.command == "list":
        if args.overdue:
            shown = [t for t in tasks if t.is_overdue(today)]
        else:
            shown = [t for t in tasks if args.all or not t.done]
        if not shown:
            print("No tasks.")
        for task in sorted(shown, key=_sort_key):
            print(format_task(task, today))
        return 0

    task = _find(tasks, args.id)
    if task is None:
        print(f"No task {args.id}", file=sys.stderr)
        return 1
    if args.command == "done":
        task.done = True
        store.save(tasks)
        print(f"Done {task.id}: {task.title}")
    elif args.command == "remove":
        tasks.remove(task)
        store.save(tasks)
        print(f"Removed {task.id}: {task.title}")
    elif args.command == "due":
        if args.value == "none":
            task.due = None
            store.save(tasks)
            print(f"Cleared due date for {task.id}")
        else:
            try:
                task.due = parse_due(args.value, today)
            except ValueError:
                return _invalid_due(args.value)
            store.save(tasks)
            print(f"Due {task.id}: {task.due.isoformat()}")
    return 0
