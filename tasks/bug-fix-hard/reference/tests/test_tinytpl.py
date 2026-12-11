import unittest

from tinytpl import TemplateSyntaxError, UndefinedError, render


class RenderTest(unittest.TestCase):
    def test_variables_and_filters(self):
        self.assertEqual(render("Hello {{ name|title }}!", {"name": "ada"}), "Hello Ada!")
        self.assertEqual(render("{{ user.name|upper }}", {"user": {"name": "bo"}}), "BO")
        self.assertEqual(render("{{ xs|length }}", {"xs": [1, 2, 3]}), "3")

    def test_expressions(self):
        self.assertEqual(render('{{ a + 2 }} {{ "x" + s }}', {"a": 1, "s": "y"}), "3 xy")

    def test_loop(self):
        tpl = "{% for x in xs %}{{ loop.index }}:{{ x }}{% if not loop.last %} {% endif %}{% endfor %}"
        self.assertEqual(render(tpl, {"xs": ["a", "b", "c"]}), "1:a 2:b 3:c")

    def test_if_else(self):
        tpl = "{% if admin %}yes{% else %}no{% endif %}"
        self.assertEqual(render(tpl, {"admin": True}), "yes")
        self.assertEqual(render(tpl, {"admin": False}), "no")

    def test_set_counter_in_loop(self):
        tpl = "{% set n = 0 %}{% for x in xs %}{% set n = n + x %}{% endfor %}{{ n }}"
        self.assertEqual(render(tpl, {"xs": [1, 2, 3]}), "6")

    def test_errors(self):
        with self.assertRaises(UndefinedError):
            render("{{ missing }}")
        with self.assertRaises(TemplateSyntaxError):
            render("{% for x in xs %}no end")
        with self.assertRaises(TemplateSyntaxError):
            render("{% while x %}{% endwhile %}")
        with self.assertRaises(TemplateSyntaxError):
            render("{{ x|nope }}", {"x": 1})


if __name__ == "__main__":
    unittest.main()
