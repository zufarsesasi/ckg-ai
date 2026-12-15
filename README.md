## Run local dev

5 terminal: 3 worker python, 1 frontend, 1 docker for database

### Terminal 1

`docker compose -f docker-compose.local.yml up`

### Terminal 2

`cd backend/ && python3 -m venv .venv && source .venv/bin/activate && pip3 install -e ".[dev]" && playwright install chromium && uvicorn app.main:app --reload`

### Terminal 3

`cd backend/ && python3 -m venv .venv && source .venv/bin/activate && celery -A app.celery_app.celery_app worker --loglevel=info --concurrency`

### Terminal 4

`cd backend/ && python3 -m venv .venv && source .venv/bin/activate && celery -A app.celery_app.celery_app beat --loglevel=info`

### Terminal 5

`cd frontend-internal/ && pnpm install && pnpm dev`

