"""NFR-05 (Maintainability): the code keeps the MVC layers apart.

Owner: Member C

SRS: "Code follows MVC with models, templates and controllers in separate
folders and no queries in templates". The other NFR-05 checks run in CI
(.github/workflows/ci.yml): flake8 must report zero errors and pytest-cov
must report at least 70% coverage.

These tests read the source files, so a teammate who puts a query in a
template or a controller gets a red CI check on their pull request.
"""
import os
import re

import pytest

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "src")

# an SQL statement (the team writes SQL keywords in capitals), or a direct database call;
# an HTML <select> element or the English word "select" does not match
SQL = re.compile(
    r"\bSELECT\b[^<>]*?\bFROM\b|\bINSERT\s+INTO\b|\bDELETE\s+FROM\b|\bUPDATE\s+\w+\s+SET\b"
    r"|\bget_db\b|\.execute\("
)


def files_in(folder, extension):
    root = os.path.join(SRC, folder)
    for path, _dirs, names in os.walk(root):
        for name in names:
            if name.endswith(extension):
                yield os.path.join(path, name)


def sql_lines(path):
    with open(path, encoding="utf-8") as f:
        return [f"{os.path.relpath(path, SRC)}:{n}: {line.strip()}"
                for n, line in enumerate(f, start=1) if SQL.search(line)]


@pytest.mark.parametrize("folder", ["models", "controllers", "templates", "static"])
def test_mvc_folders_exist(folder):
    assert os.path.isdir(os.path.join(SRC, folder))


def test_templates_run_no_queries():
    found = [line for path in files_in("templates", ".html") for line in sql_lines(path)]
    assert found == [], "Templates must not query the database:\n" + "\n".join(found)


def test_controllers_run_no_queries():
    found = [line for path in files_in("controllers", ".py") for line in sql_lines(path)]
    assert found == [], "Controllers must call model methods, not SQL:\n" + "\n".join(found)


# Bonus 1C: models whose SQL has moved into src/repositories. Add your model file here
# when your repository is merged; when every model is listed, 1C is complete.

MODELS_WITHOUT_SQL = [
    "activity_log.py", "base.py", "board.py", "board_membership.py", "board_template.py",
    "checklist_item.py", "comment.py", "dashboard_stats.py", "invitation.py", "label.py",
    "password_reset_token.py", "saved_view.py", "stage.py", "task.py", "task_dependency.py",
    "board_export.py", "notification.py", "task_search.py", "user.py",
]


@pytest.mark.parametrize("name", MODELS_WITHOUT_SQL)
def test_migrated_models_run_no_queries(name):
    found = sql_lines(os.path.join(SRC, "models", name))
    assert found == [], "Move these queries into a repository:\n" + "\n".join(found)


def test_the_check_recognises_sql_but_not_html():
    assert SQL.search("rows = get_db().execute('SELECT * FROM tasks')")
    assert SQL.search("UPDATE tasks SET title = ?")
    assert not SQL.search('<select id="filter-label" name="label">')
    assert not SQL.search("Select a stage from the list")
