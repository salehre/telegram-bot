from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

from app.config import MULTI_PLAN

# متن دکمه‌ها یک‌جا تعریف شده تا در handlers هم همین‌ها استفاده شوند
REGISTER = "📝 ثبت‌نام"
PAY = "💳 واریز"
TRACK = "🔎 پیگیری واریز"
CODES = "🎫 کدهای من"
SUPPORT = "🎧 پشتیبانی"
HELP = "📚 راهنما"


USER_BUTTONS = {REGISTER, PAY, TRACK, CODES, SUPPORT, HELP}


def button(text: str, **options) -> KeyboardButton:
    return KeyboardButton(text=text, style="primary", **options)


def main_menu(registered: bool) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [button(PAY if registered else REGISTER)],
            [button(TRACK), button(CODES), button(SUPPORT)],
            [button(HELP)],
        ],
        resize_keyboard=True,  # دکمه‌ها کوچک و جمع‌وجور
        is_persistent=True,
    )


contact_kb = ReplyKeyboardMarkup(
    keyboard=[[button("📱 ارسال شماره من", request_contact=True)]],
    resize_keyboard=True,
    one_time_keyboard=True,
)


ADMIN_RECEIPTS = "📥 رسیدها"
EXPORT = "📊 خروجی اکسل"
USER_MENU = "👤 منوی کاربر"
STATS = "📈 آمار"
PLANS = "🗂 پلن‌ها"
ADMIN_SUPPORT = "📨 پیام‌های پشتیبانی"

admin_menu = ReplyKeyboardMarkup(
    keyboard=[[button(ADMIN_RECEIPTS), button(ADMIN_SUPPORT)], [button(STATS), button(EXPORT)], ([button(PLANS)] if MULTI_PLAN else []) + [button(USER_MENU)]],
    resize_keyboard=True,
    is_persistent=True,
)