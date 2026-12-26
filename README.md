# Team Task & Kanban Management Board

CSAI 203 – Introduction to Software Engineering, Fall 2026

Link:-https://team-kanban-wheat.vercel.app/

A web app where small teams organise their work on Kanban boards: customisable stages with WIP limits,
tasks with assignees, due dates, Blocked flags and stale-card fading, task dependencies, an activity log
and a dashboard. Each task also has a checklist with a progress counter (for example 2/4), comments with
@mentions of board members, and coloured labels. Built with Python, Flask and SQLite following the
Model–View–Controller pattern.

## Team

| Member | Name | Feature area |
| --- | --- | --- |
| A |Jana | Accounts and access |
| B |Sakr | Boards, tasks and history |
| C |Amar | Skeleton, stages and task flow |
| D | Sara | Task details, checklists (FR-15), comments and @mentions (FR-16), labels (FR-17) |

## Features

- Boards, stages and WIP limits, task creation and moving, assignees and due dates
- Blocked flag, stale-card fading, task dependencies
- **Checklists:** add, edit, tick and delete items; the card shows done/total (FR-15)
- **Comments and @mentions:** only board members can be mentioned; only the author can edit or delete a comment (FR-16)
- **Labels:** coloured tags per board; the Owner manages them in Board Settings (FR-17)
- Activity log and dashboard

## Run it locally

Requires Python 3.10 or newer.

```bash
git clone https://github.com/Mahmoud-nasser33/software-engineering-project.git
cd software-engineering-project
python -m venv .venv
.venv\Scripts\activate            # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env            # then edit SECRET_KEY  (macOS/Linux: cp)
cd src
python app.py
```

Open http://127.0.0.1:5000. The SQLite database (`src/kanban.db`) is created automatically from
`src/db/schema.sql` and `src/db/seed.sql` the first time the app starts.

To wipe the data and start again: `flask --app app init-db` (from the `src` folder).

## Run it with Docker

```bash
cp .env.example .env              # then edit SECRET_KEY  (Windows: copy)
docker build -t team-kanban .
docker run -d --name team-kanban -p 8000:8000 --env-file .env -v kanban-data:/data team-kanban
```

Open http://localhost:8000. Details, settings and the CI pipeline: [deployment/README.md](deployment/README.md).

## Run the tests

```bash
pytest                       # from the project root
pytest --cov=src             # with coverage
flake8 src tests             # style check (PEP 8)
```

## Project structure (MVC)

```
docs/            SRS, Design Document, reports
src/
  app.py         creates the app and registers the blueprints
  config.py      settings (secret key from .env, session timeout, limits)
  db.py          SQLite connection, transactions, init-db command
  db/            schema.sql (all tables) and seed.sql (board templates)
  models/        Model layer: one class per table, holds the business rules
  controllers/   Controller layer: one blueprint package per domain: auth, boards, stages, tasks, dashboard, admin
  templates/     View layer: Jinja2 pages (base.html is the shared layout)
  static/        css/style.css, js/board.js, js/mentions.js, avatars/
tests/           pytest unit tests (conftest.py gives each test a fresh database)
deployment/      Docker and deployment files (Phase 5)
```

## Workflow

- Work on your own branch, never directly on `main`.
- Commit small steps with clear messages.
- Open a pull request per finished feature; a teammate reviews it before merging.
- Pull `main` into your branch before you start work and before opening a pull request.
- Do not delete branches after merging.



## Documents

All project documents (SRS, Design Document and reports) are in the [docs](docs/) folder.
Deployment and CI: [deployment/README.md](deployment/README.md)
