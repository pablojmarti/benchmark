class TemplateSyntaxError(Exception):
    """The template text is malformed."""


class UndefinedError(Exception):
    """A template referred to a name that isn't defined."""
