from redis import Redis
from sqlalchemy import create_engine, inspect, text

from src.config import DATABASE, PROJECT, REDIS_URL
from src.models import metadata


engine = create_engine(DATABASE, pool_pre_ping=True, pool_size=6, max_overflow=4)
cache = Redis.from_url(REDIS_URL, socket_timeout=2, socket_connect_timeout=2)
worker_key = f"{PROJECT}:worker"


def ensure_schema() -> None:
    """Create missing tables and add columns introduced after a first deploy.

    ``metadata.create_all`` only creates whole tables; an existing deployment from
    before per-institution sheets keeps its ``users`` table, so the two new columns
    are added explicitly and backfilled with a safe default.
    """
    metadata.create_all(engine)
    columns = {column["name"] for column in inspect(engine).get_columns("users")}
    with engine.begin() as connection:
        if "institution" not in columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN institution varchar(40)"))
        if "can_audit" not in columns:
            connection.execute(text(
                "ALTER TABLE users ADD COLUMN can_audit boolean NOT NULL DEFAULT true"
            ))


def dependencies_ready() -> None:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    cache.ping()
