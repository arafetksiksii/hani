from hani_api.core.registry import Base

OWNED_TABLES = {
    "conversations",
    "messages",
    "memory_files",
    "memory_revisions",
    "ai_runs",
}


def test_every_table_is_registered_for_migrations() -> None:
    assert set(Base.metadata.tables) == OWNED_TABLES | {"users"}


def test_every_learner_table_carries_its_owner() -> None:
    # Ownership on every row lets each query filter by user without trusting a join.
    for name in OWNED_TABLES:
        assert "user_id" in Base.metadata.tables[name].columns, name
