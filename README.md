# Hani

Hani is an AI learning companion that remembers what you learn. You chat with it about what you are studying, and after each reply it updates a small set of Markdown notes about you: what you know, where you struggle, what you are building. You can read those notes, correct them and undo any change.

## What is interesting here

- **Memory with checked edits and revisions.** The model never rewrites a memory file. It proposes line edits (`add`, `update`, `remove`), and plain code applies them: an edit that quotes a line not in the file, duplicates one, names an unknown section or path, or grows a file past 6,000 characters is rejected, while valid edits in the same batch still apply. Every change writes a revision with the before and after, author and reason, so any change can be reverted (the revert is a new revision). See [ADR 0001](docs/adr/0001-markdown-memory.md) and [ADR 0002](docs/adr/0002-memory-edits.md).
- **A model gateway with routing and failover.** Every model call goes through one module. Each job (chat, memory extraction, judging) has its own ordered list of models (Groq first, Gemini as fallback), with retries, structured output with one repair turn, and a record of tokens, latency and errors for every call. When a provider asks for a longer wait than the gateway allows, it fails over at once instead of waiting. See `apps/api/src/hani_api/ai/`.
- **Eval suites with measured results.** Prompt changes are judged by numbers, not by eye. Results are saved in `apps/api/evals/*/results/`.
  - Memory extraction: 25 hand-written cases (new facts, updates, duplicates, injection, secrets, French, Arabic, Tunisian), scored by plain code. From 0.52 (baseline prompt) to 0.92 in 3 of 3 runs, with the precision checks (no junk, no secrets, no injected text, no duplicates) at 100% throughout. See [ADR 0003](docs/adr/0003-memory-evals.md).
  - Chat: 16 cases scored by code where code can decide, and otherwise by an LLM judge from another model family, calibrated first on 5 known-bad replies (it fails all 5). From 0.75 (baseline) to a mean of 0.92 over 3 runs. The evals found that a hostile memory line could override the rules, and that the worst miss came from how memory was rendered, not from the prompt. See [ADR 0005](docs/adr/0005-chat-evals.md).
- **Sign-in without passwords.** The API checks the identity provider's signed token (RS256 or ES256, issuer, audience, expiry) and keeps only the user id. See [ADR 0006](docs/adr/0006-sign-in.md).

## Architecture

```
browser -> apps/web (Next.js, Auth0) -> /api rewrite -> apps/api (FastAPI) -> Postgres (Neon)
                                                              |
                                                              +-> model gateway -> Groq, Gemini
```

- `apps/web`: Next.js app with streamed chat and the memory page (read, correct, undo).
- `apps/api`: FastAPI on Python 3.12 and uv, SQLAlchemy 2 (async, asyncpg), Alembic migrations. Replies stream over server-sent events; memory extraction runs after the reply, so the learner never waits for it ([ADR 0004](docs/adr/0004-chat.md)).
- `apps/api/evals`: the memory and chat eval suites.
- `docs/adr`: architecture decision records.

## Run locally

Requires Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 24 with pnpm, and a Postgres database (a free Neon project works).

```bash
# API on http://localhost:8000
cd apps/api
cp .env.example .env          # set DATABASE_URL and GROQ_API_KEY
uv sync
uv run alembic upgrade head
uv run uvicorn hani_api.main:app --reload

# Web on http://localhost:5000
cd apps/web
cp .env.example .env.local    # leave AUTH0_* empty to use the development sign-in
pnpm install
pnpm dev
```

With `ENVIRONMENT=development` and no Auth0 settings, the web app asks for a name and the API accepts it as an `X-User-Id` header. That header is refused in production.

Checks, as CI runs them:

```bash
cd apps/api && uv run ruff format --check src tests evals && uv run ruff check src tests evals && uv run mypy src && uv run pytest -q
cd apps/web && pnpm lint && pnpm exec next typegen && pnpm exec tsc --noEmit && pnpm test && pnpm build
```

## Evals

They call real models, so they need `GROQ_API_KEY` (and optionally `GEMINI_API_KEY` for failover) in `apps/api/.env`. They do not need a database.

```bash
cd apps/api
uv run python -m evals.memory --repeat 3
uv run python -m evals.chat --calibrate        # check the judge fails known-bad replies
uv run python -m evals.chat --repeat 3
```

Add `--save <name>` to keep a run in `results/<name>.json`, or `--only <case id>` to run one case.

## Deploy

1. **Neon**: create a project in Frankfurt and copy the pooled connection string (the `-pooler` host). The API turns off asyncpg's prepared statement cache, because Neon's pooler runs PgBouncer in transaction mode.
2. **Auth0**: create an API with the identifier `https://api.hani.app`, and a Regular Web Application with the callback URL `https://<web domain>/auth/callback` and the logout URL `https://<web domain>`.
3. **Render** (API): create a Blueprint from this repository. `render.yaml` builds `apps/api/Dockerfile` in Frankfurt, runs `alembic upgrade head` before each deploy and checks `/health`. Set `DATABASE_URL`, `GROQ_API_KEY`, `GEMINI_API_KEY`, `AUTH_ISSUER` (`https://<tenant domain>/`), `AUTH_AUDIENCE` (`https://api.hani.app`), `ALLOWED_ORIGINS` (the web URL) and, if wanted, `AUTH_JWKS_URL`, `SENTRY_DSN` and `OPS_TOKEN`.
4. **Vercel** (web): import the repository with `apps/web` as the root directory. Set `NEXT_PUBLIC_API_URL` (the Render URL, read at build time), `AUTH0_DOMAIN`, `AUTH0_CLIENT_ID`, `AUTH0_CLIENT_SECRET`, `AUTH0_SECRET` (`openssl rand -hex 32`), `AUTH0_AUDIENCE` (`https://api.hani.app`) and `APP_BASE_URL` (the web URL).

## Licence

[MIT](LICENSE)
