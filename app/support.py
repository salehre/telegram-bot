import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    ReplyKeyboardRemove,
)

from app.config import ADMIN_ID

logger = logging.getLogger(__name__)
router = Router()
router.message.filter(F.chat.type == "private")


class Messenger(StatesGroup):
    reply = State()


@router.message(CommandStart(), F.from_user.id == ADMIN_ID)
async def admin_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "پنل پیام‌رسان آماده است. پیام‌های کاربران در همین گفتگو نمایش داده می‌شوند.",
        reply_markup=ReplyKeyboardRemove(),
    )


@router.message(CommandStart())
async def user_start(message: Message):
    await message.answer(
        f"سلام دختر قشنگم\n"
        "هرچی میخوای بگو کیرت همیشه منتظر حرف زدن باتوعه",
        reply_markup=ReplyKeyboardRemove(),
    )


@router.message(Command("cancel"), F.from_user.id == ADMIN_ID)
async def cancel_reply(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("پاسخ لغو شد.")


@router.callback_query(F.data.startswith("reply:"), F.from_user.id == ADMIN_ID)
async def start_reply(callback: CallbackQuery, state: FSMContext):
    try:
        user_id = int(callback.data.split(":", maxsplit=1)[1])
    except (ValueError, IndexError):
        await callback.answer("شناسه کاربر معتبر نیست.", show_alert=True)
        return

    await callback.answer()
    await state.set_state(Messenger.reply)
    await state.update_data(reply_to=user_id)
    await callback.message.answer("پاسخ خود را بفرستید؛ برای لغو /cancel را بزنید.")


@router.message(Messenger.reply, F.from_user.id == ADMIN_ID)
async def send_reply(message: Message, state: FSMContext, bot: Bot):
    user_id = (await state.get_data())["reply_to"]
    try:
        await bot.send_message(user_id, "💬 پاسخ ادمین:")
        await message.copy_to(user_id)
    except TelegramAPIError:
        logger.exception("Could not send admin reply to user %s", user_id)
        await message.answer("❌ پاسخ ارسال نشد. ممکن است کاربر ربات را مسدود کرده باشد.")
        return

    await state.clear()
    await message.answer("✅ پاسخ به کاربر ارسال شد.")


@router.message(F.from_user.id != ADMIN_ID)
async def receive_user_message(message: Message, bot: Bot):
    user = message.from_user
    username = f" (@{user.username})" if user.username else ""
    markup = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="✍️ پاسخ به کاربر",
            callback_data=f"reply:{user.id}",
        )
    ]])

    try:
        await bot.send_message(
            ADMIN_ID,
            f"📩 پیام جدید از {user.full_name}{username}\n"
            f"شناسه کاربر: {user.id}",
            reply_markup=markup,
        )
        await message.copy_to(ADMIN_ID)
    except TelegramAPIError:
        logger.exception("Could not deliver message from user %s to admin", user.id)
        await message.answer("❌ ارسال پیام با مشکل روبه‌رو شد. لطفاً دوباره تلاش کنید.")
        return

    await message.answer("✅ پیامت به دانیالت رسید.")
