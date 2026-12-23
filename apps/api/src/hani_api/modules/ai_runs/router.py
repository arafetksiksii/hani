"""What the models cost and how they behave, read from ai_runs: the numbers to watch after a deploy."""

import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text

from hani_api.core.config import get_settings
from hani_api.core.db import SessionLocal

router = APIRouter(prefix="/ops", tags=["ops"])


def require_ops(x_ops_token: Annotated[str | None, Header()] = None) -> None:
    expected = get_settings().ops_token
    # compare_digest: the time taken must not reveal how much of the token was right.
    # 404, not 401: without the token the endpoint should look like it does not exist.
    if (
        not expected
        or not x_ops_token
        or not secrets.compare_digest(x_ops_token, expected)
    ):
        raise HTTPException(404)


class Usage(BaseModel):
    purpose: str
    provider: str
    model: str
    calls: int
    error_rate: float
    p50_ms: int | None
    p95_ms: int | None
    input_tokens: int
    output_tokens: int
    learners: int


USAGE = text(
    """
    select purpose, provider, model,
           count(*) as calls,
           round(avg((status = 'error')::int), 3) as error_rate,
           percentile_cont(0.5) within group (order by latency_ms) filter (where status = 'ok') as p50_ms,
           percentile_cont(0.95) within group (order by latency_ms) filter (where status = 'ok') as p95_ms,
           coalesce(sum(input_tokens), 0) as input_tokens,
           coalesce(sum(output_tokens), 0) as output_tokens,
           count(distinct user_id) as learners
    from ai_runs
    where created_at > now() - make_interval(hours => :hours)
    group by purpose, provider, model
    order by calls desc
    """
)


@router.get("/ai-usage", dependencies=[Depends(require_ops)])
async def ai_usage(hours: Annotated[int, Query(ge=1, le=720)] = 24) -> list[Usage]:
    async with SessionLocal() as session:
        rows = (await session.execute(USAGE, {"hours": hours})).mappings()
        return [
            Usage(
                **{
                    **row,
                    "error_rate": float(row["error_rate"]),
                    "p50_ms": None if row["p50_ms"] is None else int(row["p50_ms"]),
                    "p95_ms": None if row["p95_ms"] is None else int(row["p95_ms"]),
                }
            )
            for row in rows
        ]
