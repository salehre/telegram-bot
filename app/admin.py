from io import BytesIO

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from openpyxl import Workbook
from openpyxl.styles import Font

from app import database as db
from app import keyboards as kb
from app.config import ADMIN_ID, MULTI_PLAN
from app.payments import STATUS, send_to_admin

router = Router()
# فقط ادمین و فقط در چت خصوصی
router.message.filter(F.chat.type == "private", F.from_user.id == ADMIN_ID)


def build_excel(rows) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "کاربران"
    sheet.sheet_view.rightToLeft = True
    sheet.append(["نام", "موبایل", "کد ملی", "آیدی تلگرام", "پلن", "مبلغ (تومان)",
                  "وضعیت", "کد اختصاصی"])
    for row in rows:
        sheet.append(row)
        sheet.cell(row=sheet.max_row, column=1).data_type = "s"  # نام فرمول اجرا نکند
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for column, width in zip("ABCDEFGH", (30, 16, 16, 16, 24, 16, 20, 16)):
        sheet.column_dimensions[column].width = width
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


async def excel_rows() -> list:
    """هر سفارش یک ردیف؛ کاربر بدون سفارش هم یک ردیف دارد."""
    plans = {p.id: p.title for p in await db.fetch(db.Plan)}
    orders = await db.fetch(db.Order)
    rows = []
    for u in await db.fetch(db.User):
        base = [u.full_name, u.mobile, u.national_code, u.telegram_id]
        mine = [o for o in orders if o.telegram_id == u.telegram_id]
        rows += [base + [plans[o.plan_id], o.amount, STATUS[o.status], o.code] for o in mine]
        if not mine:
            rows.append(base)
    return rows


@router.message(CommandStart())
async def admin_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("🛠 پنل ادمین", reply_markup=kb.admin_menu)


@router.message(Command("cancel"))
async def admin_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("لغو شد.", reply_markup=kb.admin_menu)


@router.message(F.text == kb.USER_MENU)
async def user_menu(message: Message, state: FSMContext):
    await state.clear()
    registered = await db.get_user(message.from_user.id) is not None
    await message.answer("منوی کاربر (برای برگشت /start بزنید)",
                         reply_markup=kb.main_menu(registered))


@router.message(F.text == kb.ADMIN_RECEIPTS)
async def receipts(message: Message, state: FSMContext):
    await state.clear()
    orders = await db.fetch(db.Order, db.Order.status != "awaiting")
    if not orders:
        await message.answer("هنوز رسیدی ارسال نشده است.")
        return
    orders.sort(key=lambda o: (o.status != "pending", o.id if o.status == "pending" else -o.id))
    icons = {"pending": "⏳", "approved": "✅", "rejected": "❌"}
    rows = []
    for o in orders[:30]:
        user = await db.get_user(o.telegram_id)
        rows.append([InlineKeyboardButton(text=f"{icons[o.status]} {user.full_name} - {o.amount:,}",
                                          callback_data=f"view:{o.id}")])
    await message.answer("برای دیدن رسید، روی نام بزنید:",
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("view:"), F.from_user.id == ADMIN_ID)
async def view_receipt(callback: CallbackQuery, bot: Bot):
    await callback.answer()
    order = await db.get(db.Order, int(callback.data.split(":")[1]))
    if order and order.receipt:
        await send_to_admin(bot, order)


@router.message(F.text == kb.STATS)
async def stats(message: Message, state: FSMContext):
    await state.clear()
    users = len(await db.fetch(db.User))
    await message.answer(f"👥 ثبت‌نام‌شده‌ها: {users:,}")
    for plan in await db.fetch(db.Plan, db.Plan.active):
        approved, pending = await db.plan_stats(plan.id)
        remaining = max(plan.capacity - approved, 0)
        await message.answer(f"📈 {plan.title}\nظرفیت: {plan.capacity:,}\nتأییدشده: {approved:,}\n"
                             f"در انتظار: {pending:,}\nجای خالی: {remaining:,}")
        # متن آماده کانال
        await message.answer(
            f"🔥 {plan.title}: {approved:,} شرکت‌کننده و فقط {remaining:,} جای خالی!" if remaining
            else f"⛔️ ظرفیت {plan.title} تکمیل شد.")


def multi_plan(_) -> bool:  # فیلتر امکانات فاز بعد
    return MULTI_PLAN


def plan_view(plan) -> tuple[str, InlineKeyboardMarkup]:
    text = (f"#{plan.id} {plan.title}\n💰 {plan.price:,} تومان | ظرفیت {plan.capacity:,}\n"
            f"{'🟢 فعال' if plan.active else '🔴 غیرفعال'}")
    button = InlineKeyboardButton(
        text="غیرفعال کن" if plan.active else "فعال کن",
        style="danger" if plan.active else "success", callback_data=f"toggle:{plan.id}")
    return text, InlineKeyboardMarkup(inline_keyboard=[[button]])


@router.message(F.text == kb.PLANS, multi_plan)
async def plans(message: Message, state: FSMContext):
    await state.clear()
    for plan in await db.fetch(db.Plan):
        text, markup = plan_view(plan)
        await message.answer(text, reply_markup=markup)
    await message.answer("برای ساخت پلن جدید این‌طور بفرستید:\n"
                         "/addplan عنوان | قیمت به تومان | ظرفیت")


@router.message(Command("addplan"), multi_plan)
async def add_plan(message: Message, command: CommandObject):
    parts = [p.strip() for p in (command.args or "").split("|")]
    if len(parts) != 3 or not parts[0] or len(parts[0]) > 60 \
            or not all(p.isdecimal() and int(p) > 0 for p in parts[1:]):
        await message.answer("مثال: /addplan قرعه‌کشی نوروز | 500000 | 200")
        return
    plan = await db.add(db.Plan(title=parts[0], price=int(parts[1]), capacity=int(parts[2])))
    text, markup = plan_view(plan)
    await message.answer(text, reply_markup=markup)


@router.callback_query(F.data.startswith("toggle:"), F.from_user.id == ADMIN_ID)
async def toggle_plan(callback: CallbackQuery):
    async with db.Session() as session:
        plan = await session.get(db.Plan, int(callback.data.split(":")[1]))
        plan.active = not plan.active
        await session.commit()
    await callback.answer()
    text, markup = plan_view(plan)
    await callback.message.edit_text(text, reply_markup=markup)


@router.message(F.text == kb.EXPORT)
@router.message(Command("export"))
async def export(message: Message):
    file = BufferedInputFile(build_excel(await excel_rows()), filename="users.xlsx")
    await message.answer_document(file, caption=f"تعداد کاربران: {len(await db.fetch(db.User))}")