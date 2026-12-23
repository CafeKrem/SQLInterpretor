"""Persistent storage. Two SQLite files, so resetting the data keeps the answers:

- data/p2i.sqlite          the tables of the exam subject
- data/progression.sqlite  the student's answers

SQLite only stores rows and enforces the keys; queries are run by our own engine.
"""

import sqlite3
from pathlib import Path

from .errors import SqlError
from .seed import ROWS, SCHEMA_SQL


class Store:
    def __init__(self, folder, max_pages=None):
        self.max_pages = max_pages  # limits the size of each file, for the public site
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder / "p2i.sqlite"
        self.progress_path = self.folder / "progression.sqlite"
        with self._connect() as db:
            empty = not db.execute("SELECT 1 FROM sqlite_master WHERE type='table'").fetchone()
        if empty:
            self.reset()
        with self._progress() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS reponse(
                question TEXT PRIMARY KEY, texte TEXT NOT NULL DEFAULT '',
                justification TEXT NOT NULL DEFAULT '',
                statut TEXT NOT NULL DEFAULT '')""")
        self.schema = self._read_schema()

    def _open(self, path):
        # check_same_thread is left on: each call opens its own connection.
        db = sqlite3.connect(path, factory=ClosingConnection)
        db.execute("PRAGMA foreign_keys = ON")
        if self.max_pages:
            db.execute(f"PRAGMA max_page_count = {int(self.max_pages)}")
        return db

    def _connect(self):
        return self._open(self.path)

    def _progress(self):
        return self._open(self.progress_path)

    def _read_schema(self):
        with self._connect() as db:
            return {t: [r[1] for r in db.execute(f'PRAGMA table_info("{t}")')] for t in ROWS}

    def reset(self):
        """Puts the original rows back. Answers are kept."""
        with self._connect() as db:
            db.execute("PRAGMA foreign_keys = OFF")
            for table in ROWS:
                db.execute(f'DROP TABLE IF EXISTS "{table}"')
            for statement in SCHEMA_SQL:
                db.execute(statement)
            for table, rows in ROWS.items():
                marks = ",".join("?" * len(rows[0]))
                db.executemany(f'INSERT INTO "{table}" VALUES ({marks})', rows)

    # ---- used by the engine ------------------------------------------------
    def rows(self, table):
        return [row for _, row in self.rows_with_ids(table)]

    def rows_with_ids(self, table):
        with self._connect() as db:
            return [(r[0], tuple(r[1:]))
                    for r in db.execute(f'SELECT rowid, * FROM "{table}" ORDER BY rowid')]

    def insert(self, table, rows):
        marks = ",".join("?" * len(self.schema[table]))
        self._change(f'INSERT INTO "{table}" VALUES ({marks})', rows)

    def update(self, table, ids, rows):
        sets = ", ".join(f'"{c}" = ?' for c in self.schema[table])
        self._change(f'UPDATE "{table}" SET {sets} WHERE rowid = ?',
                     [row + (i,) for i, row in zip(ids, rows)])

    def delete(self, table, ids):
        self._change(f'DELETE FROM "{table}" WHERE rowid = ?', [(i,) for i in ids])

    def _change(self, sql, parameters):
        """All or nothing: one refused row cancels the whole statement."""
        try:
            with self._connect() as db:
                db.execute("PRAGMA defer_foreign_keys = ON")
                db.executemany(sql, parameters)
        except sqlite3.IntegrityError as error:
            raise self._translate(str(error)) from error
        except sqlite3.OperationalError as error:
            if "full" not in str(error):
                raise
            raise SqlError("Refusé : les tables deviendraient trop grandes.", None,
                           "Rien n'a été changé.") from error

    @staticmethod
    def _translate(message):
        kind, _, detail = message.partition(" constraint failed")
        detail = detail.strip(": ")
        if kind == "FOREIGN KEY":
            return SqlError(
                "Refusé : une clé étrangère ne désignerait plus aucune ligne.", None,
                "Soit la valeur ajoutée n'existe pas dans la table référencée, soit d'autres "
                "tables utilisent encore la ligne que vous modifiez. Rien n'a été changé.")
        if kind == "UNIQUE":
            return SqlError(f"Refusé : cette clé primaire existe déjà ({detail}).", None,
                            "Deux lignes ne peuvent pas avoir le même identifiant. "
                            "Rien n'a été changé.")
        if kind == "NOT NULL":
            return SqlError(f"Refusé : {detail} ne peut pas être vide.", None,
                            "Rien n'a été changé.")
        return SqlError(f"Refusé par la base : {message}. Rien n'a été changé.")

    # ---- used by the interface ---------------------------------------------
    def describe(self):
        tables = []
        with self._connect() as db:
            for table in self.schema:
                info = db.execute(f'PRAGMA table_info("{table}")').fetchall()
                links = {r[3]: r[2] for r in db.execute(f'PRAGMA foreign_key_list("{table}")')}
                tables.append({
                    "name": table,
                    "columns": [{"name": r[1], "type": r[2].lower(), "key": bool(r[5]),
                                 "ref": links.get(r[1])} for r in info],
                    "rows": [list(r) for r in db.execute(f'SELECT * FROM "{table}" ORDER BY rowid')],
                })
        return tables

    def answers(self):
        with self._progress() as db:
            return {r[0]: {"text": r[1], "justification": r[2], "status": r[3]}
                    for r in db.execute(
                        "SELECT question, texte, justification, statut FROM reponse")}

    def save_answer(self, question, text, justification, status):
        with self._progress() as db:
            db.execute("INSERT OR REPLACE INTO reponse(question, texte, justification, statut) VALUES (?,?,?,?)",
                       (question, text, justification, status))


class ClosingConnection(sqlite3.Connection):
    """`with` commits or rolls back (as usual) and then also closes the file."""

    def __exit__(self, *details):
        try:
            return super().__exit__(*details)
        finally:
            self.close()
