import asyncio
from datetime import datetime
import secrets

from sqlalchemy import BigInteger, Index, String, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.config import CAPACITY, DATABASE_URL, PRICE_TOMAN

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

    @property
    def amount(self) -> int:  # مبلغ یکتای این کاربر (تومان)
        return PRICE_TOMAN + self.id


class Payment(Base):
    __tablename__ = "payments"
    # هر کاربر فقط یک رسید «در انتظار» می‌تواند داشته باشد
    __table_args__ = (Index("one_pending", "telegram_id", unique=True,
                            sqlite_where=text("status = 'pending'")),)

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger)
    amount: Mapped[int]  # تومان
    card_number: Mapped[str] = mapped_column(String(16))
    receipt_file_id: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending / approved / rejected
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class RejectReason(Base):
    __tablename__ = "reject_reasons"

    payment_id: Mapped[int] = mapped_column(primary_key=True)
    reason: Mapped[str] = mapped_column(String(500))


class SupportMessage(Base):
    __tablename__ = "support_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger)
    text: Mapped[str | None] = mapped_column(String(4096))  # متن یا کپشن عکس
    photo_file_id: Mapped[str | None] = mapped_column(String(200))
    answered: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SupportRead(Base):  # پیام‌هایی که ادمین دیده است
    __tablename__ = "support_reads"

    message_id: Mapped[int] = mapped_column(primary_key=True)


MAX_UNREAD = 3
support_lock = asyncio.Lock()  # تا چند پیام همزمان از سقف رد نشوند


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_user(telegram_id: int) -> User | None:
    async with Session() as session:
        return await session.scalar(select(User).where(User.telegram_id == telegram_id))


user_lock = asyncio.Lock()  # تا دو نفر همزمان آخرین جا را نگیرند


async def get_stats() -> tuple[int, int, int]:
    """ثبت‌نام‌شده، پرداخت تأییدشده، جای خالی"""
    async with Session() as session:
        registered = await session.scalar(select(func.count()).select_from(User))
        paid = await session.scalar(
            select(func.count()).select_from(User).where(User.code.is_not(None)))
    return registered, paid, max(CAPACITY - paid, 0)


async def create_user(**data) -> bool:
    """اگر ظرفیت پر باشد False برمی‌گرداند."""
    async with user_lock:
        if (await get_stats())[2] == 0:
            return False
        async with Session() as session:
            session.add(User(**data))
            await session.commit()
        return True


async def create_payment(**data) -> Payment:
    async with Session() as session:
        payment = Payment(**data)
        session.add(payment)
        await session.commit()
        return payment


async def get_payments(telegram_id: int | None = None, status: str | None = None):
    query = select(Payment).order_by(Payment.id)
    if telegram_id is not None:
        query = query.where(Payment.telegram_id == telegram_id)
    if status:
        query = query.where(Payment.status == status)
    async with Session() as session:
        return (await session.scalars(query)).all()


async def review_payment(payment_id: int, approve: bool, reason: str | None = None):
    """رسید را تأیید یا رد می‌کند. اگر قبلاً بررسی شده باشد None برمی‌گرداند."""
    for _ in range(5):  # اگر کد تصادفی تکراری بود دوباره تلاش کن
        async with Session() as session:
            telegram_id = await session.scalar(
                update(Payment)
                .where(Payment.id == payment_id, Payment.status == "pending")
                .values(status="approved" if approve else "rejected")
                .returning(Payment.telegram_id)
            )
            if telegram_id is None:
                return None
            if reason:
                session.add(RejectReason(payment_id=payment_id, reason=reason))
            user = await session.scalar(select(User).where(User.telegram_id == telegram_id))
            if approve and user.code is None:
                user.code = secrets.randbelow(900_000) + 100_000  # عدد ۶ رقمی
            try:
                await session.commit()
            except IntegrityError:
                continue
            return telegram_id, user.code
    raise RuntimeError("could not generate a unique code")


async def get_reasons() -> dict[int, str]:
    async with Session() as session:
        rows = await session.scalars(select(RejectReason))
        return {row.payment_id: row.reason for row in rows}


async def add_support_message(**data) -> bool:
    """اگر کاربر به سقف پیام خوانده‌نشده رسیده باشد False برمی‌گرداند."""
    async with support_lock, Session() as session:
        unread = await session.scalar(
            select(func.count())
            .select_from(SupportMessage)
            .where(SupportMessage.telegram_id == data["telegram_id"],
                   SupportMessage.id.not_in(select(SupportRead.message_id)))
        )
        if unread >= MAX_UNREAD:
            return False
        session.add(SupportMessage(**data))
        await session.commit()
        return True


async def get_support_messages(limit: int = 20):
    """اول خوانده‌نشده‌ها، بعد بی‌پاسخ‌ها و بعد جدیدترین‌ها."""
    query = (select(SupportMessage)
             .outerjoin(SupportRead, SupportRead.message_id == SupportMessage.id)
             .order_by(SupportRead.message_id.is_not(None),
                       SupportMessage.answered, SupportMessage.id.desc())
             .limit(limit))
    async with Session() as session:
        return (await session.scalars(query)).all()


async def mark_read(message_id: int) -> None:
    async with Session() as session:
        await session.merge(SupportRead(message_id=message_id))
        await session.commit()


async def mark_answered(telegram_id: int) -> None:
    async with Session() as session:
        await session.execute(update(SupportMessage)
                              .where(SupportMessage.telegram_id == telegram_id)
                              .values(answered=True))
        await session.commit()