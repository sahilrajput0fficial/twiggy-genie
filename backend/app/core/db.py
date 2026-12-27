from collections.abc import AsyncGenerator, Generator

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel import Session, create_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import settings


def to_sqlalchemy_url(database_url: str) -> str:
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql+psycopg://", 1)
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return database_url


def to_psycopg_url(database_url: str) -> str:
    if database_url.startswith("postgresql+psycopg://"):
        return database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql://", 1)
    return database_url


if not settings.database_url:
    raise ValueError(
        "DATABASE_URL is not set. Add it to backend/.env or your environment."
    )

sqlalchemy_url = to_sqlalchemy_url(settings.database_url)
echo = settings.environment == "dev"

_connect_args = {
    "keepalives": 1,
    "keepalives_idle": 30,
    "keepalives_interval": 10,
    "keepalives_count": 5,
}

engine = create_engine(
    sqlalchemy_url,
    echo=echo,
    pool_pre_ping=True,
    pool_recycle=240,
    pool_size=10,
    max_overflow=20,
    pool_timeout=30,
    connect_args=_connect_args,
)

async_engine = create_async_engine(
    sqlalchemy_url,
    echo=echo,
    pool_pre_ping=True,
    pool_recycle=240,
    pool_size=10,
    max_overflow=20,
    pool_timeout=30,
    connect_args=_connect_args,
)

AsyncSessionLocal = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session


async def get_async_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session