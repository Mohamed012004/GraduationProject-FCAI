import ssl
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from app.config import DATABASE_URL
from app.models import Base


# ⚠️ IMPORTANT: DATABASE_URL must be:
# postgresql+asyncpg://user:pass@host/db
# Remove sslmode from URL before passing to asyncpg
_db_url = DATABASE_URL.replace("?sslmode=require", "")

# Create SSL context for secure connections
ssl_context = ssl.create_default_context()
ssl_context.check_hostname = True
ssl_context.verify_mode = ssl.CERT_REQUIRED

engine = create_async_engine(
    _db_url,
    echo=True,
    pool_size=20,
    max_overflow=0,
    connect_args={
        "ssl": ssl_context,
        "server_settings": {
            "jit": "off",
        }
    }
)

# ✅ Async Session factory
SessionLocal = sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False
)


# ✅ Create tables (ASYNC VERSION)
async def create_tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


# ✅ Dependency for FastAPI (ASYNC)
async def get_db():
    async with SessionLocal() as db:
        yield db


# ✅ Manual run (for testing)
if __name__ == "__main__":
    import asyncio
    asyncio.run(create_tables())