"""What the interface receives: one Step per transformation of the table."""

SAMPLE = 40        # rows shown per table in a step
MAX_INPUT = 120    # including the source rows of the output sample
MAX_RESULT = 1000

SYMBOLS = {"join": "⋈", "outer": "⟕", "product": "×", "filter": "σ", "having": "σ", "project": "π",
           "group": "γ", "aggregate": "γ", "distinct": "δ", "sort": "τ", "scan": "▤"}


class Tracer:
    def __init__(self):
        self.steps = []
        self.context = []  # labels of the enclosing sub-queries

    def add(self, kind, clause, title, text, output, inputs=(), src=None, why=None,
            keep=None, lesson=None, notes=(), nodes=(), spans=(), examined=None, out_why=None, used=()):
        """`inputs` and `output` are (title, cols, rows).

        src(i)    -> for output row i, list of (input number, row number)
        keep(i)   -> whether row i of the first input survives
        why(i)    -> explanation for row i of the first input
        out_why(i)-> explanation for row i of the output
        used      -> the columns this step looks at, as [table, name]
        """
        from .explain import LESSONS
        shown_out = range(min(SAMPLE, len(output[2])))
        needed = [set(range(min(SAMPLE, len(t[2])))) for t in inputs]
        if src:
            for i in shown_out:
                for number, row in src(i):
                    if len(needed[number]) < MAX_INPUT:
                        needed[number].add(row)

        # In a join, an input row that reaches no output row is dimmed as well.
        reached = None
        if len(inputs) == 2 and src:
            reached = [set(), set()]
            for i in range(len(output[2])):
                for number, row in src(i):
                    reached[number].add(row)

        tables = []
        for number, table in enumerate(inputs):
            rows = []
            for i in sorted(needed[number]):
                row = {"i": i, "v": clean(table[2][i])}
                if reached is not None:
                    row["keep"] = i in reached[number]
                elif keep and number == 0:
                    row["keep"] = bool(keep(i))
                if why and number == 0:
                    row["why"] = why(i)
                rows.append(row)
            tables.append(pack(table, rows))

        out_rows = []
        for i in shown_out:
            row = {"i": i, "v": clean(output[2][i])}
            if src:
                row["src"] = src(i)
            if out_why:
                row["why"] = out_why(i)
            out_rows.append(row)

        self.steps.append({
            "kind": kind, "clause": clause, "symbol": SYMBOLS.get(kind, "•"), "title": title,
            "text": text, "lesson": lesson or LESSONS.get(kind), "notes": [n for n in notes if n],
            "inputs": tables, "output": pack(output, out_rows), "examined": examined,
            "used": [list(u) for u in used],
            "full": output,  # every row, for the comparison; never sent to the browser
            "nodes": list(nodes), "spans": [list(s) for s in spans],
            "depth": len(self.context), "context": self.context[-1] if self.context else None,
        })


def clean(row):
    return [int(v) if isinstance(v, bool) else round(v, 10) if isinstance(v, float) else v
            for v in row]


def columns(cols):
    return [{"name": c.name, "table": c.table, "base": c.base} for c in cols]


def pack(table, rows):
    title, cols, all_rows = table
    return {"title": title, "columns": columns(cols), "rows": rows, "total": len(all_rows)}


def ast_json(node, text):
    """The AST as {id, label, detail, children} for display."""
    from . import nodes as N

    def make(node_id, label, detail="", kids=(), span=None):
        return {"id": node_id, "label": label, "detail": detail, "span": span,
                "children": [k for k in kids if k]}

    def clause(q, name, kids):
        if name not in q.clauses:
            return None
        return make(q.clauses[name].id, name, kids=kids, span=q.clauses[name].span)

    def query_tail(q):
        return [clause(q, "ORDER BY", [go(k) for k in q.order_by]),
                clause(q, "LIMIT", [go(q.limit)] if q.limit else [])]

    def go(n):
        if isinstance(n, N.Select):
            return make(0, "Requête", "", [
                clause(n, "SELECT", ([make(n.clauses["DISTINCT"].id, "DISTINCT")]
                                     if n.distinct else []) + [go(i) for i in n.items]),
                clause(n, "FROM", [go(f) for f in n.from_]),
                clause(n, "WHERE", [go(n.where)] if n.where else []),
                clause(n, "GROUP BY", [go(g) for g in n.group_by]),
                clause(n, "HAVING", [go(n.having)] if n.having else []),
                *query_tail(n)], n.span)
        if isinstance(n, N.Compound):
            return make(n.id, n.op, "", [go(n.left), go(n.right), *query_tail(n)], n.span)
        if isinstance(n, N.TableRef):
            return make(n.id, "Table", text(n), span=n.span)
        if isinstance(n, N.Derived):
            return make(n.id, "Table dérivée", n.alias or "", [go(n.query)], n.span)
        if isinstance(n, N.Join):
            label = "NATURAL JOIN" if n.natural else f"{n.kind} JOIN"
            return make(n.id, label, f"USING ({', '.join(n.using)})" if n.using else "",
                        [go(n.left), go(n.right), go(n.on) if n.on else None], n.span)
        if isinstance(n, N.Item):
            node = go(n.expr)
            return make(n.id, node["label"], text(n), node["children"], n.span)
        if isinstance(n, N.OrderKey):
            return make(n.id, "Tri", text(n), span=n.span)
        if isinstance(n, N.Insert):
            return make(n.id, "INSERT", text(n.table), [go(n.query)] if n.query else
                        [make(0, "VALUES", plural_rows(len(n.rows)))], n.span)
        if isinstance(n, (N.Update, N.Delete)):
            kids = [make(v.id, "SET", f"{c.name} = {text(v)}") for c, v in
                    getattr(n, "assignments", [])]
            kids.append(make(0, "WHERE", "", [go(n.where)]) if n.where else None)
            return make(n.id, type(n).__name__.upper(), text(n.table), kids, n.span)

        labels = {N.Literal: "Valeur", N.Column: "Colonne", N.Star: "Toutes les colonnes",
                  N.Unary: "Calcul", N.Like: "LIKE", N.Between: "BETWEEN", N.InList: "IN",
                  N.InQuery: "IN", N.Exists: "EXISTS", N.IsNull: "IS NULL", N.Not: "NOT",
                  N.Case: "CASE", N.Scalar: "Sous-requête", N.Func: "Fonction",
                  N.Quantified: getattr(n, "quantifier", "")}
        label = labels.get(type(n)) or n.op
        if isinstance(n, N.Binary):
            label = "Comparaison" if n.op in ("=", "<>", "<", "<=", ">", ">=") else "Calcul"
        if getattr(n, "negated", False):
            label = "IS NOT NULL" if label == "IS NULL" else f"NOT {label}"
        kids = [go(c) for c in N.children(n)]
        if hasattr(n, "query"):
            kids.append(go(n.query))
        detail = "" if isinstance(n, N.Logic) or hasattr(n, "query") else text(n)
        return make(n.id, label, detail, kids, n.span)

    return go(node)


def plural_rows(n):
    return f"{n} ligne" + ("s" if n > 1 else "")
