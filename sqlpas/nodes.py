"""The AST. Nodes know their `id` (to highlight them) and `span` (their source text)."""

from dataclasses import dataclass, field, fields
from typing import Any


@dataclass
class Node:
    span: tuple = field(default=(0, 0), kw_only=True)
    id: int = field(default=0, kw_only=True)


# ---- expressions -----------------------------------------------------------
@dataclass
class Literal(Node):
    value: Any
    dquoted: bool = False


@dataclass
class Column(Node):
    table: str | None
    name: str
    # Filled by the binder: how many queries outwards, and which position in the row.
    depth: int = 0
    index: int = -1
    alias_of: Any = None  # expression, when the name is a SELECT alias
    origin: str = ""      # "i1.nump2i": which column of this query
    base: str = ""        # "intervention.nump2i": same, whatever the alias


@dataclass
class Star(Node):
    table: str | None = None


@dataclass
class Unary(Node):
    op: str
    expr: Node


@dataclass
class Binary(Node):
    op: str
    left: Node
    right: Node


@dataclass
class Logic(Node):
    op: str  # AND / OR
    items: list


@dataclass
class Not(Node):
    expr: Node


@dataclass
class IsNull(Node):
    expr: Node
    negated: bool


@dataclass
class Like(Node):
    expr: Node
    pattern: Node
    negated: bool


@dataclass
class Between(Node):
    expr: Node
    low: Node
    high: Node
    negated: bool


@dataclass
class InList(Node):
    expr: Node
    items: list
    negated: bool


@dataclass
class InQuery(Node):
    expr: Node
    query: Node
    negated: bool


@dataclass
class Exists(Node):
    query: Node


@dataclass
class Quantified(Node):
    op: str
    expr: Node
    quantifier: str  # ANY / ALL
    query: Node


@dataclass
class Scalar(Node):
    query: Node


@dataclass
class Func(Node):
    name: str
    args: list
    distinct: bool = False
    star: bool = False


@dataclass
class Case(Node):
    operand: Node | None
    whens: list  # [(condition, value)]
    default: Node | None


# ---- FROM ------------------------------------------------------------------
@dataclass
class TableRef(Node):
    name: str
    alias: str | None


@dataclass
class Derived(Node):
    query: Node
    alias: str | None


@dataclass
class Join(Node):
    kind: str  # INNER, LEFT, RIGHT, FULL, CROSS
    left: Node
    right: Node
    on: Node | None = None
    using: list | None = None
    natural: bool = False


# ---- statements ------------------------------------------------------------
@dataclass
class Item(Node):
    expr: Node
    alias: str | None


@dataclass
class OrderKey(Node):
    expr: Node
    desc: bool


@dataclass
class Clause(Node):
    """A keyword part of a SELECT (FROM, WHERE...), so it can be highlighted."""


@dataclass
class Select(Node):
    distinct: bool
    items: list
    from_: list
    where: Node | None = None
    group_by: list = field(default_factory=list)
    having: Node | None = None
    order_by: list = field(default_factory=list)
    limit: Node | None = None
    offset: Node | None = None
    clauses: dict = field(default_factory=dict)
    correlated: bool = False
    info: Any = None  # filled by the binder


@dataclass
class Compound(Node):
    op: str  # UNION, UNION ALL, INTERSECT, EXCEPT
    left: Node
    right: Node
    order_by: list = field(default_factory=list)
    limit: Node | None = None
    offset: Node | None = None
    clauses: dict = field(default_factory=dict)
    correlated: bool = False
    info: Any = None


@dataclass
class Insert(Node):
    table: TableRef
    columns: list
    rows: list | None
    query: Node | None


@dataclass
class Update(Node):
    table: TableRef
    assignments: list  # [(Column, expr)]
    where: Node | None


@dataclass
class Delete(Node):
    table: TableRef
    where: Node | None


QUERY = (Select, Compound)
AGGREGATES = {"COUNT", "SUM", "AVG", "MIN", "MAX"}


def is_aggregate(node):
    return isinstance(node, Func) and node.name in AGGREGATES


def children(node):
    """Direct sub-expressions, not going into sub-queries."""
    if isinstance(node, Case):
        out = [node.operand] if node.operand else []
        for when, then in node.whens:
            out += [when, then]
        return out + ([node.default] if node.default else [])
    out = []
    for f in fields(node):
        if f.name in ("span", "id", "alias_of"):
            continue
        value = getattr(node, f.name)
        if isinstance(value, Node) and not isinstance(value, QUERY):
            out.append(value)
        elif isinstance(value, list):
            out += [v for v in value if isinstance(v, Node)]
    return out


def walk(node):
    """The node and all its sub-expressions, not going into sub-queries."""
    yield node
    for child in children(node):
        yield from walk(child)


def subqueries(node):
    return [n.query for n in walk(node) if hasattr(n, "query")]


def conjuncts(expr):
    """`a AND b AND c` -> [a, b, c]."""
    if expr is None:
        return []
    if isinstance(expr, Logic) and expr.op == "AND":
        return [c for item in expr.items for c in conjuncts(item)]
    return [expr]
