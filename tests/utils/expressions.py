"""Evaluate the expressions of GitHub that decide whether a job runs."""

import re

TOKEN = re.compile(
    r"\s*(?:(?P<text>'(?:[^']|'')*')|(?P<sign>==|!=|&&|\|\||[!(),])|(?P<name>[A-Za-z_][\w.-]*))", re.ASCII
)
WORDS = {"true": True, "false": False, "null": None}


def tokens(expression):
    """
    Args:
        expression: without the braces around it.

    Yields:
        The kind and the text of each word.

    Raises:
        ValueError: a word is not understood.
    """
    at = 0
    expression = expression.strip()
    while at < len(expression):
        found = TOKEN.match(expression, at)
        if not found:
            raise ValueError(f"not understood: {expression[at:]!r}")
        at = found.end()
        yield found.lastgroup, found[found.lastgroup]


class Reader:
    """
    Args:
        words: the tokens of one expression.
        context: as nested dicts.
        functions: by name.
    """

    def __init__(self, words, context, functions):
        self.words = [*words, ("end", "")]
        self.context = context
        self.functions = functions

    def take(self, sign):
        if self.words[0] == ("sign", sign):
            return self.words.pop(0)
        return None

    def either(self):
        value = self.both()
        while self.take("||"):
            other = self.both()
            value = value or other
        return value

    def both(self):
        value = self.same()
        while self.take("&&"):
            other = self.same()
            value = value and other
        return value

    def same(self):
        value = self.single()
        while self.words[0] in {("sign", "=="), ("sign", "!=")}:
            wanted = self.words.pop(0)[1] == "=="
            value = (folded(value) == folded(self.single())) is wanted
        return value

    def single(self):
        if self.take("!"):
            return not self.single()
        if self.take("("):
            value = self.either()
            self.close()
            return value
        kind, word = self.words.pop(0)
        if kind == "text":
            return word[1:-1].replace("''", "'")
        if kind != "name":
            raise ValueError(f"unexpected {word!r}")
        if self.take("("):
            return self.functions[word](*self.arguments())
        if word in WORDS:
            return WORDS[word]
        value = self.context
        for part in word.split("."):
            value = value[part]
        return value

    def arguments(self):
        if self.take(")"):
            return []
        found = [self.either()]
        while self.take(","):
            found.append(self.either())
        self.close()
        return found

    def close(self):
        if not self.take(")"):
            raise ValueError("a bracket is not closed")


def ends_with(text, end):
    """
    Args:
        text: to search, null counts as an empty one.
        end: the wanted end.

    Returns:
        Whether the text ends with it; capitals make no difference.
    """
    return folded(text or "").endswith(folded(end))


def folded(value):
    return value.lower() if isinstance(value, str) else value


def evaluate(expression, context, functions):
    """
    Args:
        expression: with or without its braces.
        context: as nested dicts.
        functions: by name.

    Returns:
        Its value.

    Raises:
        ValueError: it is not understood.
    """
    inner = re.fullmatch(r"\s*\$\{\{(.*)\}\}\s*", str(expression), re.DOTALL)
    reader = Reader(tokens(inner[1] if inner else str(expression)), context, {"endsWith": ends_with, **functions})
    value = reader.either()
    if reader.words[0][0] != "end":
        raise ValueError(f"unexpected {reader.words[0][1]!r}")
    return value
