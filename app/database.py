import asyncio
import secrets
from datetime import datetime

from sqlalchemy import BigInteger, String, UniqueConstraint, func, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.config import CAPACITY, DATABASE_URL, MULTI_PLAN, PRICE_TOMAN

engine = create_async_engine(DATABASE_URL)
Session = async_sessionmaker(engine, expire_on_commit=False)
order_lock = asyncio.Lock()  # تغییر سفارش‌ها یکی‌یکی انجام شود
support_lock = asyncio.Lock()
MAX_UNREAD = 3


class Base(DeclarativeBase):
    pass


class User(Base):  # فقط هویت کاربر
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    full_name: Mapped[str] = mapped_column(String(100))
    mobile: Mapped[str] = mapped_column(String(11))
    national_code: Mapped[str] = mapped_column(String(10), unique=True)


class Plan(Base):  # هر قرعه‌کشی
    __tablename__ = "plans"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(100))
    price: Mapped[int]  # تومان
    capacity: Mapped[int]
    active: Mapped[bool] = mapped_column(default=True)


class Order(Base):  # شرکت یک کاربر در یک پلن
    __tablename__ = "orders"
    __table_args__ = (UniqueConstraint("telegram_id", "plan_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger)
    plan_id: Mapped[int]
    amount: Mapped[int] = mapped_column(unique=True)  # مبلغ یکتا در کل ربات
    status: Mapped[str] = mapped_column(String(10), default="awaiting")
    receipt: Mapped[str | None] = mapped_column(String(1000))
    reject_reason: Mapped[str | None] = mapped_column(String(500))
    code: Mapped[int | None] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SupportMessage(Base):
    __tablename__ = "support_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger)
    text: Mapped[str | None] = mapped_column(String(4096))
    photo_file_id: Mapped[str | None] = mapped_column(String(200))
    answered: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SupportRead(Base):
    __tablename__ = "support_reads"

    message_id: Mapped[int] = mapped_column(primary_key=True)


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with Session() as session:  # اولین پلن از روی config
        if not await session.scalar(select(func.count()).select_from(Plan)):
            session.add(Plan(title="قرعه‌کشی اول", price=PRICE_TOMAN, capacity=CAPACITY))
            await session.commit()
        elif not MULTI_PLAN:  # تا وقتی تک‌پلنی هستیم، config مرجع است
            plan = await session.scalar(select(Plan).order_by(Plan.id).limit(1))
            plan.price, plan.capacity = PRICE_TOMAN, CAPACITY
            await session.commit()


# ---------- عمومی ----------

async def fetch(model, *where) -> list:
    async with Session() as session:
        return list(await session.scalars(select(model).where(*where).order_by(model.id)))


async def add(row):
    async with Session() as session:
        session.add(row)
        await session.commit()
    return row


async def get(model, id_: int):
    async with Session() as session:
        return await session.get(model, id_)


async def get_user(telegram_id: int) -> User | None:
    rows = await fetch(User, User.telegram_id == telegram_id)
    return rows[0] if rows else None


async def create_user(**data) -> None:
    await add(User(**data))


# ---------- سفارش‌ها ----------

async def plan_stats(plan_id: int) -> tuple[int, int]:
    """(تأییدشده، در انتظار)"""
    orders = await fetch(Order, Order.plan_id == plan_id)
    return (sum(o.status == "approved" for o in orders),
            sum(o.status == "pending" for o in orders))


async def get_or_create_order(telegram_id: int, plan_id: int) -> tuple[Order | None, str | None]:
    """سفارش را برمی‌گرداند، یا دلیل اینکه نمی‌شود واریز کرد."""
    async with order_lock:
        plan = await get(Plan, plan_id)
        found = await fetch(Order, Order.telegram_id == telegram_id, Order.plan_id == plan_id)
        order = found[0] if found else None
        if order and order.status == "approved":
            return None, f"شما در این قرعه‌کشی شرکت کرده‌اید. کد شما: {order.code}"
        if order and order.status == "pending":
            return None, "pending"
        approved, pending = await plan_stats(plan_id)
        if not plan.active or approved + pending >= plan.capacity:
            return None, "ظرفیت این قرعه‌کشی تکمیل یا بسته شده است. لطفاً واریز نکنید."
        if order is None:
            # اولین مبلغ آزاد بعد از قیمت پلن
            used = {o.amount for o in await fetch(Order, Order.amount > plan.price)}
            amount = plan.price + 1
            while amount in used:
                amount += 1
            order = await add(Order(telegram_id=telegram_id, plan_id=plan_id, amount=amount))
        return order, None


async def submit_receipt(order_id: int, receipt: str) -> Order | None:
    async with order_lock, Session() as session:
        order = await session.get(Order, order_id)
        if order.status not in ("awaiting", "rejected"):
            return None
        order.status, order.receipt, order.reject_reason = "pending", receipt, None
        await session.commit()
        return order


async def review_order(order_id: int, approve: bool, reason: str | None = None):
    """سفارش بررسی‌شده، یا "full" یا None (قبلاً بررسی شده)."""
    async with order_lock, Session() as session:
        order = await session.get(Order, order_id)
        if order is None or order.status != "pending":
            return None
        if approve:
            plan = await session.get(Plan, order.plan_id)
            if (await plan_stats(plan.id))[0] >= plan.capacity:
                return "full"
            used = {o.code for o in await fetch(Order, Order.code.is_not(None))}
            code = None
            while code is None or code in used:
                code = secrets.randbelow(900_000) + 100_000
            order.status, order.code = "approved", code
        else:
            order.status, order.reject_reason = "rejected", reason
        await session.commit()
        return order


# ---------- پشتیبانی ----------

async def add_support_message(**data) -> bool:
    async with support_lock, Session() as session:
        unread = await session.scalar(
            select(func.count()).select_from(SupportMessage)
            .where(SupportMessage.telegram_id == data["telegram_id"],
                   SupportMessage.id.not_in(select(SupportRead.message_id))))
        if unread >= MAX_UNREAD:
            return False
        session.add(SupportMessage(**data))
        await session.commit()
        return True


async def get_support_messages(limit: int = 20):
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