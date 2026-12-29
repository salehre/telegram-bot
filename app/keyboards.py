from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

# متن دکمه‌ها یک‌جا تعریف شده تا در handlers هم همین‌ها استفاده شوند
REGISTER = "📝 ثبت‌نام"
PAY = "💳 واریز"
TRACK = "🔎 پیگیری واریز"
CODES = "🎫 کدهای من"
RECEIPTS = "🧾 رسیدهای من"
HELP = "📚 راهنما"


def button(text: str, **options) -> KeyboardButton:
    return KeyboardButton(text=text, style="primary", **options)


def main_menu(registered: bool) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [button(PAY if registered else REGISTER)],
            [button(TRACK), button(CODES), button(RECEIPTS)],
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

admin_menu = ReplyKeyboardMarkup(
    keyboard=[[button(ADMIN_RECEIPTS)], [button(EXPORT), button(USER_MENU)]],
    resize_keyboard=True,
    is_persistent=True,
)