"""Hidden tests for add-feature-easy. Grade: all must pass."""

import importlib

import pytest


@pytest.fixture
def slugs():
    return importlib.import_module("slugs")


# --- new: slugify(max_length=...) ---------------------------------------------------

@pytest.mark.parametrize("text, max_length, expected", [
    ("The quick brown fox", 15, "the-quick-brown"),
    ("The quick brown fox", 14, "the-quick"),
    ("The quick brown fox", 19, "the-quick-brown-fox"),
    ("The quick brown fox", 100, "the-quick-brown-fox"),
    ("The quick brown fox", 3, "the"),
    ("The quick brown fox", 2, "th"),
    ("Supercalifragilistic", 5, "super"),
    ("Supercalifragilistic word", 5, "super"),
    ("Crème Brûlée à la carte", 12, "creme-brulee"),
    ("a b c d", 4, "a-b"),
    ("!!!", 5, ""),
])
def test_slugify_max_length(slugs, text, max_length, expected):
    assert slugs.slugify(text, max_length=max_length) == expected


def test_slugify_positional_and_separator(slugs):
    assert slugs.slugify("one two three", "_", 8) == "one_two"
    assert slugs.slugify("one two three", "--", 8) == "one--two"
    assert slugs.slugify("one two three", "--", 7) == "one"


@pytest.mark.parametrize("text", ["The quick brown fox", "a b c d e f g", "x" * 40 + " y"])
@pytest.mark.parametrize("max_length", range(1, 25))
def test_slugify_never_too_long_or_trailing(slugs, text, max_length):
    out = slugs.slugify(text, max_length=max_length)
    assert 0 < len(out) <= max_length
    assert not out.endswith("-") and not out.startswith("-")


@pytest.mark.parametrize("bad", [0, -1])
def test_slugify_bad_max_length(slugs, bad):
    with pytest.raises(ValueError):
        slugs.slugify("hello", max_length=bad)


# --- new: unique_slug(max_length=...) -----------------------------------------------

def test_unique_prompt_example(slugs):
    assert slugs.unique_slug("The quick brown fox", {"the-quick-brown"}, max_length=15) == "the-quick-2"


def test_unique_fits_without_suffix(slugs):
    assert slugs.unique_slug("The quick brown fox", set(), max_length=15) == "the-quick-brown"


def test_unique_counts_up_within_limit(slugs):
    existing = {"hello-world", "hello-2"}
    assert slugs.unique_slug("Hello world", existing, max_length=11) == "hello-3"


def test_unique_hard_cuts_base(slugs):
    assert slugs.unique_slug("Hello", {"hel"}, max_length=3) == "h-2"
    assert slugs.unique_slug("Hello", {"hell"}, max_length=4) == "he-2"


def test_unique_separator_in_suffix(slugs):
    assert slugs.unique_slug("one two", {"one_two"}, "_", 7) == "one_2"


def test_unique_no_room(slugs):
    with pytest.raises(ValueError):
        slugs.unique_slug("Hello", {"he"}, max_length=2)


def test_unique_bad_max_length(slugs):
    with pytest.raises(ValueError):
        slugs.unique_slug("Hello", set(), max_length=0)


# --- behaviour that already worked must not break -----------------------------------

def test_existing_behaviour(slugs):
    assert slugs.slugify("Hello, World!") == "hello-world"
    assert slugs.slugify("Crème Brûlée, for two!") == "creme-brulee-for-two"
    assert slugs.slugify("a b c", separator="_") == "a_b_c"
    assert slugs.slugify("!!!") == ""
    assert slugs.unique_slug("Hello", set()) == "hello"
    assert slugs.unique_slug("Hello", {"hello", "hello-2"}) == "hello-3"
    assert slugs.unique_slug("x" * 60, set()) == "x" * 60
    with pytest.raises(ValueError):
        slugs.unique_slug("???", set())
