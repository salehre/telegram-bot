import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import CommandStart
from aiogram.types import Message, ReplyKeyboardRemove

from app.config import ADMIN_ID

logger = logging.getLogger(__name__)
router = Router()
router.message.filter(F.chat.type == "private")
reply_targets: dict[int, int] = {}


@router.message(CommandStart(), F.from_user.id == ADMIN_ID)
async def admin_start(message: Message):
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


@router.message(F.from_user.id == ADMIN_ID, F.reply_to_message)
async def send_reply(message: Message, bot: Bot):
    replied_message = message.reply_to_message
    if replied_message is None:
        await message.answer("برای پاسخ، روی پیام کاربر Reply کنید.")
        return

    user_id = reply_targets.get(replied_message.message_id)
    if user_id is None:
        await message.answer("این پیام کاربر برای پاسخ‌گویی پیدا نشد؛ روی پیام کپی‌شدهٔ کاربر Reply کنید.")
        return

    try:
        await bot.send_message(user_id, "💬 پاسخ ادمین:")
        await message.copy_to(user_id)
    except TelegramAPIError:
        logger.exception("Could not send admin reply to user %s", user_id)
        await message.answer("❌ پاسخ ارسال نشد. ممکن است کاربر ربات را مسدود کرده باشد.")
        return

    await message.answer("✅ پاسخ به کاربر ارسال شد.")


@router.message(F.from_user.id != ADMIN_ID)
async def receive_user_message(message: Message, bot: Bot):
    user = message.from_user
    username = f" (@{user.username})" if user.username else ""

    try:
        await bot.send_message(
            ADMIN_ID,
            f"📩 پیام جدید از {user.full_name}{username}\n"
            f"شناسه کاربر: {user.id}",
        )
        copied_message = await message.copy_to(ADMIN_ID)
        reply_targets[copied_message.message_id] = user.id
    except TelegramAPIError:
        logger.exception("Could not deliver message from user %s to admin", user.id)
        await message.answer("❌ ارسال پیام با مشکل روبه‌رو شد. لطفاً دوباره تلاش کنید.")
        return

    await message.answer("✅ پیامت به دانیالت رسید.")
