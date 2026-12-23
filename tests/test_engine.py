"""Our engine against SQLite, on the seed data and on random data."""

import sqlite3
import tempfile
import unittest
from collections import Counter

from sqlpas.checker import check, compare, random_database
from sqlpas.corrections import CORRECTIONS
from sqlpas.course import COURSE, FOR_CHECK, FOR_QUESTION
from sqlpas.engine import run
from sqlpas.errors import SqlError
from sqlpas.mistakes import MISTAKES
from sqlpas.questions import QUESTIONS
from sqlpas.seed import SCHEMA_SQL
from sqlpas.store import Store

EXAM = [q["solution"] for q in QUESTIONS if q["type"] == "sql"] + [
    sql for q in QUESTIONS for sql in q.get("accepted", []) + [q[k] for k in ("demo",) if k in q]]

OTHERS = [
    "SELECT * FROM P2i",
    "SELECT e.* FROM Enseignant e JOIN Departement d ON e.numDept = d.numDept WHERE nomDept='GE'",
    "SELECT nomEns, COUNT(idIntervention) n FROM Enseignant e LEFT JOIN Intervention i "
    "ON e.idEnseignant = i.idEnseignant GROUP BY e.idEnseignant, nomEns ORDER BY n DESC, nomEns",
    "SELECT nomDept, nomP2i FROM Departement NATURAL JOIN Participation NATURAL JOIN P2i",
    "SELECT numP2i, nomP2i, numDept FROM P2i JOIN Participation USING (numP2i) ORDER BY 1, 3 DESC",
    "SELECT nomP2i FROM P2i p WHERE NOT EXISTS (SELECT * FROM Intervention i, Enseignant e "
    "WHERE i.idEnseignant = e.idEnseignant AND i.numP2i = p.numP2i AND e.numDept = 4)",
    "SELECT numP2i FROM P2i EXCEPT SELECT numP2i FROM Participation WHERE numDept = 2",
    "SELECT nomEtud FROM Etudiant UNION SELECT nomEns FROM Enseignant ORDER BY 1 LIMIT 5 OFFSET 2",
    "SELECT numP2i FROM Participation INTERSECT SELECT numP2i FROM Etudiant",
    "SELECT numP2i FROM P2i UNION ALL SELECT numP2i FROM Participation",
    "SELECT nomP2i, nbPlaces FROM P2i WHERE nbPlaces >= (SELECT AVG(nbPlaces) FROM P2i)",
    "SELECT COUNT(*), COUNT(DISTINCT groupe), MIN(nomEtud), MAX(groupe), AVG(groupe) FROM Etudiant",
    "SELECT COUNT(*), SUM(volume) FROM Intervention WHERE anneeInter = 1999",
    "SELECT anneeInter, SUM(volume) FROM Intervention WHERE anneeInter = 1999 GROUP BY anneeInter",
    "SELECT t.g, t.n FROM (SELECT groupe g, COUNT(*) n FROM Etudiant GROUP BY groupe) t WHERE t.n>1",
    "SELECT CASE WHEN nbPlaces > 75 THEN 'grand' ELSE 'petit' END taille, COUNT(*) FROM P2i "
    "GROUP BY taille",
    "SELECT nomEns || ' ' || prenomEns, LENGTH(nomEns), UPPER(nomEns) FROM Enseignant "
    "WHERE nomEns LIKE '_a%' OR NOT (numDept BETWEEN 2 AND 5)",
    "SELECT volume * 2 + 1, volume / 4, volume % 5, -volume FROM Intervention",
    "SELECT nomP2i FROM P2i WHERE numP2i IN (1, 3, NULL) OR nbPlaces NOT IN (60, 72, 75)",
    "SELECT nomP2i FROM P2i WHERE numP2i = '8' OR nbPlaces IS NULL",
    "SELECT nomEns, (SELECT COUNT(*) FROM Intervention i WHERE i.idEnseignant = e.idEnseignant) "
    "FROM Enseignant e",
    "SELECT numP2i, SUM(volume) FROM Intervention GROUP BY numP2i "
    "HAVING SUM(volume) > (SELECT AVG(volume) * 4 FROM Intervention)",
    "SELECT e.nomEns, e2.nomEns FROM Enseignant e FULL JOIN Enseignant e2 ON e.idEnseignant = "
    "e2.idEnseignant + 1",
    "SELECT d.nomDept, e.nomEns FROM Enseignant e RIGHT JOIN Departement d ON d.numDept = e.numDept "
    "AND e.nomEns < 'M'",
    "SELECT 1 + 1, 'a', NULL",
]


def normal(rows):
    return [tuple(round(v, 9) if isinstance(v, float) else v for v in r) for r in rows]


def memory_sqlite(db):
    con = sqlite3.connect(":memory:")
    for statement in SCHEMA_SQL:
        con.execute(statement)
    for table in db.schema:
        marks = ",".join("?" * len(db.schema[table]))
        con.executemany(f"INSERT INTO {table} VALUES ({marks})", db.rows(table))
    return con


class Base(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.db = Store(self.folder.name)

    def rows(self, sql, **options):
        return run(sql, self.db, **options)["rows"]

    def fails(self, sql):
        with self.assertRaises(SqlError) as caught:
            run(sql, self.db)
        return caught.exception.message + " " + (caught.exception.hint or "")


class AgainstSqlite(Base):
    def agree(self, sql, db, con):
        expected = normal(con.execute(sql).fetchall())
        for mode in ("jointure", "cartesien"):
            got = normal(run(sql, db, mode)["relation"].rows)
            self.assertEqual(Counter(got), Counter(expected), f"{mode}: {sql}")
            if "ORDER BY" in sql:
                self.assertEqual(got, expected, f"{mode}: {sql}")

    def test_seed_data(self):
        con = memory_sqlite(self.db)
        for sql in EXAM + OTHERS:
            with self.subTest(sql=sql):
                self.agree(sql, self.db, con)

    def test_random_data(self):
        for seed in range(6):
            db = random_database(seed)
            con = memory_sqlite(db)
            for sql in EXAM + OTHERS:
                with self.subTest(seed=seed, sql=sql):
                    self.agree(sql, db, con)


class Steps(Base):
    def test_each_step_starts_where_the_previous_ended(self):
        for sql in EXAM:
            for mode in ("jointure", "cartesien"):
                steps = [s for s in run(sql, self.db, mode)["steps"] if s["depth"] == 0]
                for before, after in zip(steps, steps[1:]):
                    self.assertEqual(before["output"]["total"], after["inputs"][0]["total"], sql)

    def test_every_source_row_is_sent(self):
        for sql in EXAM + OTHERS:
            for step in run(sql, self.db)["steps"]:
                if step["kind"] in ("group", "aggregate", "distinct", "set"):
                    continue  # many sources, deliberately capped
                for row in step["output"]["rows"]:
                    for number, i in row.get("src", []):
                        self.assertIn(i, [r["i"] for r in step["inputs"][number]["rows"]])

    def test_spans_point_at_the_condition(self):
        sql = "SELECT nomP2i FROM P2i WHERE nbPlaces > 75 AND numP2i = 8"
        steps = run(sql, self.db)["steps"]
        texts = [sql[a:b] for s in steps if s["kind"] == "filter" for a, b in s["spans"]]
        self.assertEqual(texts, ["nbPlaces > 75", "numP2i = 8"])


class Errors(Base):
    def test_messages_help(self):
        cases = {
            "SELECT nomDep FROM Departement": "nomDept",
            "SELECT nomDept FROM Department": "Departement",
            "SELECT numDept FROM Enseignant, Departement": "ambigu",
            "SELECT * FROM Intervention, Intervention": "alias",
            "SELECT SUM(volume) FROM Intervention WHERE SUM(volume) > 3": "HAVING",
            "SELECT volume v FROM Intervention WHERE v > 3": "WHERE s'exécute avant SELECT",
            "SELECT Intervention.volume FROM Intervention i": "i.volume",
            "SELECT nomDept FROM Enseignant": "Departement",
            "SELECT nomP2i FROM P2i WHERE numP2i IN (SELECT * FROM Participation)": "une seule colonne",
            "SELECT nomP2i FROM P2i ORDER BY nomP2i WHERE numP2i = 1": "Ordre des clauses",
            "SELECT nomP2i FROM P2i WHERE nomP2i = 'abc": "guillemet",
            "SELECT nomP2i FROM P2i WHERE numP2i = (SELECT numP2i FROM Participation)": "IN au lieu de =",
            "SELECT FROM P2i": "SELECT *", "": "vide",
        }
        for sql, expected in cases.items():
            with self.subTest(sql=sql):
                self.assertIn(expected, self.fails(sql))

    def test_typographic_quotes_from_the_pdf(self):
        self.assertEqual(self.rows("SELECT numDept FROM Departement WHERE nomDept = ’TC’"), [[4]])


class Persistence(Base):
    def test_changes_survive_and_reset_restores(self):
        run("INSERT INTO Departement VALUES (10, 'TEST')", self.db)
        run("UPDATE P2i SET nbPlaces = nbPlaces + 1 WHERE numP2i = 3", self.db)
        run("DELETE FROM Intervention WHERE anneeInter < 2020", self.db)
        self.db.save_answer("1.1", "SELECT 1", "", "")
        self.db = Store(self.folder.name)  # as if the program were restarted
        self.assertEqual(self.rows("SELECT nomDept FROM Departement WHERE numDept = 10"), [["TEST"]])
        self.assertEqual(self.rows("SELECT nbPlaces FROM P2i WHERE numP2i = 3"), [[76]])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM Intervention"), [[14]])
        self.db.reset()
        self.assertEqual(self.rows("SELECT COUNT(*) FROM Intervention"), [[15]])
        self.assertEqual(self.db.answers()["1.1"]["text"], "SELECT 1")

    def test_keys_are_enforced_and_nothing_changes(self):
        self.assertIn("clé primaire", self.fails("INSERT INTO P2i VALUES (9,'x',1), (2,'x',1)"))
        self.assertIn("clé étrangère", self.fails("INSERT INTO Participation VALUES (99, 1)"))
        self.assertIn("clé étrangère", self.fails("DELETE FROM P2i WHERE numP2i = 2"))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM P2i"), [[5]])


class Checking(Base):
    def test_answers_saved_by_an_older_version_are_kept(self):
        path = f"{self.folder.name}/progression.sqlite"
        with sqlite3.connect(path) as db:
            db.execute("DROP TABLE reponse")
            db.execute("CREATE TABLE reponse(question TEXT PRIMARY KEY, texte TEXT, justification TEXT, "
                       "ancien TEXT NOT NULL DEFAULT '{}', statut TEXT)")
            db.execute("INSERT INTO reponse VALUES ('1.1', 'avant', '', '{\"auto\": [1]}', 'juste')")
        db.close()
        store = Store(self.folder.name)
        store.save_answer("1.2", "après", "", "")
        self.assertEqual(store.answers(), {
            "1.1": {"text": "avant", "justification": "", "status": "juste"},
            "1.2": {"text": "après", "justification": "", "status": ""}})

    def kind(self, question, sql):
        return check(question, sql, self.db)["comparison"]["kind"]

    def test_corrections_have_nothing_to_review(self):
        for q in QUESTIONS:
            if q["type"] != "sql":
                continue
            for sql in [q["solution"]] + q.get("accepted", []):
                result = check(q["id"], sql, self.db)
                self.assertEqual(result["comparison"]["kind"], "same", q["id"])
                self.assertEqual(result["review"], {"chapters": [], "useless": []}, q["id"])

    def test_review_names_the_useful_chapter(self):
        review = lambda sql: check("1.1", sql, self.db)["review"]
        self.assertEqual(review("SELECT nomDept FROM Departement, Participation WHERE numP2i = 8"),
                         {"chapters": ["jointure"], "useless": []})
        useless = review("SELECT DISTINCT nomDept FROM Departement, Participation, P2i "
                         "WHERE Departement.numDept = Participation.numDept "
                         "AND Participation.numP2i = P2i.numP2i AND P2i.numP2i = 8")
        self.assertEqual(useless["chapters"], ["tables", "distinct"])
        self.assertEqual(len(useless["useless"]), 2)

    def test_usual_mistakes_are_caught(self):
        solution = {q["id"]: q["solution"] for q in QUESTIONS if "solution" in q}
        s = solution
        wrong = [
            ("1.1", "SELECT nomDept FROM Departement, Participation WHERE numP2i = 8"),
            ("1.2", s["1.2"].replace("DISTINCT ", "")),
            ("1.2", s["1.2"].replace("DESC", "")),
            ("1.2", s["1.2"].replace('AND prenomEns = "Théo"\n', "")),
            ("1.3", "SELECT DISTINCT nomP2i FROM P2i, Intervention i, Enseignant e, Departement d "
                    "WHERE P2i.numP2i = i.numP2i AND i.idEnseignant = e.idEnseignant "
                    "AND e.numDept = d.numDept AND nomDept <> 'TC'"),
            ("1.4", s["1.4"].replace("> 75", ">= 75")),
            ("1.4", s["1.4"].replace("SELECT nomEtud", "SELECT DISTINCT nomEtud")),
            ("1.5", s["1.5"].replace("AND i1.anneeInter = i2.anneeInter\n", "")),
            ("1.5", s["1.5"].replace("DISTINCT ", "")),
            ("1.6", s["1.6"].replace("DISTINCT ", "")),
            ("1.6", s["1.6"].replace("< 2025", "<= 2025")),
            ("1.6", s["1.6"].replace(">= 2020", "> 2020")),
            ("1.7", s["1.7"].replace("DISTINCT ", "")),
            ("1.7", s["1.7"].replace("'%math%'", "'math%'")),
        ]
        for question, sql in wrong:
            with self.subTest(question=question, sql=sql):
                self.assertNotEqual(sql, s[question], "the replacement did nothing")
                result = check(question, sql, self.db)
                self.assertNotEqual(result["comparison"]["kind"], "same")
                # Visible on the data the student sees, not only on hidden data.
                self.assertIsNone(result["comparison"].get("counterexample"))

    def test_forgetting_any_condition_is_visible(self):
        for q in QUESTIONS:
            if q["type"] != "sql":
                continue
            lines = q["solution"].split("\n")
            for i, line in enumerate(lines):
                if not line.strip().startswith("AND") or "IN (" in line:
                    continue
                sql = "\n".join(lines[:i] + lines[i + 1:])
                sql += ")" * (sql.count("(") - sql.count(")"))
                with self.subTest(question=q["id"], dropped=line):
                    found = check(q["id"], sql, self.db)["comparison"]
                    self.assertNotEqual(found["kind"], "same")
                    self.assertIsNone(found.get("counterexample"))

    def test_other_correct_answers_are_accepted(self):
        right = [
            ("1.1", "select nomDept from Departement join Participation using (numDept) where numP2i=8"),
            ("1.3", "SELECT nomP2i FROM P2i p WHERE NOT EXISTS (SELECT * FROM Intervention i, "
                    "Enseignant e, Departement d WHERE i.idEnseignant = e.idEnseignant AND "
                    "e.numDept = d.numDept AND d.nomDept = 'TC' AND i.numP2i = p.numP2i)"),
            ("1.4", "SELECT prenomEtud, nomEtud, numP2i FROM Etudiant WHERE groupe IN (86,87,88) AND "
                    "anneeAffectation = 2025 AND numP2i IN (SELECT numP2i FROM P2i WHERE nbPlaces>75)"),
            ("1.6", "SELECT idEnseignant, nomModule, SUM(volume) FROM Intervention WHERE anneeInter "
                    "BETWEEN 2020 AND 2024 GROUP BY nomModule, idEnseignant "
                    "HAVING COUNT(DISTINCT numP2i) >= 2"),
        ]
        for question, sql in right:
            with self.subTest(sql=sql):
                self.assertEqual(self.kind(question, sql), "same")

    def test_lucky_query_is_caught_on_other_data(self):
        result = check("1.1", "SELECT nomDept FROM Departement WHERE numDept IN (2, 3, 4)", self.db)
        self.assertIsNotNone(result["comparison"]["counterexample"])

    def test_compare_finds_the_first_difference(self):
        result = compare("SELECT nomP2i FROM P2i WHERE nbPlaces >= 75",
                         "SELECT nomP2i FROM P2i WHERE nbPlaces > 75", self.db)
        self.assertEqual([p["phase"] for p in result["phases"] if p["first_difference"]], ["WHERE"])
        self.assertEqual(result["result"]["extra"], [["Énergie"]])


class Mistakes(Base):
    def test_every_question_has_examples(self):
        for q in QUESTIONS:
            if q["type"] != "libre":
                self.assertGreaterEqual(len(MISTAKES[q["id"]]), 2, q["id"])

    def test_sql_examples_are_wrong_and_highlighted(self):
        for q in QUESTIONS:
            if q["type"] != "sql":
                continue
            for example in MISTAKES[q["id"]]:
                with self.subTest(question=q["id"], title=example["title"]):
                    try:
                        result = check(q["id"], example["text"], self.db)
                    except SqlError:
                        continue  # refused by the interpreter: wrong as well
                    self.assertTrue(result["review"]["chapters"] or result["comparison"]["kind"] != "same")
                    self.assertIsNone(result["comparison"].get("counterexample"))
                    marks = compare(example["text"], q["solution"], self.db)["marks"]
                    self.assertTrue(marks["a"] or marks["b"])

    def test_python_examples_really_fail(self):
        def load(code):
            names = {}
            exec(code, names)
            return next(v for k, v in names.items() if callable(v))

        def total(code):
            f = load(code)
            data = {2: {1: 15, 4: 20}, 5: {4: 30}}
            return f(data, 2) == 35 and f(data, 3) == 0

        def update(code):
            data = {2: {1: 15, 4: 20}, 5: {4: 30}}
            load(code)([[12345, 2, 5, 4], [99999, 8, 2, 1], [56789, 2, 5, 4], [99999, 2, 2, 3],
                        [10007, 8, 7, 4]], data)
            return data == {2: {1: 23, 4: 20, 3: 2}, 5: {4: 34}, 7: {4: 8}}

        def works(test, code):
            try:
                return test(code)
            except KeyError:
                return False

        solution = {q["id"]: q.get("solution") for q in QUESTIONS}
        for question, test in (("3.1", total), ("3.3", update)):
            self.assertTrue(works(test, solution[question]))
            for example in MISTAKES[question]:
                self.assertFalse(works(test, unmark(example["text"])), example["title"])

    def test_harmless_differences_are_not_highlighted(self):
        marks = compare(
            "select nomDept from Participation, Departement where numP2i = 8 and "
            "Participation.numDept = Departement.numDept",
            "SELECT nomDept FROM Departement JOIN Participation ON Departement.numDept = "
            "Participation.numDept WHERE numP2i = 8", self.db)["marks"]
        self.assertEqual(marks, {"a": [], "b": []})

    def test_highlight_is_on_the_changed_words(self):
        a = "SELECT nomP2i FROM P2i WHERE nbPlaces >= 75"
        b = "SELECT DISTINCT nomP2i FROM P2i WHERE nbPlaces > 75"
        marks = compare(a, b, self.db)["marks"]
        self.assertEqual([a[s:e] for s, e in marks["a"]], [">="])
        self.assertEqual([b[s:e] for s, e in marks["b"]], ["DISTINCT", ">"])

    def test_rows_found_on_one_side_only(self):
        phases = compare("SELECT nomP2i FROM P2i WHERE nbPlaces >= 75",
                         "SELECT nomP2i FROM P2i WHERE nbPlaces > 75", self.db)["phases"]
        where = next(p for p in phases if p["phase"] == "WHERE")
        self.assertEqual((where["only_a"], where["only_b"]), ([1], []))


    def test_mistakes_are_recognised_in_an_answer(self):
        cases = [
            ("1.1", "SELECT nomDept FROM Participation p, Departement d WHERE p.numP2i = 8", ["Jointure oubliée"]),
            ("1.1", "SELECT DISTINCT nomDept FROM Departement JOIN Participation ON "
                    "Participation.numDept = Departement.numDept WHERE numP2i = 8", ["DISTINCT inutile"]),
            ("1.3", "SELECT nomP2i FROM P2i", []),
            ("1.1", "SELECT nomDept FROM Departement, Participation "
                    "WHERE Departement.numDept = Participation.numDept AND numP2i = 8", []),
        ]
        for question, sql, titles in cases:
            found = check(question, sql, self.db)["recognised"]
            self.assertEqual([MISTAKES[question][i]["title"] for i in found], titles, sql)

    def test_every_example_recognises_itself(self):
        for q in QUESTIONS:
            for i, example in enumerate(MISTAKES.get(q["id"], []) if q["type"] == "sql" else []):
                try:
                    found = check(q["id"], example["text"], self.db)["recognised"]
                except SqlError:
                    continue
                self.assertEqual(found, [i], (q["id"], example["title"]))


class Course(Base):
    chapters = [c for part in COURSE for c in part["chapters"]]

    def outcome(self, sql):
        try:
            result = run(sql, self.db, trace=False)
        except SqlError:
            return "refused"
        rows = [tuple(r) for r in result["relation"].rows]
        return rows if result["tree"].order_by else Counter(rows)

    def test_sql_examples(self):
        for c in self.chapters:
            if c["kind"] != "sql":
                continue
            self.assertTrue(self.outcome(c["example"]["code"]), c["id"])
            for m in c["mistakes"]:
                with self.subTest(chapter=c["id"], title=m["title"]):
                    wrong, right = self.outcome(unmark(m["wrong"])), self.outcome(unmark(m["right"]))
                    self.assertNotEqual(right, "refused")
                    self.assertTrue(right)
                    (self.assertEqual if m["same"] else self.assertNotEqual)(wrong, right)

    def test_python_examples(self):
        def outcome(code):
            names = {}
            try:
                exec(unmark(code), names)
            except KeyError:
                return "KeyError"
            return names["resultat"]

        for c in self.chapters:
            if c["kind"] == "python":
                self.assertEqual(outcome(c["example"]["code"]), {"sql": 2, "python": 1})
                for m in c["mistakes"]:
                    self.assertNotEqual(outcome(m["wrong"]), outcome(m["right"]), m["title"])

    def test_links_lead_to_a_chapter(self):
        known = {c["id"] for c in self.chapters}
        self.assertEqual(len(known), len(self.chapters))
        self.assertEqual(set(FOR_QUESTION), {q["id"] for q in QUESTIONS})
        self.assertLessEqual({c for ids in FOR_QUESTION.values() for c in ids}, known)
        self.assertLessEqual(set(FOR_CHECK.values()), known)
        self.assertEqual({c for q in QUESTIONS for c in q.get("checks", []) + q.get("avoid", [])},
                         set(FOR_CHECK))

    def test_every_correction_is_explained(self):
        for q in QUESTIONS:
            if q["type"] == "libre":
                continue
            explained = CORRECTIONS[q["id"]]
            self.assertEqual("\n".join(p["text"] for p in explained["parts"]), q["solution"])
            if q["type"] != "sql":
                continue
            for variant in explained["variants"]:
                result = check(q["id"], variant["text"], self.db)
                self.assertEqual(result["comparison"]["kind"], "same", q["id"])

    def test_python_variants_are_right(self):
        data = {2: {1: 15, 4: 20}, 5: {4: 30}}
        names = {}
        exec(CORRECTIONS["3.1"]["variants"][0]["text"], names)
        total = names["total_tous_p2i_pour_departement"]
        self.assertEqual((total(data, 2), total(data, 3)), (35, 0))
        exec(CORRECTIONS["3.3"]["variants"][0]["text"], names)
        names["mise_a_jour"]([[12345, 2, 5, 4], [99999, 8, 2, 1], [56789, 2, 5, 4], [99999, 2, 2, 3],
                              [10007, 8, 7, 4]], data)
        self.assertEqual(data, {2: {1: 23, 4: 20, 3: 2}, 5: {4: 34}, 7: {4: 8}})


def unmark(text):
    """Removes [[ ]] markers, which may touch the brackets of the code itself."""
    out, depth, i = [], 0, 0
    while i < len(text):
        if text.startswith("[[", i):
            depth, i = depth + 1, i + 2
        elif depth and text.startswith("]]", i) and not text.startswith("]]]", i):
            depth, i = depth - 1, i + 2
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


if __name__ == "__main__":
    unittest.main()
