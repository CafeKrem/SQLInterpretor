"""A time limit for one request. Without start(), as in local use, there is none."""

import threading
import time


class TooSlow(Exception):
    """Not an SqlError: the checker must never take it for a wrong answer."""


class _State(threading.local):
    deadline = None


_state = _State()


def start(seconds):
    _state.deadline = time.monotonic() + seconds


def stop():
    _state.deadline = None


def tick():
    """Called from the engine's loops."""
    if _state.deadline is not None and time.monotonic() > _state.deadline:
        raise TooSlow
