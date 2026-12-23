"""Resolves every name in the AST before anything runs.

Doing this first means a typo is reported even if the tables are empty, and lets us
explain the classic mistakes (alias used in WHERE, SUM in WHERE, ambiguous column...).
"""

import difflib
from dataclasses import dataclass, field

from . import nodes as N
from .errors import SqlError


@dataclass
class Col:
    """A column of an intermediate table. `tables` are the names it can be prefixed with."""
    name: str
    table: str | None = None
    base: str = ""            # real table name, when the column comes from the database
    tables: tuple = ()

    def __post_init__(self):
        if not self.tables and self.table:
            self.tables = (self.table,)

    def matches(self, table, name):
        return (self.name.lower() == name.lower()
                and (table is None or table.lower() in (t.lower() for t in self.tables)))


@dataclass
class Scope:
    cols: list
    parent: "Scope | None"
    query: object = None  # the query owning this scope, marked `correlated` when needed
    aliases: dict = field(default_factory=dict)  # real table name -> alias that hides it


@dataclass
class QueryInfo:
    cols: list            # columns available after FROM
    out: list             # columns of the result
    items: list           # SELECT items with * expanded
    grouped: bool
    aggregates: list      # distinct aggregate calls of SELECT / HAVING / ORDER BY
    bare: list            # columns neither grouped nor aggregated


class Binder:
    def __init__(self, sql, schema):
        self.sql = sql
        self.schema = schema  # {table name: [column names]}
        self._lookup = {name.lower(): name for name in schema}

    def text(self, node):
        return " ".join(self.sql[node.span[0]:node.span[1]].split())

    # ---- queries -----------------------------------------------------------
    def bind_query(self, query, parent=None):
        if isinstance(query, N.Compound):
            return self.bind_compound(query, parent)
        return self.bind_select(query, parent)

    def bind_compound(self, query, parent):
        left = self.bind_query(query.left, parent)
        right = self.bind_query(query.right, parent)
        query.correlated = query.left.correlated or query.right.correlated
        if len(left) != len(right):
            raise SqlError(
                f"{query.op} demande le même nombre de colonnes des deux côtés : "
                f"{len(left)} à gauche, {len(right)} à droite.", query.span)
        out = [Col(c.name) for c in left]
        scope = Scope(out, None)
        for key in query.order_by:
            if not self.bind_position(key, len(out)):
                self.bind_expr(key.expr, scope, "ORDER BY")
        self.bind_limit(query)
        query.info = QueryInfo(out, out, [], False, [], [])
        return out

    def bind_select(self, sel, parent):
        seen = set()
        aliases = {}
        cols = [c for item in sel.from_ for c in self.bind_from(item, parent, sel, seen, aliases)]
        scope = Scope(cols, parent, sel, aliases)
        items = self.expand_stars(sel, cols)

        if sel.where:
            for node in N.walk(sel.where):
                if N.is_aggregate(node):
                    raise SqlError(
                        f"{node.name}(…) est interdit dans WHERE.", node.span,
                        "WHERE filtre les lignes une par une, avant la formation des groupes. "
                        "Pour filtrer sur un total ou un nombre, utilisez HAVING après GROUP BY.")
            self.bind_expr(sel.where, scope, "WHERE", items=items)
        for item in items:
            self.bind_expr(item.expr, scope, "SELECT")
        for expr in sel.group_by:
            if isinstance(expr, N.Literal) and isinstance(expr.value, int):
                raise SqlError("GROUP BY attend une colonne, pas un nombre.", expr.span)
            self.bind_expr(expr, scope, "GROUP BY", items=items)
        if sel.having:
            self.bind_expr(sel.having, scope, "HAVING", items=items)
        for key in sel.order_by:
            if not self.bind_position(key, len(items)):
                self.bind_expr(key.expr, scope, "ORDER BY", items=items, alias_first=True)
        self.bind_limit(sel)

        sel.info = self.summarize(sel, cols, items)
        return sel.info.out

    def summarize(self, sel, cols, items):
        roots = ([i.expr for i in items] + ([sel.having] if sel.having else [])
                 + [k.expr for k in sel.order_by])
        aggregates, texts = [], set()
        for root in roots:
            for node in self.walk_aliases(root):
                if N.is_aggregate(node):
                    if any(N.is_aggregate(a) for arg in node.args for a in N.walk(arg)):
                        raise SqlError("Une fonction d'agrégation ne peut pas en contenir une autre.",
                                       node.span)
                    if (key := self.canon(node)) not in texts:
                        texts.add(key)
                        aggregates.append(node)
        grouped = bool(sel.group_by or aggregates)
        if sel.having and not grouped:
            raise SqlError("HAVING s'utilise avec GROUP BY.", sel.having.span,
                           "Pour filtrer les lignes une par une, utilisez WHERE.")
        bare = []
        if grouped:
            keys = {self.canon(self.unalias(g)) for g in sel.group_by}
            for root in roots:
                self.find_bare(root, keys, bare)
        out = []
        for item in items:
            expr = item.expr
            if isinstance(expr, N.Column) and expr.depth == 0 and not expr.alias_of:
                source = cols[expr.index]
                out.append(Col(item.alias or source.name, source.table, source.base))
            else:
                out.append(Col(item.alias or self.text(item)))
        return QueryInfo(cols, out, items, grouped, aggregates, bare)

    def find_bare(self, node, keys, bare):
        """Collects the columns that have no single value per group."""
        node = self.unalias(node)
        if N.is_aggregate(node) or self.canon(node) in keys:
            return
        if isinstance(node, N.Column):
            if node.depth == 0 and all(self.canon(node) != self.canon(b) for b in bare):
                bare.append(node)
            return
        for child in N.children(node):
            self.find_bare(child, keys, bare)

    @staticmethod
    def unalias(node):
        return node.alias_of if isinstance(node, N.Column) and node.alias_of else node

    def walk_aliases(self, root):
        for node in N.walk(root):
            if isinstance(node, N.Column) and node.alias_of:
                yield from N.walk(node.alias_of)
            else:
                yield node

    def expand_stars(self, sel, cols):
        items = []
        for item in sel.items:
            if not isinstance(item, N.Star):
                items.append(item)
                continue
            if not sel.from_:
                raise SqlError("SELECT * a besoin d'un FROM.", item.span)
            chosen = [c for c in cols
                      if item.table is None or any(item.table.lower() == t.lower()
                                                   for t in c.tables)]
            if not chosen:
                raise SqlError(f"Table « {item.table} » absente du FROM.", item.span)
            for col in chosen:
                column = N.Column(col.table, col.name, span=item.span, id=item.id)
                items.append(N.Item(column, None, span=item.span, id=item.id))
        return items

    def bind_position(self, key, count):
        """ORDER BY 2 means "the second column". Returns True when handled."""
        expr = key.expr
        if isinstance(expr, N.Literal) and isinstance(expr.value, int):
            if not 1 <= expr.value <= count:
                raise SqlError(f"ORDER BY {expr.value} : le résultat a {count} colonne(s).",
                               expr.span)
            return True
        return False

    def bind_limit(self, query):
        for node in (query.limit, query.offset):
            if node and not (isinstance(node, N.Literal) and isinstance(node.value, int)):
                raise SqlError("LIMIT et OFFSET attendent un nombre entier.", node.span)

    # ---- FROM --------------------------------------------------------------
    def bind_from(self, item, parent, sel, seen, aliases):
        if isinstance(item, N.TableRef):
            item.name = self.table_name(item)
            label = item.alias or item.name
            if item.alias and item.alias.lower() != item.name.lower():
                aliases[item.name.lower()] = item.alias
            self.check_unique(label, item, seen)
            return [Col(c, label, item.name) for c in self.schema[item.name]]
        if isinstance(item, N.Derived):
            out = self.bind_query(item.query, None)
            if item.alias:
                self.check_unique(item.alias, item, seen)
            return [Col(c.name, item.alias, c.base) for c in out]

        left = self.bind_from(item.left, parent, sel, seen, aliases)
        right = self.bind_from(item.right, parent, sel, seen, aliases)
        if item.natural:
            names = {c.name.lower() for c in right}
            item.using = [c.name for c in left if c.name.lower() in names]
        if item.using:
            for name in item.using:
                for side, cols in (("gauche", left), ("droite", right)):
                    if not any(c.matches(None, name) for c in cols):
                        raise SqlError(f"USING({name}) : colonne absente de la table de {side}.",
                                       item.span)
            shared = {u.lower() for u in item.using}
            merged = []
            for col in left:
                if col.name.lower() in shared:
                    twin = next(c for c in right if c.matches(None, col.name))
                    col = Col(col.name, col.table, col.base, col.tables + twin.tables)
                merged.append(col)
            return merged + [c for c in right if c.name.lower() not in shared]
        if item.on:
            for node in N.walk(item.on):
                if N.is_aggregate(node):
                    raise SqlError(f"{node.name}(…) est interdit dans ON.", node.span)
            self.bind_expr(item.on, Scope(left + right, parent, sel, aliases), "ON")
        return left + right

    def check_unique(self, label, item, seen):
        if label.lower() in seen:
            raise SqlError(
                f"« {label} » apparaît deux fois dans FROM.", item.span,
                "Pour utiliser deux fois la même table (auto-jointure), donnez un alias à "
                f"chacune : {label} t1, {label} t2.")
        seen.add(label.lower())

    def table_name(self, ref):
        if found := self._lookup.get(ref.name.lower()):
            return found
        raise SqlError(f"La table « {ref.name} » n'existe pas.", ref.span,
                       self.suggest(ref.name, self.schema)
                       or "Tables disponibles : " + ", ".join(self.schema) + ".")

    @staticmethod
    def suggest(name, candidates):
        lowered = {c.lower(): c for c in candidates}
        close = difflib.get_close_matches(name.lower(), lowered, 1, 0.6)
        return f"Vouliez-vous dire « {lowered[close[0]]} » ?" if close else None

    # ---- expressions -------------------------------------------------------
    def bind_expr(self, expr, scope, clause, items=(), alias_first=False):
        for node in N.walk(expr):
            if isinstance(node, N.Column):
                self.bind_column(node, scope, clause, items, alias_first)
            elif isinstance(node, N.Literal) and node.dquoted:
                pass  # "Raime" is accepted as a string, as in the course's corrections
            elif isinstance(node, N.Star):
                raise SqlError("« * » n'est pas permis ici.", node.span)
            elif isinstance(node, N.Func):
                self.check_call(node)
            if hasattr(node, "query"):
                out = self.bind_query(node.query, scope)
                if not isinstance(node, N.Exists) and len(out) != 1:
                    raise SqlError(
                        f"La sous-requête doit renvoyer une seule colonne, elle en renvoie "
                        f"{len(out)}.", node.query.span,
                        "On compare une valeur à une liste de valeurs : ne gardez qu'une "
                        "colonne dans le SELECT intérieur.")

    FUNCTIONS = {"COUNT": (1, 1), "SUM": (1, 1), "AVG": (1, 1), "MIN": (1, 1), "MAX": (1, 1),
                 "UPPER": (1, 1), "LOWER": (1, 1), "LENGTH": (1, 1), "ABS": (1, 1),
                 "ROUND": (1, 2), "SUBSTR": (2, 3), "COALESCE": (2, 99), "CONCAT": (1, 99)}

    def check_call(self, node):
        if node.name not in self.FUNCTIONS:
            raise SqlError(f"Fonction inconnue : {node.name}.", node.span,
                           self.suggest(node.name, self.FUNCTIONS)
                           or "Fonctions disponibles : " + ", ".join(self.FUNCTIONS) + ".")
        low, high = self.FUNCTIONS[node.name]
        if not node.star and not low <= len(node.args) <= high:
            hint = None
            if node.name == "COUNT" and len(node.args) > 1:
                hint = "COUNT compte une seule colonne, ou toutes les lignes avec COUNT(*)."
            raise SqlError(f"{node.name} : mauvais nombre d'arguments.", node.span, hint)

    def bind_column(self, node, scope, clause, items, alias_first):
        alias = None
        if node.table is None:
            alias = next((i for i in items
                          if i.alias and i.alias.lower() == node.name.lower()), None)
        if alias and alias_first:
            node.alias_of = alias.expr
            return
        crossed, depth, current = [], 0, scope
        while current:
            found = [i for i, c in enumerate(current.cols) if c.matches(node.table, node.name)]
            if len(found) > 1:
                owners = [current.cols[i].table for i in found]
                raise SqlError(
                    f"« {node.name} » est ambigu : la colonne existe dans "
                    f"{' et '.join(str(o) for o in owners)}.", node.span,
                    f"Précisez la table, par exemple {owners[0]}.{node.name}.")
            if found:
                node.depth, node.index = depth, found[0]
                col = current.cols[found[0]]
                node.origin = f"{col.table or ''}.{col.name}".lower()
                node.base = f"{col.base or col.table or ''}.{col.name}".lower()
                for query in crossed:
                    query.correlated = True
                return
            if current.query:
                crossed.append(current.query)
            current, depth = current.parent, depth + 1
        if alias:
            if clause == "WHERE":
                raise SqlError(
                    f"L'alias « {node.name} » n'existe pas encore dans WHERE.", node.span,
                    "WHERE s'exécute avant SELECT : réécrivez l'expression complète, "
                    "ou utilisez HAVING s'il s'agit d'un calcul sur un groupe.")
            node.alias_of = alias.expr
            return
        self.unknown_column(node, scope, clause)

    def unknown_column(self, node, scope, clause):
        name = f"{node.table}.{node.name}" if node.table else node.name
        hint = None
        if node.table:
            labels = {t for c in scope.cols for t in c.tables}
            if node.table.lower() in scope.aliases:
                alias = scope.aliases[node.table.lower()]
                hint = f"{node.table} a reçu l'alias {alias} : écrivez {alias}.{node.name}."
            elif node.table.lower() not in {t.lower() for t in labels}:
                if node.table.lower() in self._lookup:
                    hint = f"La table {node.table} n'est pas dans le FROM : ajoutez-la."
                else:
                    hint = self.suggest(node.table, labels | set(self.schema))
        owners = [t for t, cols in self.schema.items()
                  if node.name.lower() in (c.lower() for c in cols)]
        if not hint and owners and not node.table:
            hint = f"Cette colonne est dans {' et '.join(owners)} : ajoutez la table au FROM."
        hint = hint or self.suggest(node.name, [c.name for c in scope.cols])
        if not hint and scope.cols:
            hint = f"S'il s'agit d'un texte, mettez-le entre guillemets : '{node.name}'."
        raise SqlError(f"Colonne « {name} » inconnue dans {clause}.", node.span, hint)

    # ---- canonical text, to compare two expressions ------------------------
    def canon(self, node, across=False):
        """Same text for same meaning: case, spacing, prefix and a=b / b=a are ignored.

        across=True is for comparing two different queries: aliases and the contents of
        sub-queries are then ignored.
        """
        def go(n):
            n = self.unalias(n)
            if isinstance(n, N.Column):
                return n.base or n.name.lower() if across else f"{n.origin or n.name.lower()}@{n.depth}"
            if isinstance(n, N.Literal):
                return repr(n.value)
            if isinstance(n, N.Binary):
                left, right, op = go(n.left), go(n.right), n.op
                if op in (">", ">="):
                    left, right, op = right, left, {">": "<", ">=": "<="}[op]
                if op in ("=", "<>") and right < left:
                    left, right = right, left
                return f"{left} {op} {right}"
            if isinstance(n, N.Logic):
                return "(" + f" {n.op} ".join(sorted(go(i) for i in n.items)) + ")"
            if isinstance(n, N.Func):
                inner = "*" if n.star else ", ".join(go(a) for a in n.args)
                return f"{n.name}({'DISTINCT ' if n.distinct else ''}{inner})"
            if hasattr(n, "query"):
                if not across:
                    return self.text(n).lower()
                inner = go(n.expr) if hasattr(n, "expr") else ""
                negated = "NOT " if getattr(n, "negated", False) else ""
                return f"{negated}{type(n).__name__}({inner})"
            parts = [type(n).__name__]
            parts += [str(getattr(n, a)) for a in ("op", "negated") if hasattr(n, a)]
            return f"{' '.join(parts)}({', '.join(go(c) for c in N.children(n))})"
        return go(node)
