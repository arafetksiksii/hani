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

## Evals
- Memory extraction: `cd apps/api && uv run python -m evals.memory --repeat 3` (needs `GROQ_API_KEY`). Current: 0.92 over 3 runs. See `docs/adr/0003-memory-evals.md`.
- Chat: start the API, then `POST /conversations` and `POST /conversations/{id}/messages` with `Authorization: Bearer <token>` (or `X-User-Id: <any-id>` in development). See `docs/adr/0004-chat.md` and `docs/adr/0006-sign-in.md`.
