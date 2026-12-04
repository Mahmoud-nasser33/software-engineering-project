"""Shared behaviour for every model class.

Each model maps to one table in db/schema.sql. A model object is built from a
database row, so its attributes have the same names as the table's columns.
"""
from db import get_db


class Model:
    TABLE = ""      # table name, set by each subclass
    ID = ""         # primary key column, set by each subclass

    def __init__(self, **fields):
        for name, value in fields.items():
            setattr(self, name, value)

    @classmethod
    def from_row(cls, row):
        return cls(**dict(row)) if row is not None else None

    @classmethod
    def get(cls, record_id):
        """Return the object with this id, or None."""
        row = get_db().execute(
            f"SELECT * FROM {cls.TABLE} WHERE {cls.ID} = ?", (record_id,)
        ).fetchone()
        return cls.from_row(row)

    @property
    def id(self):
        return getattr(self, self.ID)

    def __repr__(self):
        return f"<{type(self).__name__} {self.id}>"
