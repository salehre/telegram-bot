import os

from dotenv import load_dotenv

load_dotenv()  # فایل .env را می‌خواند (مثل Nuxt)

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
PROXY_URL = os.getenv("PROXY_URL") or None
ADMIN_ID = int(os.getenv("ADMIN_ID") or 0)
DATABASE_URL = "sqlite+aiosqlite:///bot.db"
