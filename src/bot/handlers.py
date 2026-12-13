from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message
from aiogram_dialog import DialogManager, ShowMode, StartMode

from src.bot.states import AnzanSG
from src.db.database import Database

router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message, dialog_manager: DialogManager) -> None:
    await dialog_manager.start(
        AnzanSG.menu,
        mode=StartMode.RESET_STACK,
        show_mode=ShowMode.DELETE_AND_SEND,
    )


@router.callback_query(F.data == "rem_dismiss")
async def cb_rem_dismiss(callback: CallbackQuery, db: Database) -> None:
    await callback.answer("Отмечено как прочитанное")
    db.clear_reminder_msg(callback.from_user.id)
    if callback.message:
        try:
            await callback.message.delete()
        except Exception:
            pass


@router.callback_query(F.data == "rem_open_menu")
async def cb_rem_open_menu(
    callback: CallbackQuery, dialog_manager: DialogManager, db: Database
) -> None:
    await callback.answer()
    db.clear_reminder_msg(callback.from_user.id)
    if callback.message:
        try:
            await callback.message.delete()
        except Exception:
            pass
    await dialog_manager.start(
        AnzanSG.menu,
        mode=StartMode.RESET_STACK,
        show_mode=ShowMode.DELETE_AND_SEND,
    )