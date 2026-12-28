from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

# دکمه پایین صفحه برای ارسال شماره خود کاربر
contact_kb = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text="📱 ارسال شماره من", request_contact=True)]],
    resize_keyboard=True,
    one_time_keyboard=True,
)

# دکمه زیر پیام
pay_kb = InlineKeyboardMarkup(
    inline_keyboard=[[InlineKeyboardButton(text="💳 پرداخت", callback_data="pay")]]
)
