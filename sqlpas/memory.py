"""A read-only database held in memory, with the same interface as the real one."""


class MemoryDb:
    def __init__(self, schema, rows):
        self.schema = schema
        self._rows = rows

    def rows(self, table):
        return self._rows[table]
