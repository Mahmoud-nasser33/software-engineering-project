"""SQLite connection helpers.

One connection per request, stored on flask.g and closed when the request ends.
Foreign keys are switched on for every connection (SQLite has them off by default).
"""
import os
import sqlite3
from contextlib import contextmanager

import click
from flask import current_app, g

SCHEMA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "db")


def get_db():
    if "db" not in g:
        conn = sqlite3.connect(current_app.config["DATABASE"], detect_types=sqlite3.PARSE_DECLTYPES)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


def close_db(_error=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


@contextmanager
def transaction(immediate=False):
    """Run several statements as one unit: all are saved or none are.

    immediate=True takes the write lock at the start (BEGIN IMMEDIATE). Use it
    for check-then-write steps such as the WIP limit check (FR-09), so two
    requests cannot both pass the check before either one writes.
    """
    conn = get_db()
    conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
    try:
        yield conn
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def init_db():
    """Create all tables and insert the fixed seed rows (board templates)."""
    conn = get_db()
    for name in ("schema.sql", "seed.sql"):
        with open(os.path.join(SCHEMA_DIR, name), encoding="utf-8") as f:
            conn.executescript(f.read())
    conn.commit()


@click.command("init-db")
def init_db_command():
    """Delete the database file and create a fresh one (all data is lost)."""
    close_db()
    path = current_app.config["DATABASE"]
    if os.path.exists(path):
        os.remove(path)
    init_db()
    click.echo(f"Fresh database created at {path}")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    # First run: the database file does not exist yet, so build it from schema.sql
    if not os.path.exists(app.config["DATABASE"]):
        with app.app_context():
            init_db()
