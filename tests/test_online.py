import io
import itertools
import json
import os
import re
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path
from wsgiref.validate import validator

from sqlpas import budget
from sqlpas.engine import run
from sqlpas.errors import SqlError
from sqlpas.online import make_application
from sqlpas.questions import QUESTIONS
from sqlpas.store import Store
from sqlpas.values import like


class Browser:
    """Sends requests to the application and keeps its cookie, as a browser does."""

    def __init__(self, application):
        self.application, self.cookie = validator(application), None

    def send(self, method, path, data=None, kind="application/json", raw=None):
        body = raw if raw is not None else b"" if data is None else json.dumps(data).encode()
        environ = {"REQUEST_METHOD": method, "PATH_INFO": path, "SCRIPT_NAME": "", "QUERY_STRING": "",
                   "SERVER_NAME": "x.pythonanywhere.com", "SERVER_PORT": "443",
                   "HTTP_HOST": "x.pythonanywhere.com", "CONTENT_LENGTH": str(len(body)),
                   "wsgi.version": (1, 0), "wsgi.url_scheme": "https", "wsgi.input": io.BytesIO(body),
                   "wsgi.errors": io.StringIO(), "wsgi.multithread": False,
                   "wsgi.multiprocess": False, "wsgi.run_once": False}
        if method == "POST":
            environ["CONTENT_TYPE"] = kind
        if self.cookie:
            environ["HTTP_COOKIE"] = self.cookie
        seen = {}

        def start_response(status, headers, exc_info=None):
            seen.update(status=int(status.split()[0]), headers=dict(headers))
            return lambda data: None

        answer = self.application(environ, start_response)
        content = b"".join(answer)
        answer.close()
        if "Set-Cookie" in seen["headers"]:
            self.cookie = seen["headers"]["Set-Cookie"].split(";")[0]
        self.status, self.headers = seen["status"], seen["headers"]
        return json.loads(content) if self.headers["Content-Type"] == "application/json" else content

    def open(self):
        self.send("GET", "/")
        return self

    def sql(self, sql):
        return self.send("POST", "/api/run", {"sql": sql})


class Online(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.app = make_application(self.folder, most_visitors=3)

    def visitors(self):
        return sorted(f.name for f in (self.folder / "visiteurs").iterdir())

    def test_pages_and_files(self):
        browser = Browser(self.app)
        for path, kind in (("/", "text/html"), ("/compare.html", "text/html"),
                           ("/common.js", "text/javascript"), ("/schema-ea.png", "image/png")):
            browser.send("GET", path)
            self.assertEqual(browser.status, 200)
            self.assertTrue(browser.headers["Content-Type"].startswith(kind))
        for path in ("/nothing", "/../README.md", "/../data/modele/p2i.sqlite", "/a\0b"):
            browser.send("GET", path)
            self.assertEqual(browser.status, 404, path)
        self.assertEqual(browser.send("HEAD", "/"), b"")

    def test_visitors_do_not_share_anything(self):
        a, b = Browser(self.app).open(), Browser(self.app).open()
        self.assertNotEqual(a.cookie, b.cookie)
        a.sql("DELETE FROM Intervention")
        a.send("POST", "/api/answer", {"question": "1.1", "text": "réponse de A"})
        self.assertEqual(a.sql("SELECT * FROM Intervention")["total"], 0)
        for other in (b, Browser(self.app).open()):
            self.assertGreater(other.sql("SELECT * FROM Intervention")["total"], 0)
            self.assertEqual(other.send("GET", "/api/questions")["answers"], {})
        self.assertEqual(a.send("GET", "/api/questions")["answers"]["1.1"]["text"], "réponse de A")
        a.send("POST", "/api/reset", {})
        self.assertGreater(a.sql("SELECT * FROM Intervention")["total"], 0)
        # Everything is still there after the site restarts.
        a.application = validator(make_application(self.folder, most_visitors=3))
        self.assertEqual(a.send("GET", "/api/questions")["answers"]["1.1"]["text"], "réponse de A")

    def test_cookie(self):
        browser = Browser(self.app).open()
        for part in ("HttpOnly", "Secure", "SameSite=Lax"):
            self.assertIn(part, browser.headers["Set-Cookie"])
        first = browser.cookie
        browser.open()
        self.assertEqual(browser.cookie, first)
        for bad in (None, "sqlpas=../../modele", "sqlpas=" + "g" * 32, "sqlpas=" + "a" * 33, "\"=;;"):
            browser.cookie = bad
            self.assertIn("cookie", browser.sql("DELETE FROM Intervention")["error"]["message"])
            self.assertEqual(browser.status, 403)
        self.assertEqual(self.visitors(), [])

    def test_reading_creates_no_folder(self):
        browser = Browser(self.app).open()
        browser.send("GET", "/api/questions")
        self.assertEqual(len(browser.send("GET", "/api/tables")), 6)
        question = next(q for q in QUESTIONS if q["type"] == "sql")
        result = browser.send("POST", "/api/check", {"question": question["id"], "sql": question["solution"]})
        self.assertEqual(result["comparison"]["kind"], "same")
        self.assertIn("error", browser.send("POST", "/api/check", {
            "question": question["id"], "sql": "DELETE FROM Intervention"}))
        self.assertEqual(self.visitors(), [])

    def test_longest_absent_visitor_makes_way(self):
        people = [Browser(self.app).open() for _ in range(4)]
        names = [p.cookie.split("=")[1] for p in people]
        for age, (person, name) in enumerate(zip(people[:3], names)):
            person.sql("SELECT 1")
            date = time.time() - 1000 + age
            os.utime(self.folder / "visiteurs" / name, (date, date))
        people[0].send("GET", "/api/tables")  # the first one comes back
        people[3].sql("SELECT 1")
        self.assertEqual(self.visitors(), sorted([names[0], names[2], names[3]]))

    def test_bad_requests(self):
        browser = Browser(self.app).open()
        for expected, options in ((415, {"data": {}, "kind": "text/plain"}), (400, {"raw": b"{"}),
                                  (400, {"data": {}}), (413, {"raw": b" " * 70_000})):
            with self.subTest(expected), unittest.mock.patch("traceback.print_exc"):
                self.assertIn("error", browser.send("POST", "/api/run", **options))
                self.assertEqual(browser.status, expected)
        browser.send("DELETE", "/")
        self.assertEqual(browser.status, 405)

    def test_slow_queries_are_stopped(self):
        browser = Browser(make_application(self.folder, seconds=0.3)).open()
        tables = ", ".join(f"Intervention i{n}" for n in range(4))
        slow = (f"SELECT COUNT(*) FROM Intervention a WHERE EXISTS (SELECT 1 FROM {tables} "
                "WHERE i0.numP2i + i1.numP2i + i2.numP2i + i3.numP2i = a.numP2i - 1000)")
        for path, data in (("/api/run", {"sql": slow}), ("/api/compare", {"a": slow, "b": slow}),
                           ("/api/check", {"question": "1.1", "sql": slow})):
            begin = time.monotonic()
            self.assertIn("trop de temps", browser.send("POST", path, data)["error"]["message"])
            self.assertLess(time.monotonic() - begin, 3)
        self.assertEqual(browser.sql("SELECT 1")["total"], 1)  # the next query has its own time
        budget.tick()  # and nothing is left once the request is over


class Limits(unittest.TestCase):
    def test_like_agrees_with_a_single_regex(self):
        texts = ["".join(t) for n in range(5) for t in itertools.product("aB\n", repeat=n)]
        patterns = ["".join(p) for n in range(5) for p in itertools.product("ab%_", repeat=n)]
        for pattern in patterns:
            whole = re.compile("".join({"%": ".*", "_": "."}.get(c, c) for c in pattern),
                               re.IGNORECASE | re.ASCII | re.DOTALL)
            for text in texts:
                self.assertEqual(like(text, pattern), bool(whole.fullmatch(text)), (text, pattern))

    def test_nothing_can_hang_or_fill_the_disk(self):
        begin = time.monotonic()
        self.assertFalse(like("a" * 5000, "%a" * 30 + "%b"))
        with tempfile.TemporaryDirectory() as folder:
            db = Store(folder, 30)
            self.assertEqual(run("SELECT ROUND(1.5, 999999999)", db)["rows"], [[1.5]])
            with self.assertRaisesRegex(SqlError, "trop longue"):
                run("SELECT 1" + " " * 5000, db)
            with self.assertRaisesRegex(SqlError, "Texte trop long"):
                for _ in range(40):
                    run("UPDATE Departement SET nomDept = nomDept || nomDept WHERE numDept = 1", db)
            with self.assertRaisesRegex(SqlError, "trop grandes"):
                for n in range(100, 200):
                    run(f"INSERT INTO Departement VALUES ({n}, '{'x' * 4000}')", db)
            self.assertLess(sum(f.stat().st_size for f in Path(folder).iterdir()), 60 * 4096)
            self.assertGreater(len(db.rows("Departement")), 0)
        self.assertLess(time.monotonic() - begin, 5)


if __name__ == "__main__":
    unittest.main()
