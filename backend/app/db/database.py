from sqlalchemy.ext.asyncio import (
    create_async_engine,
    AsyncSession,
    async_sessionmaker,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings
from app.db.ssl import database_ssl_connect_args


class Base(DeclarativeBase):
    pass


engine_options = {
    "echo": False,
    "pool_pre_ping": True,
}

database_connect_args = database_ssl_connect_args(
    settings.database_url,
    settings.database_ssl_mode,
)
if database_connect_args:
    engine_options["connect_args"] = database_connect_args


engine = create_async_engine(
    settings.database_url,
    **engine_options,
)


AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session
