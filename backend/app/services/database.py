"""The database connection, which can be moved while the app runs."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import URL, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from ..core.config import DatabaseConfig

log = logging.getLogger("blink.database")
SCHEMA_VERSION = 1

# MariaDB error numbers, with what to do about them.
HINTS = {
    1044: "This user has no access to that database.",
    1045: "The user name or password was not accepted.",
    1049: "That database does not exist. Run database/001_create_database.sql first.",
    1146: "The tables are missing. Run database/001_create_database.sql first.",
    2003: "Nothing answered at that address and port.",
}


class DatabaseProblem(Exception):
    """A database problem, explained for the person using the app."""


def _engine(config: DatabaseConfig) -> AsyncEngine:
    url = URL.create(
        "mysql+aiomysql",
        username=config.user,
        password=config.password,
        host=config.host,
        port=config.port,
        database=config.name,
        query={"charset": "utf8mb4"},
    )
    return create_async_engine(
        url,
        # MariaDB 11.6 and newer otherwise refuse to change a row that another session changed
        # since this one read it (error 1020). Sending does that, by noting when a sign was seen.
        isolation_level="READ COMMITTED",
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args={"connect_timeout": 5},
    )


def explain(err: Exception) -> str:
    original = getattr(err, "orig", None) or err
    code = original.args[0] if original.args else None
    return HINTS.get(code, f"The database reported: {original}")


class Database:
    def __init__(self) -> None:
        self.config: DatabaseConfig | None = None
        self._engine: AsyncEngine | None = None
        self._sessions: async_sessionmaker[AsyncSession] | None = None

    async def use(self, config: DatabaseConfig) -> None:
        old = self._engine
        self.config = config
        self._engine = _engine(config)
        self._sessions = async_sessionmaker(self._engine, expire_on_commit=False)
        if old:
            await old.dispose()

    async def close(self) -> None:
        if self._engine:
            await self._engine.dispose()

    @staticmethod
    async def test(config: DatabaseConfig) -> str:
        """Check a location without switching to it. Returns the server version."""
        engine = _engine(config)
        try:
            async with engine.connect() as conn:
                version = await conn.scalar(text("SELECT VERSION()"))
                schema = await conn.scalar(text("SELECT MAX(version) FROM schema_version"))
        except (SQLAlchemyError, OSError) as err:
            raise DatabaseProblem(explain(err)) from err
        finally:
            await engine.dispose()
        if schema != SCHEMA_VERSION:
            raise DatabaseProblem(
                f"The tables are version {schema}, but this app needs version {SCHEMA_VERSION}."
            )
        return str(version)

    async def problem(self) -> str | None:
        """None if the database works, otherwise what is wrong."""
        try:
            async with self.session() as session:
                await session.execute(text("SELECT 1 FROM schema_version LIMIT 1"))
        except (SQLAlchemyError, OSError) as err:
            return explain(err)
        return None

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        assert self._sessions is not None, "Database.use() has not been called"
        async with self._sessions() as session:
            yield session
