import os

from dotenv import load_dotenv

load_dotenv()  # فایل .env را می‌خواند (مثل Nuxt)

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
PROXY_URL = os.getenv("PROXY_URL") or None
ADMIN_ID = int(os.getenv("ADMIN_ID") or 0)
DATABASE_URL = "sqlite+aiosqlite:///bot.db"
CAPACITY = 2  # ظرفیت کل ثبت‌نام
MULTI_PLAN = False  # فاز بعد: چند قرعه‌کشی همزمان

# مبلغ (نمونه است، عوضش کن) و کارت مقصد
PRICE_TOMAN = 485_000
CARD = {"bank": "بانک سینا", "number": "6393461057466928", "owner": "محمود الله دادی"}