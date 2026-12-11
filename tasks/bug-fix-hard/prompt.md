Templates with nested `{% for %}` loops render wrong. With this template:

```
{% for row in rows %}{% for cell in row.cells %}{{ cell }}{% endfor %}{% if loop.last %}.{% else %},{% endif %}{% endfor %}
```

and `rows = [{"cells": ["a", "b"]}, {"cells": ["c"]}]`, `render()` returns `ab.c.` but it should return `ab,c.`: the outer `loop.last` is wrong after the inner loop has run.

A related problem: if a loop variable has the same name as a variable passed to `render()`, the loop changes that variable for the rest of the template.

Loop variables (the item variable and `loop`) should exist only inside their own loop. Inside it, they hide variables with the same name from outer scopes; they never change them.

Find and fix the bug. Everything else must keep working as documented in the README, and the public API (`render`, the tag syntax and the filters) must stay the same.

The existing tests run with `python3 -m unittest`.
