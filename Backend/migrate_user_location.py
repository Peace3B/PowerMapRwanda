import asyncio
from sqlalchemy import text
from app.core.database import async_session


async def migrate():
    async with async_session() as db:
        await db.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS district VARCHAR(100)"))
        await db.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS home_latitude DOUBLE PRECISION"))
        await db.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS home_longitude DOUBLE PRECISION"))
        await db.commit()
        print("User location columns ready.")


if __name__ == "__main__":
    asyncio.run(migrate())
