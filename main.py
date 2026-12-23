#!/usr/bin/env python3
"""Starts SQL pas à pas and opens it in the browser.  Usage: python3 main.py [--port N]"""

import argparse
import threading
import webbrowser
from pathlib import Path

from sqlpas.server import make_server
from sqlpas.store import Store


def main():
    parser = argparse.ArgumentParser(description="SQL pas à pas")
    parser.add_argument("--port", type=int, default=8321)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--data", default=Path(__file__).resolve().parent / "data",
                        help="folder of the persistent database")
    options = parser.parse_args()
    try:
        server = make_server(Store(options.data), options.port)
    except OSError as error:
        raise SystemExit(f"Port {options.port} indisponible ({error.strerror}). "
                         "Essayez : python3 main.py --port 8322")
    url = f"http://localhost:{options.port}/"
    print(f"SQL pas à pas : {url}\nCtrl+C pour arrêter.")
    if not options.no_browser:
        threading.Timer(0.5, webbrowser.open, [url]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêté. Vos données sont conservées dans", options.data)


if __name__ == "__main__":
    main()
