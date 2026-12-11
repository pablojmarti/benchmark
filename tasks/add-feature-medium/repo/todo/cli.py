from __future__ import annotations

import argparse
import os
import sys

from todo.models import Task
from todo.store import Store, next_id


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="todo")
    parser.add_argument("--file", default=os.environ.get("TODO_FILE", "todo.json"))
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="add a task")
    add.add_argument("title", nargs="+")
    lst = sub.add_parser("list", help="list open tasks")
    lst.add_argument("--all", action="store_true", help="include done tasks")
    done = sub.add_parser("done", help="mark a task done")
    done.add_argument("id", type=int)
    remove = sub.add_parser("remove", help="delete a task")
    remove.add_argument("id", type=int)
    return parser


def format_task(task: Task) -> str:
    return f"{task.id:>3} [{'x' if task.done else ' '}] {task.title}"


def _find(tasks: list[Task], task_id: int) -> Task | None:
    return next((t for t in tasks if t.id == task_id), None)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    store = Store(args.file)
    tasks = store.load()

    if args.command == "add":
        title = " ".join(args.title).strip()
        if not title:
            print("Title must not be empty", file=sys.stderr)
            return 1
        task = Task(next_id(tasks), title)
        tasks.append(task)
        store.save(tasks)
        print(f"Added {task.id}: {task.title}")
        return 0

    if args.command == "list":
        shown = [t for t in tasks if args.all or not t.done]
        if not shown:
            print("No tasks.")
        for task in sorted(shown, key=lambda t: t.id):
            print(format_task(task))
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
    return 0
