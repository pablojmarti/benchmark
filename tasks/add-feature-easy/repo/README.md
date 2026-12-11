# slugs

Turn titles into URL slugs.

```python
from slugs import slugify, unique_slug

slugify("Crème Brûlée, for two!")             # 'creme-brulee-for-two'
unique_slug("Hello", existing={"hello"})       # 'hello-2'
```

Run the tests with `python3 -m unittest`.
