"""French wording: conditions in plain words, and each row's values put in the condition."""

from . import nodes as N
from .values import as_text, compare

LESSONS = {
    "scan": "FROM s'exécute en premier, même s'il est écrit après SELECT : avant de choisir "
            "des colonnes, il faut des lignes.",
    "join": "Une jointure relie en général une clé étrangère à la clé primaire qu'elle "
            "référence. Pour n tables, il faut au moins n − 1 conditions de jointure.",
    "outer": "Une jointure externe garde aussi les lignes sans correspondance, complétées par "
             "des NULL.",
    "product": "Le produit cartésien associe chaque ligne de gauche à chaque ligne de droite. "
               "La plupart des couples n'ont aucun sens : c'est la condition de jointure qui "
               "garde les bons.",
    "filter": "WHERE teste les lignes une par une. Seules celles dont la condition est vraie "
              "restent ; faux et inconnu (NULL) éliminent la ligne.",
    "group": "GROUP BY range dans un même groupe les lignes qui ont les mêmes valeurs. Ensuite, "
             "chaque groupe ne donne plus qu'une seule ligne.",
    "aggregate": "Sans GROUP BY, une fonction d'agrégation traite toute la table comme un seul "
                 "groupe : le résultat a exactement une ligne.",
    "having": "WHERE filtre les lignes avant le regroupement, HAVING filtre les groupes après.",
    "project": "SELECT choisit les colonnes à garder. Il n'enlève aucune ligne : des doublons "
               "peuvent donc apparaître.",
    "distinct": "DISTINCT compare les lignes entières du résultat et n'en garde qu'une de chaque. "
                "Il n'est utile que si des doublons sont possibles : sachez dire pourquoi.",
    "sort": "Une table n'a pas d'ordre. Seul ORDER BY garantit celui du résultat.",
    "limit": "LIMIT n'a de sens qu'après un ORDER BY, sinon les lignes gardées sont arbitraires.",
    "set": "UNION, INTERSECT et EXCEPT comparent des lignes entières et éliminent les doublons ; "
           "seul UNION ALL les garde.",
    "derived": "Une sous-requête dans FROM s'utilise comme une table temporaire.",
    "insert": "INSERT ajoute des lignes. Chaque clé étrangère doit désigner une ligne existante.",
    "update": "UPDATE modifie toutes les lignes qui passent le WHERE. Sans WHERE, toute la table.",
    "delete": "DELETE supprime toutes les lignes qui passent le WHERE. Sans WHERE, toute la table.",
}

VERDICT = {True: "vrai", False: "faux", None: "inconnu (NULL)"}


def plural(n, word, words=None):
    return f"{n} {word if n < 2 else words or word + 's'}"


def show(value):
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return VERDICT[value]
    if isinstance(value, float):
        return f"{value:.10g}"
    return f"'{value}'" if isinstance(value, str) else str(value)


def show_set(values, limit=8):
    values = list(dict.fromkeys(values))
    shown = ", ".join(show(v) for v in values[:limit])
    return "{" + shown + (", …" if len(values) > limit else "") + "}"


class Explainer:
    def __init__(self, binder, evaluator):
        self.text = binder.text
        self.evaluator = evaluator

    # ---- a condition in plain French ---------------------------------------
    def phrase(self, node):
        t = self.text
        code = lambda n: f"`{t(n)}`"
        if isinstance(node, N.Binary):
            words = {"=": "est égal à", "<>": "est différent de", "<": "est strictement inférieur à",
                     "<=": "est inférieur ou égal à", ">": "est strictement supérieur à",
                     ">=": "est supérieur ou égal à"}
            if node.op in words:
                return f"{code(node.left)} {words[node.op]} {code(node.right)}"
        if isinstance(node, N.Like) and isinstance(node.pattern, N.Literal):
            pattern = as_text(node.pattern.value)
            core = pattern.strip("%")
            no = "ne " if node.negated else ""
            pas = " pas" if node.negated else ""
            if core and "%" not in core and "_" not in core:
                verb = {(True, True): ("contient", "par"), (True, False): ("finit", "par"),
                        (False, True): ("commence", "par"), (False, False): ("vaut", "")}[
                            (pattern.startswith("%"), pattern.endswith("%"))]
                link = f" {verb[1]}" if verb[1] and verb[0] != "contient" else ""
                return f"{code(node.expr)} {no}{verb[0]}{pas}{link} « {core} »"
        if isinstance(node, N.Between):
            word = "n'est pas compris" if node.negated else "est compris"
            return f"{code(node.expr)} {word} entre {code(node.low)} et {code(node.high)} (inclus)"
        if isinstance(node, N.InList):
            word = "n'est aucune" if node.negated else "est une"
            return f"{code(node.expr)} {word} des valeurs de la liste"
        if isinstance(node, N.InQuery):
            word = "n'apparaît pas" if node.negated else "apparaît"
            return f"{code(node.expr)} {word} dans le résultat de la sous-requête"
        if isinstance(node, N.IsNull):
            return f"{code(node.expr)} {'est renseigné' if node.negated else 'est NULL'}"
        if isinstance(node, N.Exists):
            return "la sous-requête renvoie au moins une ligne"
        if isinstance(node, N.Not) and isinstance(node.expr, N.Exists):
            return "la sous-requête ne renvoie aucune ligne"
        return f"{code(node)} est vrai"

    # ---- the same condition with one row's values --------------------------
    def describe(self, node, frames):
        return f"{self.substitute(node, frames)} : {VERDICT[self.evaluator.test(node, frames)]}"

    def substitute(self, node, frames):
        ev = self.evaluator.eval
        neg = "NOT " if getattr(node, "negated", False) else ""
        if isinstance(node, N.Binary) and node.op in ("=", "<>", "<", "<=", ">", ">="):
            return f"{show(ev(node.left, frames))} {node.op} {show(ev(node.right, frames))}"
        if isinstance(node, N.Logic):
            return f" {node.op} ".join(
                f"({self.describe(i, frames)})" for i in node.items)
        if isinstance(node, N.Not):
            return f"NOT ({self.substitute(node.expr, frames)})"
        if isinstance(node, N.Like):
            return f"{show(ev(node.expr, frames))} {neg}LIKE {show(ev(node.pattern, frames))}"
        if isinstance(node, N.Between):
            return (f"{show(ev(node.expr, frames))} {neg}BETWEEN {show(ev(node.low, frames))} "
                    f"AND {show(ev(node.high, frames))}")
        if isinstance(node, N.InList):
            return f"{show(ev(node.expr, frames))} {neg}IN {show_set(ev(i, frames) for i in node.items)}"
        if isinstance(node, (N.InQuery, N.Quantified)):
            rows = self.evaluator.run_query(node.query, frames)
            found = show_set(r[0] for r in rows)
            value = show(ev(node.expr, frames))
            if isinstance(node, N.Quantified):
                return f"{value} {node.op} {node.quantifier} {found}"
            return f"{value} {neg}IN {self.focus(ev(node.expr, frames), rows, found)}"
        if isinstance(node, N.IsNull):
            return f"{show(ev(node.expr, frames))} IS {neg}NULL"
        if isinstance(node, N.Exists):
            n = len(self.evaluator.run_query(node.query, frames))
            return f"EXISTS ({plural(n, 'ligne trouvée', 'lignes trouvées')})"
        return show(ev(node, frames))

    @staticmethod
    def focus(value, rows, found):
        """If the matching value is hidden by the "…", show it."""
        hit = next((r[0] for r in rows if compare("=", r[0], value)), None)
        if hit is not None and show(hit) not in found:
            return found[:-1] + f", {show(hit)}" + "}"
        return found

    # ---- how an aggregate was computed -------------------------------------
    def describe_aggregate(self, node, frames):
        result = show(self.evaluator.eval(node, frames))
        name = self.text(node)
        if node.star:
            return f"{name} = {result}"
        values = self.evaluator.aggregate_values(node, frames)
        known = [v for v in values if v is not None]
        if node.distinct:
            return f"{name} : valeurs {show_set(known)} = {result}"
        more = ", …" if len(known) > 10 else ""
        shown = [show(v) for v in known[:10]]
        if node.name == "SUM":
            return f"{name} : {' + '.join(shown)}{' + …' if more else ''} = {result}"
        if node.name == "AVG":
            return f"{name} : ({' + '.join(shown)}{' + …' if more else ''}) / {len(known)} = {result}"
        return f"{name} de {{{', '.join(shown)}{more}}} = {result}"
