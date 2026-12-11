# tinytpl

A tiny template engine.

```python
from tinytpl import render

render("Hello {{ name|title }}!", {"name": "ada"})   # 'Hello Ada!'
```

## Syntax

- `{{ expr }}` prints a value. Filters chain with `|`: `upper`, `lower`, `title`, `length`.
- `{% for x in items %}...{% endfor %}` loops. Inside a loop, `loop.index` (from 1), `loop.length`, `loop.first` and `loop.last` describe the current loop.
- `{% if expr %}...{% else %}...{% endif %}`; `{% if not expr %}` is also allowed.
- `{% set name = expr %}` assigns a variable. If an enclosing scope already has `name`, `set` updates it there, so a counter can be updated inside a loop and read after it:

  ```
  {% set n = 0 %}{% for x in xs %}{% set n = n + 1 %}{% endfor %}{{ n }}
  ```

  If no scope has `name` yet, `set` creates it in the current scope. A variable created inside a loop is gone after the loop.

## Expressions

An expression is an integer (`3`), a double-quoted string (`"hi"`), or a dotted name (`user.name`, which looks up dict keys and then attributes). Combine them with `+`.

Unknown names raise `UndefinedError`. Malformed templates raise `TemplateSyntaxError`.

Run the tests with `python3 -m unittest`.
