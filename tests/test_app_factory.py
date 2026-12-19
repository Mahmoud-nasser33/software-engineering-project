"""Tests for the Application Factory, create_app(config_name) (Bonus 1B).

Owner: Member C
"""
import os

import pytest

from app import create_app
from db import get_db


@pytest.fixture
def clean_env(monkeypatch):
    """No SECRET_KEY / DATABASE_PATH from the developer's shell or .env file."""
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.delenv("FLASK_CONFIG", raising=False)
    monkeypatch.setattr("config.load_dotenv", lambda *_args, **_kwargs: None)
    return monkeypatch


def test_each_call_builds_a_new_app():
    assert create_app("testing") is not create_app("testing")


def test_testing_config_gives_every_app_its_own_empty_database():
    first, second = create_app("testing"), create_app("testing")
    assert first.config["TESTING"] is True
    assert first.config["DATABASE"] != second.config["DATABASE"]
    assert "kanban.db" not in first.config["DATABASE"]           # never the real database
    with first.app_context():
        get_db().execute("INSERT INTO users (name, email, password_hash) VALUES ('A', 'a@example.com', 'x')")
        get_db().commit()
    with second.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
        # the schema and the seed rows (board templates) are there
        assert get_db().execute("SELECT COUNT(*) FROM board_templates").fetchone()[0] > 0


def test_testing_config_ignores_the_environment(clean_env, tmp_path):
    clean_env.setenv("SECRET_KEY", "from-the-shell")
    clean_env.setenv("DATABASE_PATH", str(tmp_path / "real.db"))
    app = create_app("testing")
    assert app.config["SECRET_KEY"] == "test"
    assert app.config["DATABASE"] != str(tmp_path / "real.db")


def test_development_config_reads_the_environment(clean_env, tmp_path):
    clean_env.setenv("SECRET_KEY", "a-developer-secret")
    clean_env.setenv("DATABASE_PATH", str(tmp_path / "dev.db"))
    app = create_app("development")
    assert app.config["DEBUG"] is True
    assert app.config["SECRET_KEY"] == "a-developer-secret"
    assert app.config["DATABASE"] == str(tmp_path / "dev.db")
    assert os.path.exists(tmp_path / "dev.db")                    # created on first start


def test_production_refuses_to_start_without_a_real_secret(clean_env, tmp_path):
    clean_env.setenv("DATABASE_PATH", str(tmp_path / "prod.db"))
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app("production")
    clean_env.setenv("SECRET_KEY", "change-this-to-a-long-random-string")   # the .env.example value
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app("production")


def test_production_config(clean_env, tmp_path):
    clean_env.setenv("SECRET_KEY", "3f9c0d1e8a7b6c5d4e3f2a1b0c9d8e7f")
    clean_env.setenv("DATABASE_PATH", str(tmp_path / "prod.db"))
    app = create_app("production")
    assert app.config["DEBUG"] is False and app.config["TESTING"] is False
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True


def test_name_comes_from_flask_config_when_not_given(clean_env):
    clean_env.setenv("FLASK_CONFIG", "testing")
    assert create_app().config["TESTING"] is True


def test_docker_image_runs_the_production_config():
    """The image starts gunicorn with app:create_app(); FLASK_CONFIG must pick production."""
    dockerfile = os.path.join(os.path.dirname(__file__), os.pardir, "Dockerfile")
    with open(dockerfile, encoding="utf-8") as f:
        text = f.read()
    assert "FLASK_CONFIG=production" in text or "create_app('production')" in text


def test_unknown_name_is_refused():
    with pytest.raises(ValueError, match="Unknown configuration"):
        create_app("staging")


def test_overrides_win_over_the_config(tmp_path):
    app = create_app("testing", {"DATABASE": str(tmp_path / "mine.db"), "INVITATION_DAYS": 3})
    assert app.config["DATABASE"] == str(tmp_path / "mine.db")
    assert app.config["INVITATION_DAYS"] == 3


def test_every_blueprint_is_registered():
    app = create_app("testing")
    assert {"auth", "dashboard", "boards", "tasks", "admin"} <= set(app.blueprints)
    assert app.test_client().get("/login").status_code == 200
