"""The JSON API and the static files of web/, and the local web server."""

import json
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .budget import TooSlow
from .checker import check, compare, public
from .corrections import CORRECTIONS
from .course import COURSE, FOR_QUESTION
from .engine import run
from .errors import SqlError
from .mistakes import MISTAKES
from .questions import BY_ID, INTRO, QUESTIONS

WEB = Path(__file__).resolve().parent.parent / "web"
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".png": "image/png", ".svg": "image/svg+xml"}
MODES = ("jointure", "cartesien")


def respond(method, path, content_type, body, store):
    """Answers one request, whatever the server. Returns (status, content type, bytes)."""
    if method == "GET":
        if path == "/api/questions":
            return json_reply({"intro": INTRO, "questions": QUESTIONS,
                               "mistakes": MISTAKES, "corrections": CORRECTIONS,
                               "course": {"parts": COURSE, "questions": FOR_QUESTION},
                               "answers": store.answers()})
        if path == "/api/tables":
            return json_reply(store.describe())
        return static_file(path)
    # Requiring JSON stops other websites from posting here through the browser.
    if content_type.split(";")[0] != "application/json":
        return error_reply("JSON attendu.", 415)
    action = ACTIONS.get(path)
    if not action:
        return error_reply("Action inconnue.", 404)
    try:
        return json_reply(action(store, json.loads(body)))
    except SqlError as error:
        return json_reply({"error": error.to_json()})
    except TooSlow:
        return error_reply("Cette requête prend trop de temps : elle a été arrêtée. "
                           "Il manque peut-être une condition de jointure.")
    except RecursionError:
        return error_reply("Requête trop imbriquée.")
    except (KeyError, TypeError, ValueError) as error:
        traceback.print_exc()
        return error_reply(f"Demande invalide : {error}", 400)
    except Exception as error:  # keep the window usable whatever happens
        traceback.print_exc()
        return error_reply(f"Erreur interne de l'interpréteur : {error}", 500)


def json_reply(data, status=200):
    return status, "application/json", json.dumps(data, ensure_ascii=False).encode()


def error_reply(message, status=200):
    return json_reply({"error": {"message": message}}, status)


def static_file(path):
    try:
        file = (WEB / (path.lstrip("/") or "index.html")).resolve()
        found = WEB in file.parents and file.is_file()
    except (ValueError, OSError):  # a path no file can have
        found = False
    if not found:
        return 404, "text/plain; charset=utf-8", b"Page introuvable"
    return 200, TYPES.get(file.suffix, "application/octet-stream"), file.read_bytes()


def make_server(store, port):
    """The local server, for one person. See online.py for the public version."""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.handle_request(b"")

        def do_POST(self):
            self.handle_request(self.rfile.read(int(self.headers.get("Content-Length", 0))))

        def handle_request(self, body):
            host = self.headers.get("Host", "").rsplit(":", 1)[0]
            if host not in ("localhost", "127.0.0.1"):
                return self.send(403, "text/plain", b"Acces local uniquement")
            self.send(*respond(self.command, self.path.split("?")[0],
                               self.headers.get("Content-Type", ""), body, store))

        def send(self, status, content_type, body):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def mode_of(body):
    return body.get("mode") if body.get("mode") in MODES else "cartesien"


def do_run(store, body):
    return public(run(str(body["sql"]), store, mode_of(body)))


def do_check(store, body):
    if BY_ID[body["question"]]["type"] != "sql":
        raise ValueError("cette question n'attend pas de SQL")
    return check(body["question"], str(body["sql"]), store, mode_of(body))


def do_compare(store, body):
    return compare(str(body["a"]), str(body["b"]), store, mode_of(body))


def do_answer(store, body):
    if body["question"] not in BY_ID:
        raise ValueError("question inconnue")
    store.save_answer(body["question"], str(body.get("text", "")),
                      str(body.get("justification", "")), str(body.get("status", "")))
    return {"ok": True}


def do_reset(store, body):
    store.reset()
    return {"ok": True}


ACTIONS = {"/api/run": do_run, "/api/check": do_check, "/api/compare": do_compare,
           "/api/answer": do_answer, "/api/reset": do_reset}
