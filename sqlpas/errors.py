"""The one exception type shown to students."""


class SqlError(Exception):
    """An error in the student's query, with a position and an optional hint."""

    def __init__(self, message, span=None, hint=None):
        super().__init__(message)
        self.message = message
        self.span = span
        self.hint = hint

    def to_json(self):
        return {"message": self.message, "span": self.span, "hint": self.hint}
