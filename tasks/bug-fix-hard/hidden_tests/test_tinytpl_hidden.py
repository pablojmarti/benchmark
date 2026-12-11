"""Hidden tests for bug-fix-hard. Grade: all must pass."""

import importlib

import pytest


@pytest.fixture
def tpl():
    return importlib.import_module("tinytpl")


def r(tpl, source, data=None):
    return tpl.render(source, data)


# --- the reported bug: loop variables leak into / overwrite outer scopes ------------

def test_prompt_example(tpl):
    t = ("{% for row in rows %}{% for cell in row.cells %}{{ cell }}{% endfor %}"
         "{% if loop.last %}.{% else %},{% endif %}{% endfor %}")
    assert r(tpl, t, {"rows": [{"cells": ["a", "b"]}, {"cells": ["c"]}]}) == "ab,c."


def test_outer_loop_index_after_inner(tpl):
    t = "{% for a in xs %}{% for b in ys %}{% endfor %}{{ loop.index }}/{{ loop.length }};{% endfor %}"
    assert r(tpl, t, {"xs": [1, 2, 3], "ys": [1, 2, 3, 4, 5]}) == "1/3;2/3;3/3;"


def test_inner_loop_sees_its_own_loop(tpl):
    t = "{% for a in xs %}{% for b in ys %}{{ loop.index }}{% endfor %}|{% endfor %}"
    assert r(tpl, t, {"xs": [1, 2], "ys": "abc"}) == "123|123|"


def test_same_name_nested_loops(tpl):
    t = "{% for x in outer %}{% for x in inner %}{{ x }}{% endfor %}{{ x }} {% endfor %}"
    assert r(tpl, t, {"outer": ["A", "B"], "inner": [1, 2]}) == "12A 12B "


def test_loop_var_does_not_change_render_data(tpl):
    t = "{{ item }}:{% for item in xs %}{{ item }}{% endfor %}:{{ item }}"
    assert r(tpl, t, {"item": "root", "xs": ["a", "b"]}) == "root:ab:root"


def test_loop_name_does_not_change_render_data(tpl):
    t = "{{ loop }}{% for x in xs %}{{ loop.index }}{% endfor %}{{ loop }}"
    assert r(tpl, t, {"loop": "L", "xs": [1, 2]}) == "L12L"


def test_loop_vars_gone_after_loop(tpl):
    with pytest.raises(tpl.UndefinedError):
        r(tpl, "{% for x in xs %}{% endfor %}{{ x }}", {"xs": [1]})
    with pytest.raises(tpl.UndefinedError):
        r(tpl, "{% for x in xs %}{% endfor %}{{ loop.index }}", {"xs": [1]})


def test_three_levels(tpl):
    t = ("{% for a in xs %}{% for b in xs %}{% for c in xs %}{% endfor %}"
         "{{ loop.index }}{% endfor %}{{ loop.index }}-{% endfor %}")
    assert r(tpl, t, {"xs": [1, 2]}) == "121-122-"


def test_render_data_dict_not_mutated(tpl):
    data = {"x": 0, "xs": [1, 2]}
    r(tpl, "{% for x in xs %}{{ x }}{% endfor %}", data)
    assert data == {"x": 0, "xs": [1, 2]}


# --- {% set %} keeps its documented meaning -----------------------------------------

def test_set_counter_in_loop(tpl):
    t = "{% set n = 0 %}{% for x in xs %}{% set n = n + x %}{% endfor %}{{ n }}"
    assert r(tpl, t, {"xs": [1, 2, 3]}) == "6"


def test_set_counter_in_nested_loops(tpl):
    t = "{% set n = 0 %}{% for a in xs %}{% for b in xs %}{% set n = n + 1 %}{% endfor %}{% endfor %}{{ n }}"
    assert r(tpl, t, {"xs": [1, 2, 3]}) == "9"


def test_set_updates_render_data_variable(tpl):
    t = "{% for x in xs %}{% set total = total + x %}{% endfor %}{{ total }}"
    assert r(tpl, t, {"total": 10, "xs": [1, 2]}) == "13"


def test_set_new_var_in_loop_is_local(tpl):
    t = "{% for x in xs %}{% set y = x %}{{ y }}{% endfor %}"
    assert r(tpl, t, {"xs": [1, 2]}) == "12"
    with pytest.raises(tpl.UndefinedError):
        r(tpl, t + "{{ y }}", {"xs": [1, 2]})


def test_set_on_loop_var_stays_in_loop(tpl):
    t = "{% for x in xs %}{% set x = x + 10 %}{{ x }},{% endfor %}{{ x }}"
    assert r(tpl, t, {"x": 100, "xs": [1, 2]}) == "11,12,100"


def test_set_outside_loops(tpl):
    assert r(tpl, '{% set a = "hi" %}{% set a = a + "!" %}{{ a|upper }}') == "HI!"


# --- behaviour that already worked must not break -----------------------------------

def test_basic_rendering(tpl):
    assert r(tpl, "Hello {{ name|title }}!", {"name": "ada lovelace"}) == "Hello Ada Lovelace!"
    assert r(tpl, "{{ user.name|lower }}", {"user": {"name": "BO"}}) == "bo"
    assert r(tpl, "{{ xs|length }}", {"xs": [1, 2, 3]}) == "3"
    assert r(tpl, "no tags\n") == "no tags\n"


def test_attribute_lookup(tpl):
    class User:
        name = "zed"
    assert r(tpl, "{{ u.name }}", {"u": User()}) == "zed"


def test_loop_first_last(tpl):
    t = "{% for x in xs %}{% if loop.first %}[{% endif %}{{ x }}{% if loop.last %}]{% else %},{% endif %}{% endfor %}"
    assert r(tpl, t, {"xs": [1, 2, 3]}) == "[1,2,3]"
    assert r(tpl, t, {"xs": [7]}) == "[7]"
    assert r(tpl, t, {"xs": []}) == ""


def test_if_not(tpl):
    assert r(tpl, "{% if not xs %}empty{% else %}full{% endif %}", {"xs": []}) == "empty"


@pytest.mark.parametrize("source", [
    "{% for x in xs %}", "{% if a %}x", "{% endfor %}", "{% for x xs %}{% endfor %}",
    "{% set = 1 %}", "{{ }}", "{% if %}{% endif %}",
])
def test_syntax_errors(tpl, source):
    with pytest.raises(tpl.TemplateSyntaxError):
        r(tpl, source, {"xs": [], "a": 1})


def test_undefined(tpl):
    with pytest.raises(tpl.UndefinedError):
        r(tpl, "{{ user.missing }}", {"user": {}})
