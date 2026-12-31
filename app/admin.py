from io import BytesIO

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandStart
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
from sqlalchemy import select

from app import database as db
from app import keyboards as kb
from app.config import ADMIN_ID, CAPACITY
from app.database import Session, User
from app.payments import send_to_admin

router = Router()
# فقط ادمین و فقط در چت خصوصی
router.message.filter(F.chat.type == "private", F.from_user.id == ADMIN_ID)


def build_excel(users) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "کاربران"
    sheet.sheet_view.rightToLeft = True

    sheet.append(["ردیف", "نام", "موبایل", "کد ملی", "کد اختصاصی", "آیدی تلگرام", "مبلغ (تومان)"])
    for index, user in enumerate(users, start=1):
        sheet.append([index, user.full_name, user.mobile, user.national_code,
                      user.code, user.telegram_id, user.amount])
        # نام را همیشه متن در نظر بگیر تا چیزی مثل =1+1 فرمول اجرا نشود
        sheet.cell(row=sheet.max_row, column=2).data_type = "s"

    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for column, width in zip("ABCDEFG", (8, 30, 16, 16, 16, 18, 16)):
        sheet.column_dimensions[column].width = width

    buffer = BytesIO()  # فایل در حافظه ساخته می‌شود، نه روی دیسک
    workbook.save(buffer)
    return buffer.getvalue()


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
    payments = list(await db.get_payments())
    if not payments:
        await message.answer("هنوز رسیدی ارسال نشده است.")
        return
    # اول در انتظارها (قدیمی‌ترین بالا)، بعد بقیه از جدید به قدیم
    payments.sort(key=lambda p: (p.status != "pending", p.id if p.status == "pending" else -p.id))
    icons = {"pending": "⏳", "approved": "✅", "rejected": "❌"}
    rows = []
    for p in payments[:30]:
        user = await db.get_user(p.telegram_id)
        rows.append([InlineKeyboardButton(
            text=f"{icons[p.status]} {user.full_name} - {p.amount:,}",
            callback_data=f"view:{p.id}")])
    await message.answer("برای دیدن رسید، روی نام بزنید:",
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("view:"), F.from_user.id == ADMIN_ID)
async def view_receipt(callback: CallbackQuery, bot: Bot):
    await callback.answer()
    payment_id = int(callback.data.split(":")[1])
    for payment in await db.get_payments():
        if payment.id == payment_id:
            await send_to_admin(bot, payment)


@router.message(F.text == kb.STATS)
async def stats(message: Message, state: FSMContext):
    await state.clear()
    registered, paid, remaining = await db.get_stats()
    await message.answer(f"📈 آمار\n\n👥 ظرفیت کل: {CAPACITY:,}\n📝 ثبت‌نام‌شده: {registered:,}\n"
                         f"⏳ رسید در انتظار: {len(await db.get_payments(status='pending')):,}\n"
                         f"✅ پرداخت تأییدشده: {paid:,}\n🪑 جای خالی: {remaining:,}")
    # متن آماده برای فوروارد یا کپی در کانال
    if remaining:
        await message.answer(f"🔥 تا این لحظه {paid:,} نفر در قرعه‌کشی شرکت کرده‌اند.\n"
                             f"⏳ فقط {remaining:,} جای خالی باقی مانده است!")
    else:
        await message.answer("⛔️ ظرفیت ثبت‌نام تکمیل شد. از همراهی شما سپاسگزاریم.")


@router.message(F.text == kb.EXPORT)
@router.message(Command("export"))
async def export(message: Message):
    async with Session() as session:
        users = (await session.scalars(select(User).order_by(User.id))).all()
    file = BufferedInputFile(build_excel(users), filename="users.xlsx")
    await message.answer_document(file, caption=f"تعداد کاربران: {len(users)}")