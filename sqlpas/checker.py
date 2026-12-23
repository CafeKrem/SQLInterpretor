"""Compares two queries: their results and their structure."""

import difflib
import random
from collections import Counter
from functools import lru_cache
from itertools import permutations

from . import nodes as N
from .course import FOR_CHECK
from .engine import run
from .errors import SqlError
from .explain import plural
from .lexer import Token, tokenize
from .memory import MemoryDb
from .mistakes import MISTAKES
from .questions import BY_ID
from .seed import APPL, HIST, MATH, ROWS
from .tracing import clean, columns

PHASES = ["FROM", "WHERE", "GROUP BY", "HAVING", "SELECT", "DISTINCT", "ORDER BY", "LIMIT"]


# ---- results ---------------------------------------------------------------
def compare_results(expected, got, ordered):
    """Both are Relations. Returns a dict; `kind` is "same" when they match."""
    want, have = [tuple(clean(r)) for r in expected.rows], [tuple(clean(r)) for r in got.rows]
    n, m = len(expected.cols), len(got.cols)
    if n != m:
        names = ", ".join(c.name for c in expected.cols)
        return {"kind": "columns", "message":
                f"Votre résultat a {plural(m, 'colonne')}, il en faut {n} : {names}."}
    note = None
    if Counter(want) != Counter(have) and n <= 6:
        for order in permutations(range(n)):
            moved = [tuple(r[i] for i in order) for r in have]
            if Counter(moved) == Counter(want):
                have, note = moved, "Les colonnes sont dans un autre ordre que dans la correction."
                break
    missing, extra = Counter(want) - Counter(have), Counter(have) - Counter(want)
    if not missing and not extra:
        if ordered and want != have:
            return {"kind": "order", "note": note, "message":
                    "Les lignes sont les bonnes, mais pas dans l'ordre demandé."}
        return {"kind": "same", "note": note, "message": "Les deux résultats sont identiques."}
    details = {"missing": [list(r) for r in missing.elements()][:30],
               "extra": [list(r) for r in extra.elements()][:30], "note": note}
    if set(want) == set(have):
        if len(have) > len(want):
            text = (f"Les bonnes valeurs sont là, mais {plural(len(have) - len(want), 'ligne est', 'lignes sont')} "
                    "en double. D'où viennent ces doublons, et comment les supprimer ?")
        else:
            text = (f"Il manque {plural(len(want) - len(have), 'ligne')} : des lignes identiques ont "
                    "été fusionnées, alors qu'elles représentent des choses différentes.")
        return {"kind": "duplicates", "message": text, **details}
    parts = []
    if missing:
        parts.append(f"{plural(missing.total(), 'ligne attendue est absente', 'lignes attendues sont absentes')}")
    if extra:
        parts.append(f"{plural(extra.total(), 'ligne est en trop', 'lignes sont en trop')}")
    return {"kind": "rows", "message": " et ".join(parts).capitalize() + ".", **details}


# ---- structure -------------------------------------------------------------
class Features:
    """The parts of a query that can be compared with another query.

    The dictionaries go from a canonical text to (displayed text, position in the query).
    """

    def __init__(self, result):
        self.binder = result["binder"]
        self.tables, self.table_parts, self.joins, self.conditions = [], {}, {}, {}
        self.group_by, self.having, self.order_by = {}, {}, {}
        self.other = {}
        self.columns, self.aggregates = {}, {}
        self.nodes, self.selects = [], []
        self.operators = set()
        self.visit(result["tree"], top=True)
        top = result["tree"]
        self.distinct = isinstance(top, N.Select) and top.distinct
        self.distinct_part = {"distinct": ("DISTINCT", top.clauses["DISTINCT"].span)} \
            if self.distinct else {}

    def canon(self, node):
        return self.binder.canon(node, across=True)

    def visit(self, query, top=False):
        if isinstance(query, N.Compound):
            self.operators.add(query.op)
            self.other[query.op] = (query.op, (query.left.span[1], query.right.span[0]))
            self.visit(query.left, top)
            self.visit(query.right, top)
            self.visit_tail(query)
            return
        self.selects.append(query)
        text, canon = self.binder.text, self.canon
        conditions = N.conjuncts(query.where)
        for item in query.from_:
            conditions += self.visit_from(item)
        for c in conditions:
            shown = text(c)
            if hasattr(c, "query"):  # its contents are listed with the other conditions
                shown = " ".join(self.binder.sql[c.span[0]:c.query.span[0]].split()) + "…)"
            end = c.query.span[0] if hasattr(c, "query") else c.span[1]  # not the sub-query itself
            (self.joins if self.is_join(c) else self.conditions)[canon(c)] = (
                shown, (c.span[0], end))
        for g in query.group_by:
            self.group_by[canon(g)] = (text(g), g.span)
        for h in N.conjuncts(query.having):
            self.having[canon(h)] = (text(h), h.span)
        self.visit_tail(query)
        if top:
            for i in query.info.items:
                expr_text = text(i.expr)
                star = expr_text.endswith("*") and isinstance(i.expr, N.Column)
                self.columns[canon(i.expr)] = (i.expr.name if star else expr_text, i.expr.span)
        for a in query.info.aggregates:
            self.aggregates[canon(a)] = a
        roots = conditions + [i.expr for i in query.info.items] + query.group_by
        roots += [query.having] if query.having else []
        for root in roots:
            for node in N.walk(root):
                self.nodes.append(node)
                if hasattr(node, "query"):
                    self.visit(node.query)

    def visit_tail(self, query):
        for k in query.order_by:
            direction = "décroissant" if k.desc else "croissant"
            self.order_by[f"{self.canon(k.expr)} {direction}"] = (
                f"{self.binder.text(k.expr)} ({direction})", k.span)
        if query.limit:
            clause = query.clauses["LIMIT"]
            self.other[self.binder.text(clause).lower()] = (self.binder.text(clause), clause.span)

    def visit_from(self, item):
        if isinstance(item, N.TableRef):
            number = sum(t == item.name for t in self.tables)  # 2nd use of the same table, etc.
            self.table_parts[f"{item.name}#{number}"] = (item.name, item.span)
            self.tables.append(item.name)
            return []
        if isinstance(item, N.Derived):
            self.visit(item.query)
            return []
        found = self.visit_from(item.left) + self.visit_from(item.right)
        if item.kind in ("LEFT", "RIGHT", "FULL"):
            self.operators.add("OUTER")
            self.other[f"{item.kind} JOIN"] = (f"{item.kind} JOIN",
                                               (item.left.span[1], item.right.span[0]))
        for name in item.using or []:
            self.joins[f"using {name.lower()}"] = (f"{name} (USING)", item.span)
        return found + N.conjuncts(item.on)

    @staticmethod
    def is_join(condition):
        if not isinstance(condition, N.Binary):
            return False
        origins = {n.origin.rsplit(".", 1)[0]
                   for n in N.walk(condition) if isinstance(n, N.Column)}
        return len(origins) > 1


PARTS = [("Colonnes affichées", "columns"), ("DISTINCT", "distinct_part"),
         ("Tables lues", "table_parts"), ("Jointures", "joins"), ("Conditions", "conditions"),
         ("Groupes", "group_by"), ("Filtre des groupes", "having"), ("Tri", "order_by"),
         ("Autres", "other")]


def structure_diff(a, b):
    """What each query has that the other does not, clause by clause."""
    rows = []
    for label, part in PARTS:
        left, right = getattr(a, part), getattr(b, part)
        if left or right:
            rows.append({"label": label, "common": [left[k][0] for k in left if k in right],
                         "a": [left[k][0] for k in left if k not in right],
                         "b": [right[k][0] for k in right if k not in left]})
    return rows


def difference_marks(a, b, sql_a, sql_b, same_result):
    """The positions to highlight in each text: {"a": [[start, end]...], "b": [...]}.

    Comparing words alone would flag harmless changes (order of the conditions, x = y / y = x).
    So we start from the parts that differ in meaning, and inside them keep the changed words.
    """
    words_a, words_b = changed_words(sql_a, sql_b)

    def refine(parts, words):
        out = []
        for start, end in parts:
            out += [w for w in words if start <= w[0] and w[1] <= end] or [(start, end)]
        return out

    marks_a, marks_b = [], []
    for _, part in PARTS:
        left, right = getattr(a, part), getattr(b, part)
        only_a = [v[1] for k, v in left.items() if k not in right]
        only_b = [v[1] for k, v in right.items() if k not in left]
        # One condition against one other: show the changed words. Added or removed: show it whole.
        paired = len(only_a) == len(only_b)
        marks_a += refine(only_a, words_a) if paired else only_a
        marks_b += refine(only_b, words_b) if paired else only_b
    if not marks_a and not marks_b:
        # Same parts, yet not the same result: the words are the only clue left.
        return {"a": [], "b": []} if same_result else {"a": join_spans(words_a, sql_a),
                                                       "b": join_spans(words_b, sql_b)}
    return {"a": join_spans(marks_a, sql_a), "b": join_spans(marks_b, sql_b)}


def changed_words(sql_a, sql_b):
    def tokens(sql):
        found = []
        for t in tokenize(sql):
            if t.type == "END" or t.is_op(";"):
                continue
            if t.type == "NAME" and len(found) > 1 and found[-1].is_op("."):
                found.pop()  # Table.column is one word
                owner = found.pop()
                t = Token("NAME", f"{owner.value}.{t.value}", owner.start, t.end)
            found.append(t)
        same = {"DSTRING": "STRING"}
        # "Raime" and 'Raime' are the same value; names ignore case.
        keys = [(same.get(t.type, t.type),
                 t.value.lower() if t.type == "NAME" else {"!=": "<>", "==": "="}.get(t.value, t.value))
                for t in found]
        return found, keys

    (tokens_a, keys_a), (tokens_b, keys_b) = tokens(sql_a), tokens(sql_b)
    words_a, words_b = [], []
    for kind, i1, i2, j1, j2 in difflib.SequenceMatcher(
            None, keys_a, keys_b, autojunk=False).get_opcodes():
        if kind != "equal":
            words_a += [(t.start, t.end) for t in tokens_a[i1:i2]]
            words_b += [(t.start, t.end) for t in tokens_b[j1:j2]]
    return words_a, words_b


def join_spans(spans, sql):
    """Merges neighbours separated only by spaces on one line."""
    out = []
    for start, end in sorted(set(spans)):
        end = start + len(sql[start:end].rstrip())
        if out and start <= out[-1][1]:
            out[-1][1] = max(out[-1][1], end)
        elif out and sql[out[-1][1]:start].strip(" ") == "":
            out[-1][1] = end
        else:
            out.append([start, end])
    return out


# ---- what to review --------------------------------------------------------
USELESS = {"tables_en_trop": "Une table au moins ne sert à rien.",
           "distinct_present": "Le DISTINCT ne sert à rien ici."}


def to_review(question, mine, reference, comparison):
    """The course chapters useful for this answer, and remarks on what it could do without."""
    right = comparison["kind"] == "same"
    has = lambda kind, test=lambda n: True: any(isinstance(n, kind) and test(n) for n in mine.nodes)
    extra_tables = Counter(mine.tables) - Counter(reference.tables)

    def joins():
        return right or not reference.joins.keys() - mine.joins.keys()

    def inner_query():
        wanted = {n.name.lower() for n in N.walk(reference.selects[-1].where)
                  if isinstance(n, N.Column)}
        return len(mine.selects) > 1 and (right or any(
            wanted <= {n.name.lower() for n in N.walk(s.where) if isinstance(n, N.Column)}
            for s in mine.selects[1:] if s.where))

    def in_matches():
        def pair(n):
            inner = n.query.info.out[0].name.lower()
            return isinstance(n.expr, N.Column) and (n.expr.name.lower(), inner)
        wanted = [pair(n) for n in reference.nodes if isinstance(n, N.InQuery)]
        return has(N.InQuery, lambda n: pair(n) in wanted)

    def sorting():
        if not mine.order_by:
            return 0
        short = lambda f: [k.rsplit(".", 1)[-1] for k in f.order_by]
        return short(mine) == short(reference)

    def having():
        drop = lambda f: {k.replace("DISTINCT ", "") for k in f.having}
        return bool(mine.having) and (right or drop(mine) == drop(reference))

    checks = {
        "jointures": joins,
        "tables_en_trop": lambda: bool(extra_tables),
        "distinct_present": lambda: mine.distinct,
        "negation": lambda: has(N.InQuery, lambda n: n.negated) or "EXCEPT" in mine.operators
        or has(N.Not, lambda n: isinstance(n.expr, (N.Exists, N.InQuery)))
        or has(N.Quantified, lambda n: n.quantifier == "ALL" and n.op == "<>")
        or ("OUTER" in mine.operators and has(N.IsNull)),
        "imbriquee": inner_query, "in_juste": in_matches, "tri": sorting,
        "auto_jointure": lambda: Counter(mine.tables)["Intervention"] >= 2,
        "somme": lambda: any(a.name == "SUM" for a in mine.aggregates.values()),
        "groupement": lambda: bool(mine.group_by),
        "groupement_double": lambda: mine.group_by.keys() == reference.group_by.keys(),
        "having": having,
        "compte_distinct": lambda: any(a.name == "COUNT" and a.distinct
                                       for a in mine.aggregates.values()),
        "agregat_seul": lambda: bool(mine.aggregates) and not mine.group_by,
        "like": lambda: has(N.Like, lambda n: not n.negated and any(
            isinstance(r, N.Like) and mine.canon(n) == reference.canon(r) for r in reference.nodes)),
    }
    missed = [c for c in question["checks"] if not checks[c]()]
    useless = [c for c in question.get("avoid", []) if checks[c]()]
    return {"chapters": list(dict.fromkeys(FOR_CHECK[c] for c in missed + useless)),
            "useless": [USELESS[c] for c in useless]}


# ---- other data sets -------------------------------------------------------
@lru_cache(maxsize=None)
def other_databases():
    """Small random data sets. A query that is right only by luck fails on one of them."""
    return [(i, random_database(i)) for i in range(40)]


def random_database(seed):
    rng = random.Random(seed)
    depts = list(enumerate(["FIMI", "IF", "GE", "TC", "GM"], 1))
    p2i = [(n, f"P2i {'ABCDEFGH'[n - 1]}", rng.choice([60, 75, 76, 90])) for n in range(1, 9)]
    people = [("Raime", "Théo"), ("Raime", "Alice"), ("Costa", "Théo"), ("Costa", "Inès"),
              ("Petit", "Jean"), ("Petit", "Claire")]
    teachers = [(100 + i, *p, rng.randint(1, 5)) for i, p in enumerate(people)]
    modules = [MATH, HIST, APPL, "chimie", "réseaux"]
    used = rng.sample(range(1, 9), 5)  # few p2i, so that coincidences happen
    some = rng.sample(modules, 3)
    interventions = [
        (i, rng.choice([2019, 2020, 2023, 2024, 2025, 2025, 2026]), rng.randint(1, 5) * 2,
         rng.choice(some), 100 + rng.randrange(len(people)), rng.choice(used))
        for i in range(1, 31)]
    names = [("Garcia", "Lucas"), ("Garcia", "Ana"), ("Silva", "Lucas"), ("Kim", "Jisoo")]
    students = [(i, *rng.choice(names), rng.choice([41, 85, 86, 86, 87, 87, 88, 89]),
                 rng.choice(used), rng.choice([2024, 2025, 2025, 2026])) for i in range(1, 25)]
    links = [(p, d) for p in range(1, 9) for d in range(1, 6) if rng.random() < 0.45]
    return MemoryDb(
        {"Departement": ["numDept", "nomDept"], "P2i": ["numP2i", "nomP2i", "nbPlaces"],
         "Etudiant": ["idEtudiant", "nomEtud", "prenomEtud", "groupe", "numP2i", "anneeAffectation"],
         "Enseignant": ["idEnseignant", "nomEns", "prenomEns", "numDept"],
         "Participation": ["numP2i", "numDept"],
         "Intervention": ["idIntervention", "anneeInter", "volume", "nomModule", "idEnseignant",
                          "numP2i"]},
        {"Departement": depts, "P2i": p2i, "Etudiant": students, "Enseignant": teachers,
         "Participation": links, "Intervention": interventions})


# ---- entry points ----------------------------------------------------------
def public(result):
    """Drops the Python objects that cannot be sent as JSON."""
    out = {k: v for k, v in result.items() if k not in ("tree", "binder", "relation")}
    out["steps"] = [{k: v for k, v in s.items() if k != "full"} for s in result["steps"]]
    return out


def check(question_id, sql, db, mode="jointure"):
    """Runs the student's query and compares it with the correction."""
    question = BY_ID[question_id]
    mine = run(sql, db, mode, read_only=True)
    candidates = [question["solution"]] + question.get("accepted", [])
    best = None
    for reference_sql in candidates:
        reference = run(reference_sql, db, mode, trace=False)
        ordered = bool(reference["tree"].order_by)
        comparison = compare_results(reference["relation"], mine["relation"], ordered)
        comparison["counterexample"] = None
        if comparison["kind"] == "same":
            comparison = check_elsewhere(sql, reference_sql, ordered, comparison)
        if best is None or comparison["kind"] == "same":
            best = (reference, comparison)
        if comparison["kind"] == "same":
            break
    reference, comparison = best
    review = to_review(question, Features(mine), Features(reference), comparison)
    return {**public(mine), "comparison": comparison, "review": review,
            "recognised": recognise(question_id, sql, mine, comparison["kind"] == "same", db),
            "expected_columns": columns(reference["relation"].cols),
            "expected_total": len(reference["relation"].rows)}


def recognise(question_id, sql, mine, right, db):
    """Which usual mistakes does this answer make? Positions in MISTAKES[question_id].

    A wrong answer is recognised when it reads the same tables as the example and gives the
    same result on every database. When the result is right (a useless table or DISTINCT),
    only the writing can tell.
    """
    found, features = [], Features(mine)
    for position, example in enumerate(MISTAKES.get(question_id, [])):
        try:
            other = run(example["text"], db, trace=False)
        except SqlError:
            continue  # refused: the student's error message already explains it
        theirs = Features(other)
        if Counter(theirs.tables) != Counter(features.tables):
            continue
        if right:
            if not any(row["a"] or row["b"] for row in structure_diff(features, theirs)):
                found.append(position)
            continue
        ordered = bool(mine["tree"].order_by or other["tree"].order_by)
        same = compare_results(other["relation"], mine["relation"], ordered)
        if same["kind"] == "same" and check_elsewhere(
                sql, example["text"], ordered, same)["kind"] == "same":
            found.append(position)
    return found


def check_elsewhere(sql, reference_sql, ordered, same):
    """The results match on the visible data: do they match on other data?"""
    for number, db in [(None, MemoryDb(other_databases()[0][1].schema, ROWS))] + other_databases():
        reference = run(reference_sql, db, trace=False)
        try:
            mine = run(sql, db, trace=False)
            comparison = compare_results(reference["relation"], mine["relation"], ordered)
        except SqlError as error:
            comparison = {"kind": "rows", "message": error.message, "missing": [], "extra": []}
        if comparison["kind"] != "same":
            tables = list(dict.fromkeys(Features(reference).tables))
            comparison["counterexample"] = {
                "seed": number,
                "tables": [{"title": t, "columns": [{"name": c, "table": t, "base": t}
                                                    for c in db.schema[t]],
                            "rows": [{"i": i, "v": list(r)} for i, r in enumerate(db.rows(t))],
                            "total": len(db.rows(t))} for t in tables]}
            return comparison
    return same


def compare(sql_a, sql_b, db, mode="jointure"):
    """Everything the comparison window shows."""
    sides, errors = [], []
    for sql in (sql_a, sql_b):
        try:
            sides.append(run(sql, db, mode, read_only=True))
            errors.append(None)
        except SqlError as error:
            sides.append(None)
            errors.append(error.to_json())
    out = {"a": public(sides[0]) if sides[0] else None, "b": public(sides[1]) if sides[1] else None,
           "errors": errors}
    if not all(sides):
        return out
    a, b = sides
    ordered = bool(a["tree"].order_by or b["tree"].order_by)
    result = compare_results(b["relation"], a["relation"], ordered)
    if result["kind"] == "columns":
        result["message"] = (f"A renvoie {plural(len(a['columns']), 'colonne')}, "
                             f"B en renvoie {len(b['columns'])}.")
    elif result["kind"] == "rows":
        result["message"] = (f"{plural(len(result['extra']), 'ligne')} seulement dans A, "
                             f"{plural(len(result['missing']), 'ligne')} seulement dans B.")
    elif result["kind"] == "duplicates":
        result["message"] = (f"Mêmes valeurs, mais pas le même nombre de répétitions : "
                             f"{plural(a['total'], 'ligne')} dans A, {b['total']} dans B.")
    elif result["kind"] == "order":
        result["message"] = "Mêmes lignes, mais dans un ordre différent."
    features = Features(a), Features(b)
    out.update(result=result, structure=structure_diff(*features),
               marks=difference_marks(*features, sql_a, sql_b, result["kind"] == "same"),
               phases=align_phases(a["steps"], b["steps"], result["kind"] != "same"))
    return out


def align_phases(steps_a, steps_b, different):
    """The state of both queries after each clause (main query only)."""
    def last_steps(steps):
        found = {}
        for i, step in enumerate(steps):
            if step["depth"] == 0:
                # SUM without GROUP BY also summarizes rows: align it with GROUP BY.
                phase = "GROUP BY" if step["kind"] == "aggregate" else step["clause"]
                found[phase if phase in PHASES else "Combinaison"] = i
        return found

    a, b = last_steps(steps_a), last_steps(steps_b)
    rows = []
    at_a = at_b = None  # the last step reached on each side
    now_a = now_b = None  # a clause that is absent leaves the number of rows unchanged
    for phase in PHASES[:1] + ["Combinaison"] + PHASES[1:]:
        if phase not in a and phase not in b:
            continue
        if phase in a:
            at_a = steps_a[a[phase]]["full"]
            now_a = len(at_a[2])
        if phase in b:
            at_b = steps_b[b[phase]]["full"]
            now_b = len(at_b[2])
        rows.append({"phase": phase, "a": a.get(phase), "b": b.get(phase), "rows_a": now_a,
                     "rows_b": now_b, "first_difference": False,
                     **row_differences(at_a, at_b)})
    # The clause after which the two tables never match again. A JOIN … ON facing a comma differs
    # after FROM but matches after WHERE: that is not where the mistake is.
    if different:
        first = None
        for row in reversed(rows):
            if row["rows_a"] == row["rows_b"] and not row["only_a"] and not row["only_b"]:
                break
            first = row
        if first:
            first["first_difference"] = True
    return rows


def row_differences(a, b):
    """Which rows of two intermediate tables have no twin on the other side.

    Columns are matched by origin, since the tables may have been joined in another order.
    Returns only_a = only_b = None when the two tables do not have the same columns.
    """
    if a is None or b is None:
        return {"only_a": None, "only_b": None}

    def named(cols):
        seen = Counter()
        keys = []
        for c in cols:
            key = ((c.base or c.table or "").lower(), c.name.lower())
            seen[key] += 1
            keys.append(key + (seen[key],))
        return keys

    keys_a, keys_b = named(a[1]), named(b[1])
    if sorted(keys_a) == sorted(keys_b):
        order = [keys_b.index(k) for k in keys_a]
    else:
        return {"only_a": None, "only_b": None}
    rows_a = [tuple(clean(r)) for r in a[2]]
    rows_b = [tuple(clean([r[i] for i in order])) for r in b[2]]

    def surplus(rows, others):
        left, out = Counter(others), []
        for i, row in enumerate(rows):
            if left[row]:
                left[row] -= 1
            else:
                out.append(i)
        return out
    return {"only_a": surplus(rows_a, rows_b), "only_b": surplus(rows_b, rows_a)}
