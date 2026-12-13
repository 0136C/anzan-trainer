import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram_dialog import setup_dialogs
from dotenv import load_dotenv

from src.bot.dialogs import anzan_dialog
from src.bot.handlers import router
from src.db.database import Database
from src.bot.scheduler import reminder_loop

async def main() -> None:
    load_dotenv()
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("Не задана переменная окружения BOT_TOKEN в файле .env")

    logging.basicConfig(level=logging.INFO)

    db = Database("anzan.db")
    bot = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp["db"] = db
    dp.include_router(router)
    dp.include_router(anzan_dialog)
    setup_dialogs(dp)

    scheduler_task = asyncio.create_task(reminder_loop(bot, db))
    try:
        await dp.start_polling(bot)
    finally:
        scheduler_task.cancel()
        db.close()


if __name__ == "__main__":
    asyncio.run(main())