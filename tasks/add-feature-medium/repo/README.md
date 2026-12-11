# todo

A small todo list kept in a JSON file.

```
python3 -m todo add Buy milk          # Added 1: Buy milk
python3 -m todo list                  #   1 [ ] Buy milk
python3 -m todo done 1                # Done 1: Buy milk
python3 -m todo list --all            #   1 [x] Buy milk
python3 -m todo remove 1              # Removed 1: Buy milk
```

The file is `todo.json` in the current directory. Change it with `--file PATH` (before the command) or the `TODO_FILE` environment variable.

`todo.clock.today()` returns today's date. Set `TODO_TODAY=YYYY-MM-DD` to pretend it's another day (used by tests).

Run the tests with `python3 -m unittest`.
