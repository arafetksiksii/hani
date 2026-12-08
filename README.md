# Hani

Hani is an AI learning companion: it remembers what you study, finds what you don't know yet, and helps you decide what to learn next.

## Layout
- `apps/api`: FastAPI backend (Python 3.12, uv, SQLAlchemy 2, Postgres on Neon)
- `docs/adr`: architecture decision records

## Run the API
```bash
cd apps/api
cp .env.example .env   # then set DATABASE_URL
uv run uvicorn hani_api.main:app --reload
uv run pytest
```
