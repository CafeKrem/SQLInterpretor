"""The public version of the site: a WSGI application, for PythonAnywhere for example.

Each visitor gets a random identifier in a cookie and a private folder for tables and answers:

- data/modele            the original tables, for visitors who have not written anything yet
- data/visiteurs/<id>    created the first time a visitor runs a free query or saves an answer
"""

import os
import re
import secrets
import shutil
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from pathlib import Path

from . import budget
from .server import error_reply, respond
from .store import Store

COOKIE = "sqlpas"
TOKEN = re.compile(r"[0-9a-f]{32}")
YEAR = 365 * 24 * 3600
MAX_BODY = 64 * 1024       # bytes in one request
MAX_PAGES = 256            # per SQLite file, 4 kB each
WRITES = ("/api/run", "/api/answer", "/api/reset")


class Visitors:
    def __init__(self, folder, most):
        self.folder, self.most = Path(folder) / "visiteurs", most
        self.folder.mkdir(parents=True, exist_ok=True)
        self.model = Store(Path(folder) / "modele")
        self.model.reset()  # in case seed.py has changed since the last start

    def store(self, token, writing):
        """The visitor's own store, or the read-only model while they have none."""
        folder = self.folder / token if token else None
        if folder and folder.is_dir():
            os.utime(folder)  # the date tells which visitors are still active
        elif not writing:
            return self.model
        else:
            self.make_room()
        return Store(folder, MAX_PAGES)

    def make_room(self):
        """The disk is small: the visitors who have been away longest make way for new ones."""
        folders = sorted((f for f in self.folder.iterdir() if TOKEN.fullmatch(f.name)),
                         key=lambda f: f.stat().st_mtime)
        for old in folders[:max(0, len(folders) - self.most + 1)]:
            shutil.rmtree(old, ignore_errors=True)


def read_token(environ):
    try:
        cookie = SimpleCookie(environ.get("HTTP_COOKIE", "")).get(COOKIE)
    except CookieError:
        return None
    return cookie.value if cookie and TOKEN.fullmatch(cookie.value) else None


def make_application(folder=None, seconds=10, most_visitors=2000):
    visitors = Visitors(folder or Path(__file__).resolve().parent.parent / "data", most_visitors)

    def answer(environ, method, path, token):
        if method not in ("GET", "HEAD", "POST"):
            return error_reply("Méthode non autorisée.", 405)
        body = b""
        if method == "POST":
            try:
                length = int(environ.get("CONTENT_LENGTH") or 0)
            except ValueError:
                length = -1
            if length < 0:
                return error_reply("Demande invalide.", 400)
            if length > MAX_BODY:
                return error_reply("Texte trop long.", 413)
            body = environ["wsgi.input"].read(length)
            if path in WRITES and not token:
                return error_reply("Ce site a besoin d'un cookie pour garder vos réponses. "
                                   "Autorisez les cookies, puis rechargez la page.", 403)
        writing = method == "POST" and path in WRITES
        store = visitors.store(token, writing) if path.startswith("/api/") else None
        budget.start(seconds)
        try:
            return respond("GET" if method == "HEAD" else method, path,
                           environ.get("CONTENT_TYPE", ""), body, store)
        finally:
            budget.stop()

    def application(environ, start_response):
        method, path = environ["REQUEST_METHOD"], environ.get("PATH_INFO") or "/"
        token = read_token(environ)
        status, kind, body = answer(environ, method, path, token)
        headers = [("Content-Type", kind), ("Content-Length", str(len(body))),
                   ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff")]
        # Only pages set the cookie: the requests they send afterwards all carry the same one.
        if method == "GET" and status == 200 and kind.startswith("text/html"):
            secure = "; Secure" if environ.get("wsgi.url_scheme") == "https" else ""
            headers.append(("Set-Cookie", f"{COOKIE}={token or secrets.token_hex(16)}; Path=/; "
                                          f"Max-Age={YEAR}; HttpOnly; SameSite=Lax{secure}"))
        start_response(f"{status} {HTTPStatus(status).phrase}", headers)
        return [b"" if method == "HEAD" else body]

    return application
