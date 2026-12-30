from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app import database as db
from app import keyboards as kb
from app.config import ADMIN_ID

router = Router()
router.message.filter(F.chat.type == "private")


class Support(StatesGroup):
    message = State()  # کاربر در حال نوشتن به پشتیبانی
    reply = State()    # ادمین در حال نوشتن جواب


@router.message(F.text == kb.SUPPORT)
async def open_support(message: Message, state: FSMContext):
    await state.set_state(Support.message)
    await message.answer("🎧 پیام خود را بنویسید (متن یا عکس). برای خروج یکی از دکمه‌های منو را بزنید.")


@router.message(Support.message, F.photo)
@router.message(Support.message, F.text, ~F.text.in_(kb.USER_BUTTONS), ~F.text.startswith("/"))
async def save_message(message: Message):
    # فقط ذخیره می‌شود و برای ادمین فرستاده نمی‌شود
    saved = await db.add_support_message(
        telegram_id=message.from_user.id,
        text=message.text or message.caption,
        photo_file_id=message.photo[-1].file_id if message.photo else None,
    )
    if not saved:
        await message.answer(f"⛔️ شما {db.MAX_UNREAD} پیام خوانده‌نشده دارید. "
                             "تا وقتی پشتیبانی آن‌ها را ببیند، پیام جدیدی ثبت نمی‌شود.")
        return
    await message.answer("✅ پیام شما ثبت شد. در اسرع وقت پاسخ می‌دهیم.")


@router.message(F.text == kb.ADMIN_SUPPORT, F.from_user.id == ADMIN_ID)
async def show_messages(message: Message, state: FSMContext, bot: Bot):
    await state.clear()
    items = await db.get_support_messages()
    if not items:
        await message.answer("هنوز پیام پشتیبانی نداریم.")
        return
    # پاسخ‌داده‌نشده‌ها پایین‌تر (جلوی چشم) و به ترتیب زمان
    for item in sorted(items, key=lambda m: (not m.answered, m.id)):
        user = await db.get_user(item.telegram_id)
        name = f"{user.full_name} - {user.mobile}" if user else f"کاربر {item.telegram_id}"
        header = f"{'✅ پاسخ داده شده' if item.answered else '⏳ بی‌پاسخ'} | {name}"
        markup = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
            text="✍️ پاسخ", style="primary", callback_data=f"reply:{item.telegram_id}")]])
        if item.photo_file_id:
            await bot.send_photo(ADMIN_ID, item.photo_file_id, reply_markup=markup,
                                 caption=f"{header}\n\n{item.text or ''}"[:1024])
        else:
            await message.answer(f"{header}\n\n{item.text}"[:4096], reply_markup=markup)
        await db.mark_read(item.id)  # فقط بعد از نمایش موفق


@router.callback_query(F.data.startswith("reply:"), F.from_user.id == ADMIN_ID)
async def ask_reply(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(Support.reply)
    await state.update_data(reply_to=int(callback.data.split(":")[1]))
    await callback.message.answer("جواب را بنویسید (برای لغو /cancel):")


@router.message(Support.reply, F.from_user.id == ADMIN_ID,
                ~F.text.in_(kb.USER_BUTTONS), ~F.text.startswith("/"))
async def to_user(message: Message, state: FSMContext, bot: Bot):
    user_id = (await state.get_data())["reply_to"]
    await state.clear()
    try:
        await bot.send_message(user_id, "🎧 پاسخ پشتیبانی 👇")
        await message.copy_to(user_id)
    except Exception:  # مثلاً کاربر ربات را بلاک کرده
        await message.answer("❌ ارسال نشد.")
        return
    await db.mark_answered(user_id)
    await message.answer("✅ جواب ارسال شد.")