import os

from dotenv import load_dotenv

load_dotenv()  # فایل .env را می‌خواند (مثل Nuxt)

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
PROXY_URL = os.getenv("PROXY_URL") or None
ADMIN_ID = int(os.getenv("ADMIN_ID") or 0)
DATABASE_URL = "sqlite+aiosqlite:///bot.db"

# مبلغ و کارت‌ها: مقدارهای نمونه را عوض کن
PRICE_TOMAN = 100_000
CARDS = [
    {"bank": "بانک سینا", "number": "6393461057466928", "owner": "محمود الله دادی"},
    {"bank": "بانک تجارت", "number": "5859831875292038", "owner": "محمود الله دادی"},
    {"bank": "بانک ملت", "number": "6104338979506173", "owner": "محمود الله دادی"},
]