import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from .config import BOT_TOKEN, GEMINI_API_KEY
from .db import DB
from .gemini import Gemini
from .handlers import router


async def main():
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)
    if not BOT_TOKEN or not GEMINI_API_KEY:
        sys.exit("Заповни BOT_TOKEN і GEMINI_API_KEY у файлі .env (див. .env.example)")

    db = DB()
    await db.connect()
    gemini = Gemini()
    await gemini.resolve_model()

    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(db=db, gemini=gemini)  # db і gemini потрапляють у хендлери як аргументи
    dp.include_router(router)
    try:
        await dp.start_polling(bot)
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
