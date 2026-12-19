"""SQLite connection management (Bonus 1D: Singleton pattern).

Owner: Member C

DatabaseManager is a Singleton: the whole application shares ONE object that
knows how to open, configure, hand out and close SQLite connections. Every
repository gets its connection from it, so the connection rules (foreign keys
on, rows as sqlite3.Row, lock timeout, BEGIN IMMEDIATE for check-then-write
steps) live in one place instead of being repeated.

The Singleton holds no application settings. The database path is read from
the current app's config every time a connection is opened, and the connection
itself is stored per request on flask.g. That keeps the App Factory free of
global state: each app made by create_app() (development, testing, production)
uses its own database file, and every test gets a fresh, isolated database.

get_db() and transaction() are kept as module functions that delegate to the
Singleton, so code written before the refactor keeps working unchanged.
"""
import os
import sqlite3
import threading
from contextlib import contextmanager

import click
from flask import current_app, g

SCHEMA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "db")
MIGRATIONS_DIR = os.path.join(SCHEMA_DIR, "migrations")


class DatabaseManager:
    """The single shared connection manager (Singleton).

    DatabaseManager() and DatabaseManager.instance() always return the same object.
    """

    _instance = None
    _lock = threading.Lock()

    # seconds a request waits for another request's write lock before giving up
    LOCK_TIMEOUT = 10

    def __new__(cls):
        # double-checked locking: gunicorn and the threaded tests create requests in parallel
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    @classmethod
    def instance(cls):
        return cls()

    # ---------- connections ----------

    def connection(self):
        """Returns: this request's connection, opened on first use and reused until the request ends."""
        if "db" not in g:
            g.db = self._open(current_app.config["DATABASE"])
        return g.db

    def close(self, _error=None):
        """Close this request's connection (registered as a teardown function)."""
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    def _open(self, path):
        conn = sqlite3.connect(path, timeout=self.LOCK_TIMEOUT, detect_types=sqlite3.PARSE_DECLTYPES)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")   # SQLite has them off by default
        return conn

    # ---------- transactions (NFR-04) ----------

    @contextmanager
    def transaction(self, immediate=False):
        """Run several statements as one unit: all are saved or none are.

        immediate=True takes the write lock at the start (BEGIN IMMEDIATE). Use it
        for check-then-write steps such as the WIP limit check (FR-09), so two
        requests cannot both pass the check before either one writes.
        """
        conn = self.connection()
        conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
        try:
            yield conn
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise

    # ---------- schema ----------

    def create_schema(self):
        """Create all tables and insert the fixed seed rows (board templates)."""
        conn = self.connection()
        for name in ("schema.sql", "seed.sql"):
            with open(os.path.join(SCHEMA_DIR, name), encoding="utf-8") as f:
                conn.executescript(f.read())
        conn.commit()
        self.apply_migrations()

    def apply_migrations(self):
        """Run every db/migrations/*.sql file in name order.

        Tables added after the first release (the bonus FRs) are created here,
        so an existing database gets them without losing its data. Each file
        must be idempotent (CREATE TABLE IF NOT EXISTS ...).
        """
        conn = self.connection()
        for name in sorted(os.listdir(MIGRATIONS_DIR)):
            if name.endswith(".sql"):
                with open(os.path.join(MIGRATIONS_DIR, name), encoding="utf-8") as f:
                    conn.executescript(f.read())
        conn.commit()

    def init_app(self, app):
        """Connect the manager to an app made by create_app()."""
        app.teardown_appcontext(self.close)
        app.cli.add_command(init_db_command)
        with app.app_context():
            if not os.path.exists(app.config["DATABASE"]):
                # first run: build the database from schema.sql
                self.create_schema()
            else:
                self.apply_migrations()


# ---------- module functions kept for the code written before the refactor ----------

def get_db():
    return DatabaseManager.instance().connection()


def close_db(_error=None):
    DatabaseManager.instance().close(_error)


def transaction(immediate=False):
    return DatabaseManager.instance().transaction(immediate)


def init_db():
    DatabaseManager.instance().create_schema()


def init_app(app):
    DatabaseManager.instance().init_app(app)


@click.command("init-db")
def init_db_command():
    """Delete the database file and create a fresh one (all data is lost)."""
    close_db()
    path = current_app.config["DATABASE"]
    if os.path.exists(path):
        os.remove(path)
    init_db()
    click.echo(f"Fresh database created at {path}")
