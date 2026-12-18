"""Shared behaviour for every model class.

Each model maps to one table in db/schema.sql. A model object is built from a
database row, so its attributes have the same names as the table's columns.

Models hold the business rules; they do not run SQL themselves (Bonus 1C).
A model with its own repository names it in REPOSITORY; every other model gets
a generic repository with get / find / insert / update / delete from
BaseRepository.for_model().
"""
from repositories.base import BaseRepository


class Model:
    TABLE = ""          # table name, set by each subclass
    ID = ""             # primary key column, set by each subclass
    REPOSITORY = None   # the model's repository class, if it has one

    def __init__(self, **fields):
        for name, value in fields.items():
            setattr(self, name, value)

    @classmethod
    def repository(cls):
        return cls.REPOSITORY or BaseRepository.for_model(cls)

    @classmethod
    def from_row(cls, row):
        return cls(**dict(row)) if row is not None else None

    @classmethod
    def get(cls, record_id):
        """Return the object with this id, or None."""
        return cls.repository().get(record_id)

    @property
    def id(self):
        return getattr(self, self.ID)

    def __repr__(self):
        return f"<{type(self).__name__} {self.id}>"
