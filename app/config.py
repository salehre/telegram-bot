import os

from dotenv import load_dotenv

load_dotenv()  # فایل .env را می‌خواند (مثل Nuxt)

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
PROXY_URL = os.getenv("PROXY_URL") or None
DATABASE_URL = "sqlite+aiosqlite:///bot.db"
