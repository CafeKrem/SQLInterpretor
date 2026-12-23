"""Runs a bound query, one transformation at a time.

Logical order: FROM > WHERE > GROUP BY > HAVING > SELECT > DISTINCT > ORDER BY > LIMIT.

Two ways of reading `FROM A, B WHERE A.x = B.x`:
- "cartesien": every pair is built first, then WHERE filters, as the standard defines it
  (what the interface shows by default);
- "jointure": the join condition is applied as soon as both tables are there, which is closer
  to what a real DBMS does, and faster.
Both give the same result.
"""

from . import nodes as N
from .binder import Binder, Col
from .budget import tick
from .errors import SqlError
from .explain import Explainer, plural, show
from .parser import parse
from .tracing import MAX_RESULT, Tracer, ast_json, clean, columns
from .values import Evaluator, Frame, sort_key

MAX_PAIRS = 3_000_000
MAX_ROWS = 200_000
MAX_SQL = 5_000  # characters

OPTIMISER_NOTE = (
    "Attention : c'est la définition de la requête, pas ce que fait un vrai SGBD. Son optimiseur "
    "évite de construire ce produit : il applique les conditions de jointure au plus tôt, utilise "
    "des index et choisit l'ordre des tables. Le résultat est le même.")


class Relation:
    def __init__(self, title, cols, rows):
        self.title, self.cols, self.rows = title, cols, rows

    def as_tuple(self):
        return self.title, self.cols, self.rows


def run(sql, db, mode="jointure", trace=True, read_only=False):
    """Parses, checks and executes `sql`. Returns a JSON-ready dict."""
    if len(sql) > MAX_SQL:
        raise SqlError(f"Requête trop longue : {MAX_SQL} caractères au plus.")
    tree = parse(sql)
    executor = Executor(sql, db, mode, trace)
    if not isinstance(tree, N.QUERY):
        if read_only:
            raise SqlError("Seule une requête SELECT peut être utilisée ici.", tree.span)
        return executor.run_change(tree)
    executor.binder.bind_query(tree)
    tree_json = ast_json(tree, executor.binder.text) if trace else None
    relation = executor.query(tree, ())
    return {"type": "select", "ast": tree_json, "steps": executor.tracer.steps,
            "columns": columns(relation.cols), "rows": [clean(r) for r in relation.rows[:MAX_RESULT]],
            "total": len(relation.rows), "tree": tree, "binder": executor.binder,
            "relation": relation}


class Executor:
    def __init__(self, sql, db, mode, trace):
        self.db = db
        self.mode = mode
        self.binder = Binder(sql, db.schema)
        self.text = self.binder.text
        self.eval = Evaluator(self.subquery_rows)
        self.say = Explainer(self.binder, self.eval)
        self.tracer = Tracer()
        self.tracing = trace
        self.where_note_given = False
        self.product_note_given = False
        self.outer_cols = []
        self.cache = {}  # sub-queries that do not depend on the outer row run only once

    def used(self, exprs, cols):
        """The columns of `cols` read by these expressions, as [table, name]."""
        found = {}
        for expr in exprs:
            for node in self.binder.walk_aliases(expr):
                if isinstance(node, N.Column) and node.depth == 0 and not node.alias_of \
                        and node.index < len(cols):
                    found[cols[node.index].table, cols[node.index].name] = True
            for query in N.subqueries(expr):  # columns read from inside a correlated sub-query
                if query.correlated:
                    for node in self.outer_columns(query, 1):
                        if node.index < len(cols):
                            found[cols[node.index].table, cols[node.index].name] = True
        return list(found)

    def outer_columns(self, query, depth):
        if isinstance(query, N.Compound):
            return self.outer_columns(query.left, depth) + self.outer_columns(query.right, depth)
        exprs = N.conjuncts(query.where) + [i.expr for i in query.info.items] \
            + N.conjuncts(query.having)
        out = []
        for expr in exprs:
            out += [n for n in N.walk(expr) if isinstance(n, N.Column) and n.depth == depth]
            for inner in N.subqueries(expr):
                out += self.outer_columns(inner, depth + 1)
        return out

    # ---- sub-queries -------------------------------------------------------
    def subquery_rows(self, query, frames):
        if not query.correlated:
            if query.id not in self.cache:
                self.cache[query.id] = self.silently(query, frames)
            return self.cache[query.id]
        key = (query.id, tuple(f.row for f in frames))
        if key not in self.cache:
            self.cache[key] = self.silently(query, frames)
        return self.cache[key]

    def silently(self, query, frames):
        tracing, self.tracing = self.tracing, False
        try:
            return self.query(query, frames).rows
        finally:
            self.tracing = tracing

    def show_subqueries(self, exprs, frames):
        """Traces the sub-queries of `exprs` before the step that needs them."""
        if not self.tracing:
            return
        outer_cols = self.outer_cols  # running the sub-query overwrites it
        for query in (q for e in exprs for q in N.subqueries(e)):
            if query.correlated and frames is None:
                continue  # no outer row, so it never runs
            label = "Sous-requête"
            if query.correlated:
                label = "Sous-requête, exemple pour la 1re ligne"
            self.tracer.context.append(label)
            first = len(self.tracer.steps)
            rows = self.query(query, frames or ()).rows
            self.tracer.context.pop()
            if query.correlated:
                values = ", ".join(
                    f"{c.name} = {show(v)}" for c, v in zip(outer_cols, frames[-1].row))
                self.tracer.steps[first]["notes"].insert(
                    0, "Cette sous-requête dépend de la requête extérieure : elle est refaite pour "
                       f"chaque ligne. Voici son déroulement pour la première ({values}).")
            else:
                self.cache[query.id] = rows

    # ---- queries -----------------------------------------------------------
    def query(self, query, outer):
        tick()
        if isinstance(query, N.Compound):
            return self.compound(query, outer)
        return self.select(query, outer)

    def select(self, sel, outer):
        info = sel.info
        rel, pending = self.from_clause(sel, outer)
        for condition in pending:
            rel = self.filter(sel, rel, condition, outer)

        if info.grouped:
            rel, frames = self.group(sel, rel, outer)
            if sel.having:
                rel, frames = self.having(sel, rel, frames)
        else:
            frames = [outer + (Frame(row),) for row in rel.rows]

        rel = self.project(sel, rel, frames)
        if sel.distinct:
            rel, frames = self.distinct(sel, rel, frames)
        if sel.order_by:
            rel = self.sort(sel, rel, frames)
        return self.limit(sel, rel)

    # ---- FROM --------------------------------------------------------------
    def from_clause(self, sel, outer):
        """Returns the joined table and the WHERE conditions still to apply."""
        pending = N.conjuncts(sel.where)
        if not sel.from_:
            return Relation("Aucune table", [], [()]), pending
        rel = None
        for item in sel.from_:
            right = self.from_item(sel, item, outer, first=rel is None)
            if rel is None:
                rel = right
                continue
            conditions = []
            if self.mode == "jointure":
                conditions = [c for c in pending
                              if self.links(c, len(rel.cols), len(rel.cols) + len(right.cols))]
                pending = [c for c in pending if c not in conditions]
            rel = self.join(sel, rel, right, conditions, "INNER", outer, item,
                            later=any(self.links(c, len(rel.cols), None) for c in pending))
        return rel, pending

    @staticmethod
    def links(condition, low, high):
        """Does this comparison relate the table starting at column `low` to earlier ones?

        With high=None: does it relate a later table to anything?
        """
        if not isinstance(condition, N.Binary) or N.subqueries(condition):
            return False
        indexes = [n.index for n in N.walk(condition) if isinstance(n, N.Column) and n.depth == 0]
        if len(indexes) < 2:
            return False
        if high is None:
            return max(indexes) >= low
        return min(indexes) < low <= max(indexes) < high

    def from_item(self, sel, item, outer, first):
        if isinstance(item, N.TableRef):
            label = item.alias or item.name
            cols = [Col(c, label, item.name) for c in self.db.schema[item.name]]
            rel = Relation(label if label == item.name else f"{item.name} ({label})",
                           cols, self.db.rows(item.name))
            if first and self.tracing:
                self.tracer.add(
                    "scan", "FROM", f"Lire la table {item.name}",
                    f"On part de toutes les lignes de `{item.name}` : "
                    f"{plural(len(rel.rows), 'ligne')}, {plural(len(cols), 'colonne')}."
                    + (f" Elle s'appelle `{label}` dans cette requête." if item.alias else ""),
                    rel.as_tuple(), nodes=[sel.clauses["FROM"].id, item.id], spans=[item.span])
            return rel
        if isinstance(item, N.Derived):
            label = item.alias or "sous-requête"
            if self.tracing:
                self.tracer.context.append(f"Table dérivée {item.alias or ''}".strip())
            inner = self.query(item.query, ())
            if self.tracing:
                self.tracer.context.pop()
            cols = [Col(c.name, item.alias, c.base) for c in inner.cols]
            rel = Relation(label, cols, inner.rows)
            if first and self.tracing:
                self.tracer.add(
                    "derived", "FROM", f"Utiliser le résultat comme table {label}",
                    f"Le résultat de la sous-requête devient une table temporaire de "
                    f"{plural(len(rel.rows), 'ligne')}.", rel.as_tuple(),
                    nodes=[sel.clauses["FROM"].id, item.id], spans=[item.span])
            return rel
        left = self.from_item(sel, item.left, outer, first)
        right = self.from_item(sel, item.right, outer, False)
        return self.join(sel, left, right, [item.on] if item.on else [], item.kind, outer, item,
                         using=item.using)

    def join(self, sel, left, right, conditions, kind, outer, item, using=None, later=False):
        if len(left.rows) * len(right.rows) > MAX_PAIRS:
            raise SqlError(
                f"Le produit de {len(left.rows)} × {len(right.rows)} lignes est trop grand.",
                item.span, "Il manque sans doute une condition de jointure. Sinon, passez en "
                           "lecture « par jointures ».")
        self.outer_cols = left.cols + right.cols
        if conditions and left.rows and right.rows:
            self.show_subqueries(conditions, outer + (Frame(left.rows[0] + right.rows[0]),))
        pairs = []
        if using:
            lk = [next(i for i, c in enumerate(left.cols) if c.matches(None, u)) for u in using]
            rk = [next(i for i, c in enumerate(right.cols) if c.matches(None, u)) for u in using]
            match = lambda a, b: all(a[i] is not None and a[i] == b[j] for i, j in zip(lk, rk))
        else:
            match = lambda a, b: all(
                self.eval.test(c, outer + (Frame(a + b),)) for c in conditions)
        used_right = set()
        for i, a in enumerate(left.rows):
            tick()
            found = False
            for j, b in enumerate(right.rows):
                if match(a, b):
                    pairs.append((i, j))
                    used_right.add(j)
                    found = True
            if not found and kind in ("LEFT", "FULL"):
                pairs.append((i, None))
            if len(pairs) > MAX_ROWS:
                raise SqlError(f"La jointure dépasse {MAX_ROWS} lignes.", item.span,
                               "Il manque sans doute une condition de jointure.")
        if kind in ("RIGHT", "FULL"):
            pairs += [(None, j) for j in range(len(right.rows)) if j not in used_right]

        no_left, no_right = (None,) * len(left.cols), (None,) * len(right.cols)
        drop = set(rk) if using else set()
        cols = list(left.cols)
        if using:
            for i, j in zip(lk, rk):
                c = cols[i]
                cols[i] = Col(c.name, c.table, c.base, c.tables + right.cols[j].tables)
        cols += [c for j, c in enumerate(right.cols) if j not in drop]
        rows = []
        for i, j in pairs:
            a = left.rows[i] if i is not None else no_left
            b = right.rows[j] if j is not None else no_right
            if using:
                a = list(a)
                for x, y in zip(lk, rk):
                    a[x] = a[x] if a[x] is not None else b[y]
                a, b = tuple(a), tuple(v for y, v in enumerate(b) if y not in drop)
            rows.append(a + b)
        rel = Relation(f"{left.title} ⋈ {right.title}" if conditions or using
                       else f"{left.title} × {right.title}", cols, rows)
        if self.tracing:
            self.trace_join(sel, left, right, rel, pairs, conditions, kind, outer, item, using, later)
        return rel

    def trace_join(self, sel, left, right, rel, pairs, conditions, kind, outer, item, using, later):
        total = len(left.rows) * len(right.rows)
        src = lambda i: [(n, r) for n, r in enumerate(pairs[i]) if r is not None]
        nodes = [sel.clauses["FROM"].id, item.id] + [c.id for c in conditions]
        spans = [item.span] + [c.span for c in conditions]
        notes = []
        if not conditions and not using:
            title = f"Produit cartésien avec {right.title}"
            text = (f"Chaque ligne de gauche est associée à chaque ligne de `{right.title}` : "
                    f"{len(left.rows)} × {len(right.rows)} = {plural(total, 'ligne')}.")
            if later and self.mode == "cartesien":
                text += " La condition de jointure, écrite dans WHERE, fera le tri ensuite."
                if not self.product_note_given:
                    self.product_note_given = True
                    notes.append(OPTIMISER_NOTE)
            elif later:
                notes.append(f"Aucune condition ne relie encore {right.title} aux tables déjà "
                             "lues. Le lien viendra avec une table suivante.")
            elif kind != "CROSS":
                notes.append(f"Attention : aucune condition de jointure ne relie {right.title} aux "
                             "autres tables. C'est presque toujours un oubli.")
            self.tracer.add("product", "FROM", title, text, rel.as_tuple(),
                            [left.as_tuple(), right.as_tuple()], src, nodes=nodes, spans=spans,
                            notes=notes, examined=total)
            return
        condition = (" et ".join(self.say.phrase(c) for c in conditions) if conditions
                     else "les colonnes " + ", ".join(f"`{u}`" for u in using) + " sont égales")
        text = (f"Pour chaque ligne de gauche, on cherche les lignes de `{right.title}` pour "
                f"lesquelles {condition}. Sur {total} couples possibles, "
                f"{plural(len(rel.rows), 'est gardé', 'sont gardés')}.")
        lost = [len(side.rows) - len({p[n] for p in pairs if p[n] is not None})
                for n, side in enumerate((left, right))]
        for count, side in zip(lost, (left, right)):
            if count and kind == "INNER":
                text += (f" {plural(count, 'ligne')} de `{side.title}` "
                         f"{'disparaît' if count == 1 else 'disparaissent'}, faute de correspondance.")
        if any(None in p for p in pairs):
            padded = sum(None in p for p in pairs)
            text += f" {plural(padded, 'ligne')} sans correspondance, complétée(s) par des NULL."
        if conditions and not isinstance(item, N.Join) and not self.where_note_given:
            self.where_note_given = True  # once per query is enough
            notes.append("La condition est écrite dans WHERE, mais elle joue le rôle d'un "
                         "JOIN … ON : on l'applique dès que les deux tables sont là.")
        name = {"INNER": "Jointure", "LEFT": "Jointure externe gauche",
                "RIGHT": "Jointure externe droite", "FULL": "Jointure externe complète",
                "CROSS": "Produit cartésien"}[kind]
        out_why = None
        if conditions:
            def out_why(i):
                if None in pairs[i]:
                    return "Aucune correspondance : colonnes complétées par NULL"
                frame = outer + (Frame(rel.rows[i]),)
                return " ; ".join(self.say.describe(c, frame) for c in conditions)
        self.tracer.add("join" if kind == "INNER" else "outer", "FROM", f"{name} avec {right.title}",
                        text, rel.as_tuple(), [left.as_tuple(), right.as_tuple()], src,
                        out_why=out_why, nodes=nodes, spans=spans, notes=notes, examined=total,
                        used=self.used(conditions, left.cols + right.cols) if conditions
                        else [(c.table, c.name) for c in left.cols + right.cols
                              if any(c.matches(None, u) for u in using)])

    # ---- WHERE -------------------------------------------------------------
    def filter(self, sel, rel, condition, outer):
        self.outer_cols = rel.cols
        self.show_subqueries([condition], outer + (Frame(rel.rows[0]),) if rel.rows else None)
        frames = [outer + (Frame(row),) for row in rel.rows]
        kept = [i for i, f in enumerate(frames) if self.eval.test(condition, f)]
        out = Relation(rel.title, rel.cols, [rel.rows[i] for i in kept])
        if self.tracing:
            keep = set(kept)
            clause = [sel.clauses["WHERE"].id] if isinstance(sel, N.Select) else []
            is_join = self.links(condition, 1, None) and len(
                {rel.cols[n.index].table for n in N.walk(condition)
                 if isinstance(n, N.Column) and n.depth == 0}) > 1
            self.tracer.add(
                "filter", "WHERE",
                "Filtrer : condition de jointure" if is_join else f"Filtrer : {self.short(condition)}",
                f"On garde les lignes pour lesquelles {self.say.phrase(condition)}. "
                + self.balance(len(rel.rows), len(kept)),
                ("Lignes gardées", out.cols, out.rows), [rel.as_tuple()],
                lambda i: [(0, kept[i])], lambda i: self.say.describe(condition, frames[i]),
                lambda i: i in keep, nodes=clause + [condition.id], spans=[condition.span],
                notes=[self.null_trap(condition, outer)], used=self.used([condition], rel.cols))
        return out

    def short(self, node):
        if hasattr(node, "query") and hasattr(node, "expr"):
            return f"{self.text(node.expr)} {'NOT ' if getattr(node, 'negated', 0) else ''}IN (…)"
        text = self.text(node)
        return text if len(text) < 44 else text[:42] + "…"

    @staticmethod
    def balance(before, after, word="ligne"):
        lost = before - after
        if not before:
            return "Il n'y avait déjà plus aucune ligne."
        if not lost:
            return f"Les {before} {word}s passent toutes." if before > 1 and word == "ligne" else \
                f"Rien n'est éliminé ({plural(before, word)})."
        kept = "aucune" if word == "ligne" else "aucun"
        return (f"Sur {plural(before, word)}, {after or kept} "
                f"{'reste' if after < 2 else 'restent'} et {lost} "
                f"{'est éliminé' if lost == 1 else 'sont éliminé'}"
                f"{'e' if word == 'ligne' else ''}{'' if lost == 1 else 's'}.")

    def null_trap(self, condition, outer):
        for node in N.walk(condition):
            if isinstance(node, N.InQuery) and node.negated and not node.query.correlated:
                if any(r[0] is None for r in self.subquery_rows(node.query, outer)):
                    return ("Piège : la sous-requête contient un NULL. NOT IN n'est alors jamais "
                            "vrai et le résultat est vide. Ajoutez IS NOT NULL dans la sous-requête.")
            if isinstance(node, N.Binary) and node.op in ("=", "<>"):
                if any(isinstance(s, N.Literal) and s.value is None for s in (node.left, node.right)):
                    return "Piège : « = NULL » n'est jamais vrai. Écrivez IS NULL ou IS NOT NULL."
        return None

    # ---- GROUP BY / HAVING -------------------------------------------------
    def group(self, sel, rel, outer):
        groups = {}
        for i, row in enumerate(rel.rows):
            frame = outer + (Frame(row),)
            key = tuple(self.eval.eval(g, frame) for g in sel.group_by)
            groups.setdefault(key, []).append(i)
        if not sel.group_by and not groups:
            groups[()] = []
        members = list(groups.values())
        blank = (None,) * len(rel.cols)
        frames = [outer + (Frame(rel.rows[m[0]] if m else blank, [rel.rows[i] for i in m]),)
                  for m in members]
        info = sel.info
        cols = []
        for expr in sel.group_by:
            target = self.binder.unalias(expr)
            source = rel.cols[target.index] if isinstance(target, N.Column) and target.depth == 0 \
                else None
            cols.append(Col(source.name if source else self.text(expr),
                            source.table if source else None, source.base if source else ""))
        cols += [Col(self.text(b.alias_of or b), rel.cols[b.index].table) for b in info.bare]
        cols += [Col(self.text(a)) for a in info.aggregates]
        exprs = sel.group_by + info.bare + info.aggregates
        rows = [tuple(self.eval.eval(e, f) for e in exprs) for f in frames]
        out = Relation("Groupes" if sel.group_by else "Groupe unique", cols, rows)
        if self.tracing:
            group_of = {i: g for g, m in enumerate(members) for i in m}
            calls = ", ".join(f"`{self.text(a)}`" for a in info.aggregates)
            notes = []
            if info.bare:
                names = ", ".join(self.text(b) for b in info.bare)
                notes.append(f"Attention : {names} n'est ni dans GROUP BY ni dans une fonction "
                             "d'agrégation. Sa valeur est prise au hasard dans le groupe (ici, la "
                             "première ligne) ; la plupart des SGBD refusent cette requête.")
            for a in info.aggregates:
                if a.distinct:
                    doubles = sum(
                        len(v) != len(set(v)) for v in
                        (self.eval.aggregate_values(a, f) for f in frames))
                    notes.append(
                        f"Le DISTINCT de {self.text(a)} est utile ici : une même valeur se répète"
                        + (f" dans {plural(doubles, 'groupe')}." if sel.group_by else ".")
                        if doubles else
                        f"Sur ces données, le DISTINCT de {self.text(a)} ne change rien. Il reste "
                        "nécessaire si une valeur peut se répéter dans un groupe.")
            if sel.group_by:
                keys = ", ".join(f"`{self.text(g)}`" for g in sel.group_by)
                title = f"Former les groupes par {', '.join(self.text(g) for g in sel.group_by)}"
                text = (f"Les lignes qui ont les mêmes valeurs de {keys} forment un groupe : "
                        f"{plural(len(rel.rows), 'ligne donne', 'lignes donnent')} "
                        f"{plural(len(rows), 'groupe')}."
                        + (f" Pour chacun, on calcule {calls}." if calls else ""))
            else:
                title = f"Calculer {', '.join(self.text(a) for a in info.aggregates)}"
                text = (f"{plural(len(rel.rows), 'ligne est résumée', 'lignes sont résumées')} en une "
                        f"seule, avec {calls}.")
            clause_names = ["GROUP BY"] if sel.group_by else ["SELECT"]
            spans = [g.span for g in sel.group_by] + [a.span for a in info.aggregates]
            self.tracer.add(
                "group" if sel.group_by else "aggregate", "GROUP BY" if sel.group_by else "SELECT",
                title, text, out.as_tuple(), [rel.as_tuple()],
                lambda i: [(0, r) for r in members[i]],
                (lambda i: f"Groupe n° {group_of[i] + 1}") if sel.group_by else None, notes=notes,
                out_why=lambda i: " ; ".join(
                    [plural(len(members[i]), "ligne")]
                    + [self.say.describe_aggregate(a, frames[i]) for a in info.aggregates]),
                nodes=[sel.clauses[c].id for c in clause_names] + [a.id for a in info.aggregates]
                + [g.id for g in sel.group_by], spans=spans,
                used=self.used(sel.group_by + info.aggregates, rel.cols))
            for step_input in self.tracer.steps[-1]["inputs"]:
                for row in step_input["rows"]:
                    row["group"] = group_of[row["i"]]
            for row in self.tracer.steps[-1]["output"]["rows"]:
                row["group"] = row["i"]
        return out, frames

    def having(self, sel, rel, frames):
        self.outer_cols = sel.info.cols
        self.show_subqueries([sel.having], frames[0] if frames else None)
        kept = [i for i, f in enumerate(frames) if self.eval.test(sel.having, f)]
        out = Relation("Groupes gardés", rel.cols, [rel.rows[i] for i in kept])
        if self.tracing:
            keep = set(kept)
            self.tracer.add(
                "having", "HAVING", f"Filtrer les groupes : {self.short(sel.having)}",
                f"On garde les groupes pour lesquels {self.say.phrase(sel.having)}. "
                + self.balance(len(rel.rows), len(kept), "groupe"),
                out.as_tuple(), [rel.as_tuple()], lambda i: [(0, kept[i])],
                lambda i: self.say.describe(sel.having, frames[i]), lambda i: i in keep,
                nodes=[sel.clauses["HAVING"].id, sel.having.id], spans=[sel.having.span],
                used=[(None, self.text(n)) for n in self.binder.walk_aliases(sel.having)
                      if N.is_aggregate(n)] + self.used([sel.having], sel.info.cols),
                notes=[self.null_trap(sel.having, frames[0][:-1] if frames else ())])
        return out, [frames[i] for i in kept]

    # ---- SELECT / DISTINCT -------------------------------------------------
    def project(self, sel, rel, frames):
        info = sel.info
        self.outer_cols = info.cols
        self.show_subqueries([i.expr for i in info.items], frames[0] if frames else None)
        rows = [tuple(self.eval.eval(i.expr, f) for i in info.items) for f in frames]
        out = Relation("Résultat", info.out, rows)
        if self.tracing:
            doubles = len(rows) - len(set(rows))
            notes = []
            if doubles:
                notes.append(
                    f"{plural(doubles, 'ligne est', 'lignes sont')} en double. "
                    + ("DISTINCT va s'en occuper à l'étape suivante." if sel.distinct else
                       "Dans une sous-requête, cela ne change rien au test qui l'utilise."
                       if self.tracer.context else
                       "Sans DISTINCT, les doublons restent : est-ce ce que demande la question ?"))
            names = ", ".join(f"`{c.name}`" for c in info.out)
            self.tracer.add(
                "project", "SELECT", f"Choisir {plural(len(info.out), 'colonne')}",
                f"On affiche {names}. "
                + (f"Les colonnes passent de {len(rel.cols)} à {len(info.out)}, le"
                   if len(rel.cols) != len(info.out) else "Le")
                + f" nombre de lignes ne change pas ({len(rows)}).",
                out.as_tuple(), [rel.as_tuple()], lambda i: [(0, i)],
                nodes=[sel.clauses["SELECT"].id] + [i.id for i in sel.items],
                spans=[i.span for i in sel.items], notes=notes,
                used=self.used([i.expr for i in info.items], info.cols)
                + [(None, self.text(a)) for a in info.aggregates])
        return out

    def distinct(self, sel, rel, frames):
        groups = {}
        for i, row in enumerate(rel.rows):
            groups.setdefault(row, []).append(i)
        members = list(groups.values())
        out = Relation("Résultat sans doublons", rel.cols, list(groups))
        if self.tracing:
            first = {i: m[0] for m in members for i in m}
            lost = len(rel.rows) - len(out.rows)
            text = (f"On compare les lignes entières : {plural(lost, 'doublon est supprimé', 'doublons sont supprimés')}, "
                    f"{plural(len(out.rows), 'ligne reste', 'lignes restent')}." if lost else
                    "On compare les lignes entières : il n'y a aucun doublon à supprimer.")
            notes = [] if lost else [
                "Sur ces données, DISTINCT ne change rien. Soit des doublons sont possibles avec "
                "d'autres données (justifiez-le), soit il est inutile : enlevez-le."]
            self.tracer.add(
                "distinct", "DISTINCT", "Supprimer les doublons", text, out.as_tuple(),
                [rel.as_tuple()], lambda i: [(0, r) for r in members[i]],
                lambda i: "Première apparition : gardée" if first[i] == i
                else f"Identique à la ligne {first[i] + 1} : supprimée",
                lambda i: first[i] == i, nodes=[sel.clauses["DISTINCT"].id],
                spans=[sel.clauses["DISTINCT"].span], notes=notes)
        return out, [frames[m[0]] for m in members]

    # ---- ORDER BY / LIMIT --------------------------------------------------
    def sort(self, query, rel, frames):
        def key_value(key, i):
            if isinstance(key.expr, N.Literal) and isinstance(key.expr.value, int):
                return rel.rows[i][key.expr.value - 1]
            return self.eval.eval(key.expr, frames[i])

        order = list(range(len(rel.rows)))
        for key in reversed(query.order_by):  # stable sorts, least important key first
            order.sort(key=lambda i: sort_key(key_value(key, i)), reverse=key.desc)
        out = Relation("Résultat trié", rel.cols, [rel.rows[i] for i in order])
        if self.tracing:
            keys = " puis ".join(
                f"`{self.text(k.expr)}` {'décroissant' if k.desc else 'croissant'}"
                for k in query.order_by)
            self.tracer.add(
                "sort", "ORDER BY", "Trier le résultat",
                f"Les lignes sont rangées par {keys}. Leur contenu ne change pas.",
                out.as_tuple(), [rel.as_tuple()], lambda i: [(0, order[i])],
                out_why=lambda i: "Clé de tri : " + ", ".join(
                    show(key_value(k, order[i])) for k in query.order_by),
                nodes=[query.clauses["ORDER BY"].id] + [k.id for k in query.order_by],
                spans=[k.span for k in query.order_by],
                used=[(rel.cols[k.expr.value - 1].table, rel.cols[k.expr.value - 1].name)
                      for k in query.order_by if isinstance(k.expr, N.Literal)]
                + self.used([k.expr for k in query.order_by],
                            query.info.cols if isinstance(query, N.Select) else rel.cols))
        return out

    def limit(self, query, rel):
        if not query.limit:
            return rel
        start = query.offset.value if query.offset else 0
        out = Relation("Résultat limité", rel.cols, rel.rows[start:start + query.limit.value])
        if self.tracing:
            self.tracer.add(
                "limit", "LIMIT", f"Garder {plural(query.limit.value, 'ligne')} au plus",
                f"On saute {plural(start, 'ligne')} puis on en garde au plus {query.limit.value}."
                if start else f"On garde les {query.limit.value} premières lignes.",
                out.as_tuple(), [rel.as_tuple()], lambda i: [(0, start + i)], None,
                lambda i: start <= i < start + query.limit.value,
                nodes=[query.clauses["LIMIT"].id], spans=[query.clauses["LIMIT"].span])
        return out

    # ---- UNION / INTERSECT / EXCEPT ----------------------------------------
    def compound(self, query, outer):
        sides = []
        for label, side in (("Première requête", query.left), ("Seconde requête", query.right)):
            if self.tracing:
                self.tracer.context.append(label)
            rel = self.query(side, outer)
            if self.tracing:
                self.tracer.context.pop()
            sides.append(Relation(label, rel.cols, rel.rows))
        left, right = sides
        tagged = [(r, (0, i)) for i, r in enumerate(left.rows)]
        others = [(r, (1, i)) for i, r in enumerate(right.rows)]
        if query.op == "UNION ALL":
            rows, sources = [r for r, _ in tagged + others], [[s] for _, s in tagged + others]
        else:
            in_right = set(right.rows)
            if query.op == "INTERSECT":
                in_left = set(left.rows)
                pool = [t for t in tagged if t[0] in in_right] + [
                    t for t in others if t[0] in in_left]
            elif query.op == "EXCEPT":
                pool = [t for t in tagged if t[0] not in in_right]
            else:
                pool = tagged + others
            merged = {}
            for row, source in pool:
                merged.setdefault(row, []).append(source)
            rows, sources = list(merged), list(merged.values())
        out = Relation("Résultat", query.info.out, rows)
        if self.tracing:
            words = {"UNION": "présentes dans l'une ou l'autre requête, sans doublons",
                     "UNION ALL": "des deux requêtes, doublons compris",
                     "INTERSECT": "présentes dans les deux requêtes",
                     "EXCEPT": "de la première requête absentes de la seconde"}
            self.tracer.add(
                "set", query.op, f"Combiner les résultats : {query.op}",
                f"On garde les lignes {words[query.op]} : {plural(len(rows), 'ligne')}.",
                out.as_tuple(), [left.as_tuple(), right.as_tuple()], lambda i: sources[i],
                nodes=[query.id], spans=[query.span])
        if query.order_by:
            out = self.sort(query, out, [outer + (Frame(r),) for r in out.rows])
        return self.limit(query, out)

    # ---- INSERT / UPDATE / DELETE ------------------------------------------
    def run_change(self, node):
        table = node.table.name = self.binder.table_name(node.table)
        names = self.db.schema[table]
        cols = [Col(c, table, table) for c in names]
        tree = ast_json(node, self.text)
        if isinstance(node, N.Insert):
            summary = self.insert(node, table, names, cols)
        else:
            summary = self.update_or_delete(node, table, names, cols)
        rows = self.db.rows(table)
        return {"type": "change", "ast": tree, "steps": self.tracer.steps, "message": summary,
                "columns": columns(cols), "rows": [clean(r) for r in rows[:MAX_RESULT]],
                "total": len(rows)}

    def column_position(self, column, table, names):
        for i, name in enumerate(names):
            if name.lower() == column.name.lower():
                return i
        raise SqlError(f"Colonne « {column.name} » inconnue dans {table}.", column.span,
                       self.binder.suggest(column.name, names))

    def insert(self, node, table, names, cols):
        targets = [self.column_position(c, table, names) for c in node.columns] \
            or list(range(len(names)))
        if node.query:
            self.binder.bind_query(node.query)
            values = self.query(node.query, ()).rows
        else:
            for row in node.rows:
                for expr in row:
                    self.binder.bind_expr(expr, self.empty_scope(), "VALUES")
            values = [tuple(self.eval.eval(e, (Frame(()),)) for e in row) for row in node.rows]
        added = []
        for row in values:
            if len(row) != len(targets):
                raise SqlError(f"{len(targets)} valeurs attendues, {len(row)} fournies.", node.span,
                               f"Colonnes de {table} : {', '.join(names)}.")
            full = [None] * len(names)
            for position, value in zip(targets, row):
                full[position] = value
            added.append(tuple(full))
        before = self.db.rows(table)
        self.db.insert(table, added)
        self.tracer.add("insert", "INSERT", f"Ajouter à {table}",
                        f"{plural(len(added), 'ligne est ajoutée', 'lignes sont ajoutées')} à `{table}`, "
                        f"qui passe de {len(before)} à {len(before) + len(added)} lignes.",
                        ("Lignes ajoutées", cols, added), nodes=[node.id], spans=[node.span])
        return f"{plural(len(added), 'ligne ajoutée', 'lignes ajoutées')} à {table}."

    @staticmethod
    def empty_scope():
        from .binder import Scope
        return Scope([], None)

    def update_or_delete(self, node, table, names, cols):
        from .binder import Scope
        scope = Scope(cols, None)
        if node.where:
            for part in N.walk(node.where):
                if N.is_aggregate(part):
                    raise SqlError(f"{part.name}(…) est interdit dans WHERE.", part.span)
            self.binder.bind_expr(node.where, scope, "WHERE")
        assignments = []
        for column, expr in getattr(node, "assignments", []):
            self.binder.bind_expr(expr, scope, "SET")
            assignments.append((self.column_position(column, table, names), expr))

        with_ids = self.db.rows_with_ids(table)
        rel = Relation(table, cols, [row for _, row in with_ids])
        self.tracer.add("scan", "FROM", f"Lire la table {table}",
                        f"On part des {plural(len(with_ids), 'ligne')} de `{table}`.",
                        rel.as_tuple(), nodes=[node.table.id], spans=[node.table.span])
        ids = [i for i, _ in with_ids]
        for condition in N.conjuncts(node.where):
            mask = [self.eval.test(condition, (Frame(r),)) for r in rel.rows]
            ids = [i for i, ok in zip(ids, mask) if ok]
            rel = self.filter(node, rel, condition, ())

        if isinstance(node, N.Delete):
            self.db.delete(table, ids)
            self.tracer.add("delete", "DELETE", f"Supprimer de {table}",
                            f"{plural(len(ids), 'ligne est supprimée', 'lignes sont supprimées')}. Il en reste "
                            f"{len(with_ids) - len(ids)}.",
                            (f"{table} après suppression", cols, self.db.rows(table)),
                            [("Lignes visées", cols, rel.rows)], keep=lambda i: False,
                            nodes=[node.id], spans=[node.span])
            return f"{plural(len(ids), 'ligne supprimée', 'lignes supprimées')} de {table}."

        changed = []
        for row in rel.rows:
            new = list(row)
            for position, expr in assignments:
                new[position] = self.eval.eval(expr, (Frame(row),))
            changed.append(tuple(new))
        self.db.update(table, ids, changed)
        self.tracer.add("update", "UPDATE", f"Modifier {table}",
                        f"{plural(len(ids), 'ligne est modifiée', 'lignes sont modifiées')} : "
                        + ", ".join(f"`{names[p]}` reçoit `{self.text(e)}`" for p, e in assignments)
                        + ".", ("Après", cols, changed), [("Avant", cols, rel.rows)],
                        lambda i: [(0, i)], nodes=[node.id], spans=[node.span])
        return f"{plural(len(ids), 'ligne modifiée', 'lignes modifiées')} dans {table}."
