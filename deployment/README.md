# Deployment

Owner: Member C (Phase 5). The app runs in one Docker container with
[gunicorn](https://gunicorn.org/) as the web server. The SQLite database lives on a Docker
volume, so it survives when the container is replaced.

Files:

| File | Purpose |
| --- | --- |
| `Dockerfile` (project root) | Builds the production image (Python 3.12 slim, gunicorn, non-root user) |
| `.dockerignore` (project root) | Keeps `.env`, databases, tests and docs out of the image |
| `.env.example` (project root) | Template for the settings; copy it to `.env` |
| `.github/workflows/ci.yml` | GitHub Actions: style check, tests with coverage, Docker build and smoke test |

## Run with Docker

Requires [Docker](https://docs.docker.com/get-docker/). Run the commands from the project root.

```bash
# 1. settings: copy the template and put a long random SECRET_KEY in .env
cp .env.example .env              # Windows: copy .env.example .env

# 2. build the image
docker build -t team-kanban .

# 3. start the container (data kept in the "kanban-data" volume)
docker run -d --name team-kanban -p 8000:8000 --env-file .env \
  -v kanban-data:/data -v kanban-avatars:/app/src/static/avatars team-kanban
```

Open http://localhost:8000. On the first start the database is created from
`src/db/schema.sql` and `src/db/seed.sql`.

| Task | Command |
| --- | --- |
| See the logs | `docker logs -f team-kanban` |
| Stop / start | `docker stop team-kanban` / `docker start team-kanban` |
| Update to new code | `docker build -t team-kanban .`, then `docker rm -f team-kanban` and run step 3 again (the volumes keep the data) |
| Wipe all data | `docker rm -f team-kanban && docker volume rm kanban-data kanban-avatars` |

A quick way to make a secret key: `python -c "import secrets; print(secrets.token_hex(32))"`.

## Settings

| Variable | Default | Meaning |
| --- | --- | --- |
| `SECRET_KEY` | none in Docker (the container stops with an error if it is missing); a development-only value locally | Signs the session cookie. Must be long and random. |
| `FLASK_CONFIG` | `development` | Settings used when `create_app()` gets no name: `development`, `testing` or `production`. The Docker image always uses `production`. |
| `DATABASE_PATH` | `src/kanban.db` locally, `/data/kanban.db` in Docker | Path of the SQLite file |

## Continuous integration

`.github/workflows/ci.yml` runs on every push and every pull request:

1. **Tests job**: installs `requirements.txt`, runs `flake8 src tests` (must report zero
   errors, NFR-05) and `pytest --cov=src --cov-fail-under=70` (all tests must pass and
   coverage must stay at or above 70%, NFR-05).
2. **Docker job**: builds the image, starts a container and checks that the login page
   answers with HTTP 200. On failure it prints the container logs.

A pull request may only be merged when both jobs are green.
