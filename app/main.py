import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.types import BotCommand

from app.admin import router as admin_router
from app.config import BOT_TOKEN, PROXY_URL
from app.database import init_db
from app.handlers import router
from app.join import require_join
from app.payments import router as payments_router
from app.support import router as support_router
from app.texts import DESCRIPTION


async def main():
    logging.basicConfig(level=logging.INFO)
    await init_db()

    session = AiohttpSession(proxy=PROXY_URL) if PROXY_URL else None
    bot = Bot(token=BOT_TOKEN, session=session)
    dp = Dispatcher()
    dp.message.outer_middleware(require_join)
    dp.callback_query.outer_middleware(require_join)
    dp.include_router(admin_router)  # باید قبل از router اصلی باشد
    dp.include_router(support_router)
    dp.include_router(payments_router)
    dp.include_router(router)

    await bot.set_my_description(DESCRIPTION)
    await bot.set_my_commands([
        BotCommand(command="start", description="شروع و نمایش منو"),
        BotCommand(command="cancel", description="لغو عملیات"),
    ])
    await dp.start_polling(bot)  # مدام از تلگرام پیام‌های جدید را می‌گیرد


if __name__ == "__main__":
    asyncio.run(main())