# Team Kanban: production image (Phase 5, Member C)
#
# Build:  docker build -t team-kanban .
# Run:    docker run -d -p 8000:8000 --env-file .env -v kanban-data:/data team-kanban
# Then open http://localhost:8000 (full instructions in deployment/README.md).

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    # create_app() with no name reads FLASK_CONFIG: the image always runs ProductionConfig
    # (debug off, refuses to start without a real SECRET_KEY)
    FLASK_CONFIG=production \
    # the SQLite file lives on a volume, so data survives a new container
    DATABASE_PATH=/data/kanban.db

WORKDIR /app

# dependencies first, so this layer is cached when only the code changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src

# run as a normal user, not root; it may write only to the database and avatar folders
RUN useradd --create-home --uid 1000 kanban \
    && mkdir -p /data \
    && chown -R kanban /data /app/src/static/avatars
USER kanban

VOLUME ["/data"]
EXPOSE 8000

# gunicorn instead of the Flask development server. --preload creates the app once
# before the workers start, so the database is built only once on the first run.
CMD ["gunicorn", "--chdir", "src", "--bind", "0.0.0.0:8000", "--workers", "2", "--preload", \
     "--access-logfile", "-", "app:create_app()"]
