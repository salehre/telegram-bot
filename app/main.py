import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.types import BotCommand

from app.config import BOT_TOKEN, PROXY_URL
from app.support import router as support_router
from app.texts import DESCRIPTION


async def main():
    logging.basicConfig(level=logging.INFO)

    session = AiohttpSession(proxy=PROXY_URL) if PROXY_URL else None
    bot = Bot(token=BOT_TOKEN, session=session)
    dp = Dispatcher()
    dp.include_router(support_router)

    await bot.set_my_description(DESCRIPTION)
    await bot.set_my_commands([
        BotCommand(command="start", description="شروع گفتگو"),
    ])
    await dp.start_polling(bot)  # مدام از تلگرام پیام‌های جدید را می‌گیرد


if __name__ == "__main__":
    asyncio.run(main())