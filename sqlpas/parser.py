"""Recursive-descent parser: tokens -> AST."""

from . import nodes as N
from .errors import SqlError
from .lexer import KEYWORDS, tokenize

COMPARISONS = ("=", "==", "<>", "!=", "<", "<=", ">", ">=")


def parse(sql):
    return Parser(sql).statement()


class Parser:
    def __init__(self, sql):
        self.sql = sql
        self.tokens = tokenize(sql)
        self.pos = 0
        self.next_id = 0

    # ---- helpers -----------------------------------------------------------
    @property
    def tok(self):
        return self.tokens[self.pos]

    def advance(self):
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def accept_kw(self, *words):
        return self.advance() if self.tok.is_kw(*words) else None

    def accept_op(self, *ops):
        return self.advance() if self.tok.is_op(*ops) else None

    def expect_kw(self, word):
        return self.accept_kw(word) or self.fail(f"{word} attendu")

    def expect_op(self, op):
        return self.accept_op(op) or self.fail(f"« {op} » attendu")

    def fail(self, message, hint=None):
        token = self.tok
        if token.type == "END":
            raise SqlError(f"{message}, mais la requête s'arrête ici.",
                           [max(0, token.start - 1), token.start], hint)
        found = self.sql[token.start:token.end]
        raise SqlError(f"{message}, mais on trouve « {found} ».", [token.start, token.end], hint)

    def make(self, cls, start, *args, **kwargs):
        """Builds a node whose text goes from `start` to the last token read."""
        self.next_id += 1
        end = max(start, self.tokens[self.pos - 1].end)
        return cls(*args, **kwargs, span=(start, end), id=self.next_id)

    # ---- statements --------------------------------------------------------
    def statement(self):
        if self.tok.type == "END":
            raise SqlError("La requête est vide.", None,
                           "Commencez par SELECT … FROM …")
        if self.tok.is_kw("INSERT"):
            node = self.insert()
        elif self.tok.is_kw("UPDATE"):
            node = self.update()
        elif self.tok.is_kw("DELETE"):
            node = self.delete()
        elif self.tok.is_kw("SELECT") or self.tok.is_op("("):
            node = self.query()
        else:
            self.fail("Une requête commence par SELECT, INSERT, UPDATE ou DELETE")
        self.accept_op(";")
        if self.tok.type != "END":
            hint = None
            if self.tok.is_kw("WHERE", "GROUP", "HAVING", "FROM", "ORDER"):
                hint = "Ordre des clauses : SELECT, FROM, WHERE, GROUP BY, HAVING, ORDER BY, LIMIT."
            elif self.tok.is_kw("SELECT", "INSERT", "UPDATE", "DELETE"):
                hint = "Exécutez une seule requête à la fois."
            self.fail("Fin de requête attendue", hint)
        return node

    def insert(self):
        start = self.advance().start
        self.expect_kw("INTO")
        table = self.plain_table()
        columns = []
        if self.accept_op("("):
            columns = self.comma_list(self.column_name)
            self.expect_op(")")
        if self.accept_kw("VALUES"):
            rows = self.comma_list(self.value_row)
            return self.make(N.Insert, start, table, columns, rows, None)
        if self.tok.is_kw("SELECT"):
            query = self.query()
            return self.make(N.Insert, start, table, columns, None, query)
        self.fail("VALUES (…) ou SELECT attendu")

    def value_row(self):
        self.expect_op("(")
        row = self.comma_list(self.expr)
        self.expect_op(")")
        return row

    def update(self):
        start = self.advance().start
        table = self.plain_table()
        self.expect_kw("SET")
        assignments = self.comma_list(self.assignment)
        where = self.expr() if self.accept_kw("WHERE") else None
        return self.make(N.Update, start, table, assignments, where)

    def assignment(self):
        column = self.column_name()
        self.expect_op("=")
        return column, self.expr()

    def delete(self):
        start = self.advance().start
        self.expect_kw("FROM")
        table = self.plain_table()
        where = self.expr() if self.accept_kw("WHERE") else None
        return self.make(N.Delete, start, table, where)

    def plain_table(self):
        start = self.tok.start
        return self.make(N.TableRef, start, self.name("Nom de table"), None)

    def column_name(self):
        start = self.tok.start
        return self.make(N.Column, start, None, self.name("Nom de colonne"))

    def comma_list(self, parse_one):
        out = [parse_one()]
        while self.accept_op(","):
            out.append(parse_one())
        return out

    def name(self, what="Nom"):
        if self.tok.type == "NAME":
            return self.advance().value
        self.fail(f"{what} attendu")

    # ---- queries -----------------------------------------------------------
    def query(self):
        start = self.tok.start
        left = self.query_term()
        while self.tok.is_kw("UNION", "EXCEPT", "MINUS"):
            op = self.set_operator()
            right = self.query_term()
            left = self.make(N.Compound, start, op, left, right)
        self.query_tail(left)
        return left

    def query_term(self):
        """INTERSECT binds tighter than UNION and EXCEPT in standard SQL."""
        start = self.tok.start
        left = self.query_atom()
        while self.tok.is_kw("INTERSECT"):
            op = self.set_operator()
            left = self.make(N.Compound, start, op, left, self.query_atom())
        return left

    def set_operator(self):
        op = self.advance().value
        op = "EXCEPT" if op == "MINUS" else op
        if self.accept_kw("ALL"):
            if op != "UNION":
                self.fail(f"{op} ALL n'est pas pris en charge ici ; SELECT attendu")
            op = "UNION ALL"
        else:
            self.accept_kw("DISTINCT")
        return op

    def query_atom(self):
        if self.accept_op("("):
            inner = self.query()
            self.expect_op(")")
            return inner
        if not self.tok.is_kw("SELECT"):
            self.fail("SELECT attendu")
        return self.select()

    def select(self):
        start = self.advance().start
        distinct = False
        clauses = {}
        if token := self.accept_kw("DISTINCT"):
            distinct = True
            clauses["DISTINCT"] = self.make(N.Clause, token.start)
        else:
            self.accept_kw("ALL")
        if self.tok.is_kw("FROM"):
            self.fail("Colonnes à afficher attendues après SELECT", "Par exemple SELECT * FROM …")
        items = self.comma_list(self.select_item)
        clauses["SELECT"] = self.make(N.Clause, start)
        node = N.Select(distinct, items, [], clauses=clauses)
        node.id = clauses["SELECT"].id

        if token := self.accept_kw("FROM"):
            node.from_ = self.comma_list(self.from_item)
            clauses["FROM"] = self.make(N.Clause, token.start)
        if token := self.accept_kw("WHERE"):
            node.where = self.expr()
            clauses["WHERE"] = self.make(N.Clause, token.start)
        if token := self.accept_kw("GROUP"):
            self.expect_kw("BY")
            node.group_by = self.comma_list(self.expr)
            clauses["GROUP BY"] = self.make(N.Clause, token.start)
        if token := self.accept_kw("HAVING"):
            node.having = self.expr()
            clauses["HAVING"] = self.make(N.Clause, token.start)
        node.span = (start, self.tokens[self.pos - 1].end)
        return node

    def query_tail(self, node):
        if token := self.accept_kw("ORDER"):
            self.expect_kw("BY")
            node.order_by = self.comma_list(self.order_key)
            node.clauses["ORDER BY"] = self.make(N.Clause, token.start)
        if token := self.accept_kw("LIMIT"):
            node.limit = self.primary()
            if self.accept_kw("OFFSET"):
                node.offset = self.primary()
            node.clauses["LIMIT"] = self.make(N.Clause, token.start)
        node.span = (node.span[0], self.tokens[self.pos - 1].end)

    def order_key(self):
        start = self.tok.start
        expr = self.expr()
        desc = bool(self.accept_kw("DESC"))
        if not desc:
            self.accept_kw("ASC")
        return self.make(N.OrderKey, start, expr, desc)

    def select_item(self):
        start = self.tok.start
        if self.accept_op("*"):
            return self.make(N.Star, start)
        if (self.tok.type == "NAME" and self.tokens[self.pos + 1].is_op(".")
                and self.tokens[self.pos + 2].is_op("*")):
            table = self.advance().value
            self.advance()
            self.advance()
            return self.make(N.Star, start, table)
        expr = self.expr()
        alias = None
        if self.accept_kw("AS"):
            if self.tok.type not in ("NAME", "STRING", "DSTRING"):
                self.fail("Nom d'alias attendu après AS")
            alias = self.advance().value
        elif self.tok.type in ("NAME", "STRING", "DSTRING"):
            alias = self.advance().value
        return self.make(N.Item, start, expr, alias)

    def from_item(self):
        start = self.tok.start
        left = self.from_atom()
        while True:
            natural = bool(self.accept_kw("NATURAL"))
            kind = "INNER"
            if self.accept_kw("CROSS"):
                kind = "CROSS"
            elif token := self.accept_kw("LEFT", "RIGHT", "FULL"):
                kind = token.value
                self.accept_kw("OUTER")
            elif not self.accept_kw("INNER") and not self.tok.is_kw("JOIN"):
                if natural:
                    self.fail("JOIN attendu après NATURAL")
                return left
            self.expect_kw("JOIN")
            right = self.from_atom()
            on = using = None
            if kind != "CROSS" and not natural:
                if self.accept_kw("ON"):
                    on = self.expr()
                elif self.accept_kw("USING"):
                    self.expect_op("(")
                    using = self.comma_list(lambda: self.name("Nom de colonne"))
                    self.expect_op(")")
                else:
                    self.fail("Condition ON attendue après JOIN",
                              "Précisez comment relier les tables : "
                              "JOIN Table ON cle_etrangere = cle_primaire.")
            left = self.make(N.Join, start, kind, left, right, on, using, natural)

    def from_atom(self):
        start = self.tok.start
        if self.accept_op("("):
            if self.tok.is_kw("SELECT"):
                query = self.query()
                self.expect_op(")")
                return self.make(N.Derived, start, query, self.table_alias())
            inner = self.from_item()
            self.expect_op(")")
            return inner
        name = self.name("Nom de table")
        return self.make(N.TableRef, start, name, self.table_alias())

    def table_alias(self):
        if self.accept_kw("AS"):
            return self.name("Nom d'alias")
        return self.advance().value if self.tok.type == "NAME" else None

    # ---- expressions, from loosest to tightest -----------------------------
    def expr(self):
        return self.logic("OR", lambda: self.logic("AND", self.negation))

    def logic(self, op, parse_one):
        start = self.tok.start
        items = [parse_one()]
        while self.accept_kw(op):
            items.append(parse_one())
        return items[0] if len(items) == 1 else self.make(N.Logic, start, op, items)

    def negation(self):
        start = self.tok.start
        if self.accept_kw("NOT"):
            inner = self.negation()
            return self.make(N.Not, start, inner)
        return self.comparison()

    def comparison(self):
        start = self.tok.start
        left = self.additive()
        while True:
            if self.tok.is_op(*COMPARISONS):
                op = {"==": "=", "!=": "<>"}.get(self.tok.value, self.tok.value)
                self.advance()
                if token := self.accept_kw("ANY", "SOME", "ALL"):
                    self.expect_op("(")
                    query = self.query()
                    self.expect_op(")")
                    quantifier = "ALL" if token.value == "ALL" else "ANY"
                    left = self.make(N.Quantified, start, op, left, quantifier, query)
                else:
                    right = self.additive()
                    left = self.make(N.Binary, start, op, left, right)
                continue
            if self.accept_kw("IS"):
                negated = bool(self.accept_kw("NOT"))
                self.expect_kw("NULL")
                left = self.make(N.IsNull, start, left, negated)
                continue
            negated = bool(self.accept_kw("NOT"))
            if self.accept_kw("LIKE"):
                left = self.make(N.Like, start, left, self.additive(), negated)
            elif self.accept_kw("BETWEEN"):
                low = self.additive()
                self.expect_kw("AND")
                left = self.make(N.Between, start, left, low, self.additive(), negated)
            elif self.accept_kw("IN"):
                left = self.in_predicate(start, left, negated)
            elif negated:
                self.fail("IN, LIKE ou BETWEEN attendu après NOT")
            else:
                return left

    def in_predicate(self, start, left, negated):
        if not self.tok.is_op("("):
            self.fail("« ( » attendu après IN", "IN est suivi d'une liste ou d'une sous-requête "
                                                "entre parenthèses.")
        self.advance()
        if self.tok.is_kw("SELECT"):
            query = self.query()
            self.expect_op(")")
            return self.make(N.InQuery, start, left, query, negated)
        items = self.comma_list(self.expr)
        self.expect_op(")")
        return self.make(N.InList, start, left, items, negated)

    def additive(self):
        return self.binary(("+", "-", "||"), self.multiplicative)

    def multiplicative(self):
        return self.binary(("*", "/", "%"), self.unary)

    def binary(self, ops, parse_one):
        start = self.tok.start
        left = parse_one()
        while token := self.accept_op(*ops):
            left = self.make(N.Binary, start, token.value, left, parse_one())
        return left

    def unary(self):
        start = self.tok.start
        if token := self.accept_op("-", "+"):
            return self.make(N.Unary, start, token.value, self.unary())
        return self.primary()

    def primary(self):
        token = self.tok
        start = token.start
        if token.type in ("NUMBER", "STRING", "DSTRING"):
            self.advance()
            return self.make(N.Literal, start, token.value, token.type == "DSTRING")
        if self.accept_kw("NULL"):
            return self.make(N.Literal, start, None)
        if self.accept_kw("CASE"):
            return self.case(start)
        if self.accept_kw("EXISTS"):
            self.expect_op("(")
            query = self.query()
            self.expect_op(")")
            return self.make(N.Exists, start, query)
        if self.accept_op("("):
            if self.tok.is_kw("SELECT"):
                query = self.query()
                self.expect_op(")")
                return self.make(N.Scalar, start, query)
            inner = self.expr()
            self.expect_op(")")
            inner.span = (start, self.tokens[self.pos - 1].end)  # keep the parentheses
            return inner
        if token.type == "NAME":
            self.advance()
            if self.accept_op("("):
                return self.call(start, token.value.upper())
            if self.accept_op("."):
                return self.make(N.Column, start, token.value, self.name("Nom de colonne"))
            return self.make(N.Column, start, None, token.value)
        hint = None
        if token.type == "KEYWORD" and token.value in KEYWORDS:
            hint = "Vérifiez qu'il ne manque pas une valeur ou qu'il n'y a pas une virgule en trop."
        self.fail("Valeur ou colonne attendue", hint)

    def call(self, start, name):
        if name == "COUNT" and self.accept_op("*"):
            self.expect_op(")")
            return self.make(N.Func, start, name, [], False, True)
        distinct = bool(self.accept_kw("DISTINCT"))
        args = [] if self.tok.is_op(")") else self.comma_list(self.expr)
        self.expect_op(")")
        return self.make(N.Func, start, name, args, distinct)

    def case(self, start):
        operand = None if self.tok.is_kw("WHEN") else self.expr()
        whens = []
        while self.accept_kw("WHEN"):
            condition = self.expr()
            self.expect_kw("THEN")
            whens.append((condition, self.expr()))
        if not whens:
            self.fail("WHEN attendu dans CASE")
        default = self.expr() if self.accept_kw("ELSE") else None
        self.expect_kw("END")
        return self.make(N.Case, start, operand, whens, default)
