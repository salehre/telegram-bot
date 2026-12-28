from sqlalchemy import BigInteger, String, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.config import DATABASE_URL

engine = create_async_engine(DATABASE_URL)
Session = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class User(Base):  # معادل یک Model در لاراول
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    full_name: Mapped[str] = mapped_column(String(100))
    mobile: Mapped[str] = mapped_column(String(11))
    national_code: Mapped[str] = mapped_column(String(10), unique=True)
    code: Mapped[int | None] = mapped_column(unique=True)  # بعد از پرداخت پر می‌شود


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_user(telegram_id: int) -> User | None:
    async with Session() as session:
        return await session.scalar(select(User).where(User.telegram_id == telegram_id))


async def create_user(**data) -> None:
    async with Session() as session:
        session.add(User(**data))
        await session.commit()
