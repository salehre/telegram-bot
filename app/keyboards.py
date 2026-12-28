from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)


def button(text: str, data: str, style: str) -> InlineKeyboardButton:
    # style: "primary" آبی، "success" سبز، "danger" قرمز
    return InlineKeyboardButton(text=text, callback_data=data, style=style)


def main_menu(registered: bool) -> InlineKeyboardMarkup:
    if registered:
        first = button("💳 پرداخت", "pay", "success")
    else:
        first = button("📝 ثبت‌نام", "register", "success")
    return InlineKeyboardMarkup(
        inline_keyboard=[  # هر لیست داخلی یک ردیف است
            [first],
            [button("👤 مشخصات من", "profile", "primary")],
            [
                button("📚 راهنما", "help", "primary"),
                button("🎧 پشتیبانی", "support", "danger"),
            ],
        ]
    )


contact_kb = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text="📱 ارسال شماره من", request_contact=True, style="primary")]],
    resize_keyboard=True,
    one_time_keyboard=True,
)