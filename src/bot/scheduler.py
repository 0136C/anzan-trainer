import asyncio
import logging
from datetime import datetime, timedelta, timezone

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from src.db.database import Database

logger = logging.getLogger(__name__)

REMINDER_KB = InlineKeyboardMarkup(
    inline_keyboard=[
        [
            InlineKeyboardButton(text="🚀 В меню", callback_data="rem_open_menu"),
            InlineKeyboardButton(text="✅ Прочитано", callback_data="rem_dismiss"),
        ]
    ]
)


async def reminder_loop(bot: Bot, db: Database, check_interval_sec: int = 30) -> None:
    """Фоновый цикл отправки ежедневных напоминаний с автозаменой старого сообщения."""
    while True:
        try:
            now_utc = datetime.now(timezone.utc)
            users = db.get_users_with_reminders()

            for user in users:
                local_now = now_utc + timedelta(hours=user["timezone_offset"])
                current_hm = local_now.strftime("%H:%M")
                today_str = local_now.strftime("%Y-%m-%d")

                if (
                    current_hm == user["reminder_time"]
                    and user["last_reminder_date"] != today_str
                ):
                    # Если прошлое напоминание осталось нетронутым — удаляем его
                    old_msg_id = user.get("last_reminder_msg_id")
                    if old_msg_id:
                        try:
                            await bot.delete_message(
                                chat_id=user["telegram_id"],
                                message_id=old_msg_id,
                            )
                        except Exception:
                            pass

                    try:
                        sent = await bot.send_message(
                            chat_id=user["telegram_id"],
                            text=(
                                "⏰ <b>Время для тренировки Anzan!</b>\n"
                                "Готовы пройти короткую сессию устного счёта?"
                            ),
                            reply_markup=REMINDER_KB,
                        )
                        db.mark_reminder_sent(
                            user["telegram_id"], today_str, sent.message_id
                        )
                    except Exception as send_err:
                        logger.warning(
                            "Не удалось отправить напоминание пользователю %s: %s",
                            user["telegram_id"],
                            send_err,
                        )
        except Exception as exc:
            logger.error("Ошибка в цикле напоминаний: %s", exc)

        await asyncio.sleep(check_interval_sec)