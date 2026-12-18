"""BaseRepository: the parent of every repository (Bonus 1C, Repository pattern).

Owner: Member C

A repository is the only kind of class that talks SQL. Models keep the
business rules (validation, WIP checks, overdue/stale rules) and ask a
repository to load or save rows; controllers only call models. So the storage
can change (another database, an ORM) without touching models or controllers.

Each repository sets three class attributes:

    class StageRepository(BaseRepository):
        TABLE = "stages"
        ID = "stage_id"
        MODEL = Stage          # rows come back as Stage objects

and gets get / find / find_one / count / insert / update / delete for free.
Anything more complex (joins, ordering rules) is written as a named method in
the subclass using the protected helpers _all, _one, _scalar and _execute.

All values travel as ? parameters, never inside the SQL text. Column names in
find() and insert() come from code, not from users, but they are still checked
against a strict pattern, so a mistake cannot turn into SQL injection.

Repositories never commit. A controller wraps a request's writes in
transaction() (see db.py), so a request saves everything or nothing (NFR-04).
"""
import importlib
import re

from db import DatabaseManager

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _check_identifier(name):
    if not _IDENTIFIER.match(name):
        raise ValueError(f"Invalid column name: {name!r}")
    return name


class BaseRepository:
    TABLE = ""     # table name, set by each subclass
    ID = ""        # primary key column, set by each subclass
    # model class built from each row; None returns plain sqlite3.Row objects.
    # It may be given as a "module.Class" string, so a model can import its own
    # repository without a circular import (models.stage <-> repositories.stage_repository).
    MODEL = None

    # ---------- connection, from the Singleton ----------

    @staticmethod
    def _db():
        return DatabaseManager.instance().connection()

    # ---------- turning rows into models ----------

    @classmethod
    def _model_class(cls):
        if isinstance(cls.MODEL, str):
            module_name, _, class_name = cls.MODEL.rpartition(".")
            cls.MODEL = getattr(importlib.import_module(module_name), class_name)
        return cls.MODEL

    @classmethod
    def _to_model(cls, row):
        model = cls._model_class()
        if row is None or model is None:
            return row
        return model(**dict(row))

    @classmethod
    def for_model(cls, model):
        """Returns: a plain repository (generic CRUD only) for a model that has no repository of its own yet."""
        cached = cls._generic.get(model)
        if cached is None:
            cached = type(f"{model.__name__}Repository", (BaseRepository,),
                          {"TABLE": model.TABLE, "ID": model.ID, "MODEL": model})
            cls._generic[model] = cached
        return cached

    _generic = {}

    # ---------- protected helpers for the subclasses' own queries ----------

    @classmethod
    def _all(cls, sql, params=()):
        """Run a SELECT and return every row as a model."""
        return [cls._to_model(r) for r in cls._db().execute(sql, params).fetchall()]

    @classmethod
    def _one(cls, sql, params=()):
        """Run a SELECT and return the first row as a model, or None."""
        return cls._to_model(cls._db().execute(sql, params).fetchone())

    @classmethod
    def _scalar(cls, sql, params=()):
        """Run a SELECT that returns one value (COUNT, MAX, ...)."""
        row = cls._db().execute(sql, params).fetchone()
        return None if row is None else row[0]

    @classmethod
    def _execute(cls, sql, params=()):
        """Run an INSERT, UPDATE or DELETE. Returns the cursor (lastrowid, rowcount)."""
        return cls._db().execute(sql, params)

    @classmethod
    def _where(cls, conditions):
        if not conditions:
            return "", ()
        parts = []
        params = []
        for column, value in conditions.items():
            if value is None:
                parts.append(f"{_check_identifier(column)} IS NULL")
            else:
                parts.append(f"{_check_identifier(column)} = ?")
                params.append(value)
        return " WHERE " + " AND ".join(parts), tuple(params)

    # ---------- generic CRUD ----------

    @classmethod
    def get(cls, record_id):
        """Returns: the record with this primary key, or None."""
        return cls._one(f"SELECT * FROM {cls.TABLE} WHERE {cls.ID} = ?", (record_id,))

    @classmethod
    def find(cls, order_by=None, **conditions):
        """Returns: every record whose columns equal the given values (None means IS NULL).

        order_by is a column name, optionally followed by DESC: find(order_by="position", board_id=3)
        """
        where, params = cls._where(conditions)
        order = ""
        if order_by:
            column, _, direction = order_by.partition(" ")
            if direction.strip().upper() not in ("", "ASC", "DESC"):
                raise ValueError(f"Invalid sort direction: {direction!r}")
            order = f" ORDER BY {_check_identifier(column)} {direction.strip().upper()}".rstrip()
        return cls._all(f"SELECT * FROM {cls.TABLE}{where}{order}", params)

    @classmethod
    def find_one(cls, **conditions):
        """Returns: the first matching record, or None."""
        where, params = cls._where(conditions)
        return cls._one(f"SELECT * FROM {cls.TABLE}{where} LIMIT 1", params)

    @classmethod
    def count(cls, **conditions):
        where, params = cls._where(conditions)
        return cls._scalar(f"SELECT COUNT(*) FROM {cls.TABLE}{where}", params)

    @classmethod
    def insert(cls, **values):
        """Returns: the id of the new row."""
        columns = [_check_identifier(c) for c in values]
        placeholders = ", ".join("?" for _ in columns)
        sql = f"INSERT INTO {cls.TABLE} ({', '.join(columns)}) VALUES ({placeholders})"
        return cls._execute(sql, tuple(values.values())).lastrowid

    @classmethod
    def update(cls, record_id, **values):
        """Returns: True if the row existed and was changed."""
        if not values:
            return False
        assignments = ", ".join(f"{_check_identifier(c)} = ?" for c in values)
        sql = f"UPDATE {cls.TABLE} SET {assignments} WHERE {cls.ID} = ?"
        return cls._execute(sql, (*values.values(), record_id)).rowcount > 0

    @classmethod
    def delete(cls, record_id):
        """Returns: True if a row was deleted."""
        return cls._execute(f"DELETE FROM {cls.TABLE} WHERE {cls.ID} = ?", (record_id,)).rowcount > 0
