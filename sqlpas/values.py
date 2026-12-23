"""SQL values: three-valued logic, comparisons, LIKE, and expression evaluation."""

import re
from functools import lru_cache

from . import nodes as N
from .budget import tick
from .errors import SqlError

MAX_TEXT = 10_000  # characters in one value


class Frame:
    """What an expression can see: the current row, and its group after GROUP BY."""
    __slots__ = ("row", "group")

    def __init__(self, row, group=None):
        self.row = row
        self.group = group


def to_number(value):
    if isinstance(value, (int, float)):
        return value
    try:
        number = float(value)
        return int(number) if number.is_integer() else number
    except (TypeError, ValueError):
        return 0


def _aligned(a, b):
    """Makes a number and a numeric text comparable: 8 = '8' is true, as in usual DBMS."""
    if isinstance(a, str) != isinstance(b, str):
        text = a if isinstance(a, str) else b
        try:
            number = float(text)
        except ValueError:
            return a, b
        return (number, b) if text is a else (a, number)
    return a, b


def sort_key(value):
    """NULL first, then numbers, then texts (SQLite's order)."""
    if value is None:
        return (0, 0)
    return (2, value) if isinstance(value, str) else (1, value)


def compare(op, a, b):
    if a is None or b is None:
        return None
    a, b = _aligned(a, b)
    a, b = sort_key(a), sort_key(b)
    return {"=": a == b, "<>": a != b, "<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]


def truth(value):
    """None (unknown), True or False."""
    if value is None or isinstance(value, bool):
        return value
    return to_number(value) != 0


def negate(value):
    return None if value is None else not value


def any_of(values):
    result = False
    for value in values:
        if value:
            return True
        if value is None:
            result = None
    return result


def all_of(values):
    return negate(any_of(negate(v) for v in values))


@lru_cache(maxsize=256)
def like_parts(pattern):
    """One regex for each piece of text between the % signs."""
    return [re.compile("".join("." if c == "_" else re.escape(c) for c in piece),
                       re.IGNORECASE | re.ASCII | re.DOTALL) for piece in pattern.split("%")]


def like(text, pattern):
    """Places each piece as early as possible. One regex with several .* could take for ever."""
    first, *middle = like_parts(pattern)
    if not middle:
        return bool(first.fullmatch(text))
    last = middle.pop()
    found = first.match(text)
    for piece in middle:
        if not found:
            return False
        found = piece.search(text, found.end())
    # Each character of a pattern matches exactly one character of the text.
    start = len(text) - len(pattern.rsplit("%", 1)[1])
    return bool(found) and start >= found.end() and bool(last.fullmatch(text, start))


def arithmetic(op, a, b):
    if a is None or b is None:
        return None
    if op == "||":
        return short_enough(as_text(a) + as_text(b))
    a, b = to_number(a), to_number(b)
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    if b == 0:
        return None
    if op == "%":
        a, b = int(a), int(b)
        return None if b == 0 else a - b * int(a / b)
    if isinstance(a, int) and isinstance(b, int):
        return int(a / b)
    return a / b


def short_enough(text):
    if len(text) > MAX_TEXT:
        raise SqlError(f"Texte trop long : {MAX_TEXT} caractères au plus.")
    return text


def as_text(value):
    return str(int(value)) if isinstance(value, bool) else str(value)


def aggregate(node, values, row_count):
    """`values` are the argument's values over the group."""
    if node.star:
        return row_count
    values = [v for v in values if v is not None]
    if node.distinct:
        values = list(dict.fromkeys(values))
    if node.name == "COUNT":
        return len(values)
    if not values:
        return None
    if node.name == "SUM":
        return sum(map(to_number, values))
    if node.name == "AVG":
        return sum(map(to_number, values)) / len(values)
    return (min if node.name == "MIN" else max)(values, key=sort_key)


def scalar_function(name, args):
    if name == "COALESCE":
        return next((a for a in args if a is not None), None)
    if name == "CONCAT":
        return short_enough("".join(as_text(a) for a in args if a is not None))
    if any(a is None for a in args):
        return None
    first = args[0]
    if name == "UPPER":
        return as_text(first).upper()
    if name == "LOWER":
        return as_text(first).lower()
    if name == "LENGTH":
        return len(as_text(first))
    if name == "ABS":
        return abs(to_number(first))
    if name == "ROUND":
        digits = max(-30, min(30, int(args[1]))) if len(args) > 1 else 0
        sign = -1 if to_number(first) < 0 else 1  # halves away from zero, unlike Python
        return sign * int(abs(to_number(first)) * 10 ** digits + 0.5) / 10 ** digits
    if name == "SUBSTR":
        text, start = as_text(first), int(args[1])
        begin = start - 1 if start > 0 else max(0, len(text) + start)
        return text[begin:begin + int(args[2])] if len(args) > 2 else text[begin:]
    raise SqlError(f"Fonction inconnue : {name}.")


class Evaluator:
    """Evaluates an expression. `run_query(query, frames)` gives a sub-query's rows."""

    def __init__(self, run_query):
        self.run_query = run_query

    def test(self, node, frames):
        return truth(self.eval(node, frames))

    def eval(self, node, frames):
        tick()
        return getattr(self, "_" + type(node).__name__.lower())(node, frames)

    def _literal(self, node, frames):
        return node.value

    def _column(self, node, frames):
        if node.alias_of:
            return self.eval(node.alias_of, frames)
        return frames[-1 - node.depth].row[node.index]

    def _unary(self, node, frames):
        value = self.eval(node.expr, frames)
        if value is None:
            return None
        return -to_number(value) if node.op == "-" else to_number(value)

    def _binary(self, node, frames):
        left, right = self.eval(node.left, frames), self.eval(node.right, frames)
        if node.op in ("=", "<>", "<", "<=", ">", ">="):
            return compare(node.op, left, right)
        return arithmetic(node.op, left, right)

    def _logic(self, node, frames):
        values = (self.test(i, frames) for i in node.items)
        return all_of(values) if node.op == "AND" else any_of(values)

    def _not(self, node, frames):
        return negate(self.test(node.expr, frames))

    def _isnull(self, node, frames):
        return (self.eval(node.expr, frames) is None) != node.negated

    def _like(self, node, frames):
        value, pattern = self.eval(node.expr, frames), self.eval(node.pattern, frames)
        if value is None or pattern is None:
            return None
        return like(as_text(value), as_text(pattern)) != node.negated

    def _between(self, node, frames):
        value = self.eval(node.expr, frames)
        result = all_of([compare(">=", value, self.eval(node.low, frames)),
                         compare("<=", value, self.eval(node.high, frames))])
        return negate(result) if node.negated else result

    def _inlist(self, node, frames):
        value = self.eval(node.expr, frames)
        result = any_of(compare("=", value, self.eval(i, frames)) for i in node.items)
        return negate(result) if node.negated else result

    def _inquery(self, node, frames):
        value = self.eval(node.expr, frames)
        rows = self.run_query(node.query, frames)
        result = any_of(compare("=", value, row[0]) for row in rows)
        return negate(result) if node.negated else result

    def _exists(self, node, frames):
        return bool(self.run_query(node.query, frames))

    def _quantified(self, node, frames):
        value = self.eval(node.expr, frames)
        results = [compare(node.op, value, row[0]) for row in self.run_query(node.query, frames)]
        return any_of(results) if node.quantifier == "ANY" else all_of(results)

    def _scalar(self, node, frames):
        rows = self.run_query(node.query, frames)
        if len(rows) > 1:
            raise SqlError(
                f"Cette sous-requête devrait renvoyer une seule valeur, elle renvoie "
                f"{len(rows)} lignes.", node.span,
                "Avec plusieurs valeurs possibles, utilisez IN au lieu de =.")
        return rows[0][0] if rows else None

    def _func(self, node, frames):
        if N.is_aggregate(node):
            return aggregate(node, self.aggregate_values(node, frames), len(frames[-1].group))
        return scalar_function(node.name, [self.eval(a, frames) for a in node.args])

    def aggregate_values(self, node, frames):
        if node.star:
            return []
        return [self.eval(node.args[0], frames[:-1] + (Frame(row),))
                for row in frames[-1].group]

    def _case(self, node, frames):
        for condition, value in node.whens:
            if node.operand:
                hit = compare("=", self.eval(node.operand, frames), self.eval(condition, frames))
            else:
                hit = self.test(condition, frames)
            if hit:
                return self.eval(value, frames)
        return self.eval(node.default, frames) if node.default else None
