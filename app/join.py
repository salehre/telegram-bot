import logging
import os

from aiogram import Bot
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app import database as db
from app.config import ADMIN_ID  # با import شدن config، فایل .env هم خوانده می‌شود
from app.keyboards import main_menu

CHANNEL = os.getenv("CHANNEL_USERNAME", "").strip().lstrip("@")  # خالی = غیرفعال

join_kb = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="📢 عضویت در کانال", url=f"https://t.me/{CHANNEL}", style="primary")],
    [InlineKeyboardButton(text="✅ عضو شدم", callback_data="check_join", style="success")],
])


async def is_member(bot: Bot, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(f"@{CHANNEL}", user_id)
    except Exception:  # معمولاً یعنی ربات در کانال ادمین نیست
        logging.exception("membership check failed; is the bot an admin of the channel?")
        return False
    if member.status == "restricted":
        return member.is_member
    return member.status in ("creator", "administrator", "member")


async def require_join(handler, event: Message | CallbackQuery, data: dict):
    """middleware: مثل middleware لاراول، قبل از هر handler اجرا می‌شود."""
    user = event.from_user
    chat = event.chat if isinstance(event, Message) else event.message.chat
    if not CHANNEL or user.id == ADMIN_ID or chat.type != "private":
        return await handler(event, data)

    joined = await is_member(data["bot"], user.id)
    checking = isinstance(event, CallbackQuery) and event.data == "check_join"

    if joined and not checking:
        return await handler(event, data)

    if isinstance(event, Message):
        await event.answer("برای استفاده از ربات، اول در کانال ما عضو شوید 👇", reply_markup=join_kb)
    elif joined:  # دکمه «عضو شدم»
        await event.answer()
        await event.message.delete()
        registered = await db.get_user(user.id) is not None
        await event.message.answer("✅ عضویت تأیید شد. از منوی زیر استفاده کنید:",
                                   reply_markup=main_menu(registered))
    else:
        await event.answer("هنوز عضو کانال نشده‌اید.", show_alert=True)