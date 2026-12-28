import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession

from app.config import BOT_TOKEN, PROXY_URL
from app.database import init_db
from app.handlers import router


async def main():
    logging.basicConfig(level=logging.INFO)
    await init_db()

    session = AiohttpSession(proxy=PROXY_URL) if PROXY_URL else None
    bot = Bot(token=BOT_TOKEN, session=session)
    dp = Dispatcher()
    dp.include_router(router)

    await dp.start_polling(bot)  # مدام از تلگرام پیام‌های جدید را می‌گیرد


if __name__ == "__main__":
    asyncio.run(main())
