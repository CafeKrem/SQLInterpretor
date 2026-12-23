"""Turns SQL text into tokens. Every token keeps its position in the text."""

import re
from dataclasses import dataclass

from .errors import SqlError

KEYWORDS = {
    "SELECT", "DISTINCT", "ALL", "FROM", "WHERE", "GROUP", "BY", "HAVING", "ORDER",
    "ASC", "DESC", "LIMIT", "OFFSET", "AS", "JOIN", "INNER", "LEFT", "RIGHT", "FULL",
    "OUTER", "CROSS", "NATURAL", "ON", "USING", "AND", "OR", "NOT", "IN", "IS", "NULL",
    "LIKE", "BETWEEN", "EXISTS", "ANY", "SOME", "CASE", "WHEN", "THEN", "ELSE", "END",
    "UNION", "INTERSECT", "EXCEPT", "MINUS", "INSERT", "INTO", "VALUES", "UPDATE", "SET",
    "DELETE",
}

# Text copied from the PDF contains typographic quotes: ’TC’ must work like 'TC'.
SINGLE = "'’‘"
DOUBLE = '"“”'

_NUMBER = re.compile(r"\d+(\.\d+)?|\.\d+")
_WORD = re.compile(r"[^\W\d]\w*")
_OPERATORS = ("<>", "!=", "<=", ">=", "==", "||")


@dataclass
class Token:
    type: str  # KEYWORD, NAME, NUMBER, STRING, DSTRING, OP, END
    value: object
    start: int
    end: int

    def is_kw(self, *words):
        return self.type == "KEYWORD" and self.value in words

    def is_op(self, *ops):
        return self.type == "OP" and self.value in ops


def tokenize(sql):
    tokens = []
    i, n = 0, len(sql)
    while i < n:
        c = sql[i]
        if c.isspace():
            i += 1
        elif sql.startswith("--", i):
            end = sql.find("\n", i)
            i = n if end < 0 else end
        elif sql.startswith("/*", i):
            end = sql.find("*/", i + 2)
            if end < 0:
                raise SqlError("Commentaire /* jamais refermé.", [i, n])
            i = end + 2
        elif c in SINGLE or c in DOUBLE:
            value, end = _read_quoted(sql, i, SINGLE if c in SINGLE else DOUBLE)
            tokens.append(Token("STRING" if c in SINGLE else "DSTRING", value, i, end))
            i = end
        elif c == "`":
            end = sql.find("`", i + 1)
            if end < 0:
                raise SqlError("Accent grave ` jamais refermé.", [i, n])
            tokens.append(Token("NAME", sql[i + 1:end], i, end + 1))
            i = end + 1
        elif m := _NUMBER.match(sql, i):
            text = m.group()
            tokens.append(Token("NUMBER", float(text) if "." in text else int(text), i, m.end()))
            i = m.end()
        elif m := _WORD.match(sql, i):
            word = m.group()
            if word.upper() in KEYWORDS:
                tokens.append(Token("KEYWORD", word.upper(), i, m.end()))
            else:
                tokens.append(Token("NAME", word, i, m.end()))
            i = m.end()
        elif sql[i:i + 2] in _OPERATORS:
            tokens.append(Token("OP", sql[i:i + 2], i, i + 2))
            i += 2
        elif c in "=<>+-*/%(),.;":
            tokens.append(Token("OP", c, i, i + 1))
            i += 1
        else:
            raise SqlError(f"Caractère inattendu : « {c} ».", [i, i + 1])
    tokens.append(Token("END", None, n, n))
    return tokens


def _read_quoted(sql, start, quotes):
    chars, i = [], start + 1
    while i < len(sql):
        if sql[i] in quotes:
            if i + 1 < len(sql) and sql[i + 1] == sql[i]:  # doubled quote = literal quote
                chars.append(sql[i])
                i += 2
                continue
            return "".join(chars), i + 1
        chars.append(sql[i])
        i += 1
    raise SqlError("Chaîne de caractères jamais refermée.", [start, len(sql)],
                   "Il manque un guillemet fermant.")
