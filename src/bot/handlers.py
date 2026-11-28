import time

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from src.bot.keyboards import (
    back_to_menu_kb,
    levels_kb,
    main_menu_kb,
    numpad_kb,
    recommendation_kb,
)
from src.bot.states import TrainingStates
from src.core.analytics import (
    TaskResult,
    calculate_session_summary,
    evaluate_level_recommendation,
)
from src.core.generator import check_answer, generate_session_tasks
from src.db.database import Database

router = Router()


def _format_task_text(
    expression: str,
    idx: int,
    total: int,
    current_input: str,
    feedback: str = "",
) -> str:
    prefix = f"{feedback}\n\n" if feedback else ""
    display_input = current_input if current_input else "—"
    return (
        f"{prefix}Задание {idx + 1} из {total}\n\n"
        f"🧮 <b>{expression} = ?</b>\n\n"
        f"Ваш ответ: <code>{display_input}</code>"
    )


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, db: Database) -> None:
    await state.clear()
    user = db.get_or_create_user(message.from_user.id)
    await message.answer(
        f"Привет! Это <b>Anzan Trainer</b> — тренажёр быстрого устного счёта.\n"
        f"Текущий уровень сложности: <b>{user.current_level}</b>.",
        reply_markup=main_menu_kb(),
    )


@router.callback_query(F.data == "menu:main")
async def cb_main_menu(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await state.clear()
    user = db.get_or_create_user(callback.from_user.id)
    await callback.message.edit_text(
        f"<b>Главное меню</b>\nТекущий уровень сложности: <b>{user.current_level}</b>.",
        reply_markup=main_menu_kb(),
    )
    await callback.answer()


@router.callback_query(F.data == "menu:settings")
async def cb_settings(callback: CallbackQuery, db: Database) -> None:
    user = db.get_or_create_user(callback.from_user.id)
    await callback.message.edit_text(
        "Выберите уровень сложности (1 — самый простой, 5 — многошаговый счёт):",
        reply_markup=levels_kb(user.current_level),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("level:"))
async def cb_set_level(callback: CallbackQuery, db: Database) -> None:
    level = int(callback.data.split(":")[1])
    db.update_user_level(callback.from_user.id, level)
    await callback.message.edit_text(
        f"Уровень сложности обновлён: <b>{level}</b>.",
        reply_markup=main_menu_kb(),
    )
    await callback.answer("Уровень сохранён")


@router.callback_query(F.data == "menu:stats")
async def cb_stats(callback: CallbackQuery, db: Database) -> None:
    stats = db.get_user_stats(callback.from_user.id)
    text = (
        "📊 <b>Ваша статистика</b>\n\n"
        f"Текущий уровень: <b>{stats.current_level}</b>\n"
        f"Проведено тренировок: <b>{stats.total_sessions}</b>\n"
        f"Всего решено заданий: <b>{stats.total_tasks}</b>\n"
        f"Средняя точность: <b>{stats.avg_accuracy}%</b>\n"
        f"Среднее время ответа: <b>{stats.avg_time_sec} с</b>"
    )
    await callback.message.edit_text(text, reply_markup=back_to_menu_kb())
    await callback.answer()


@router.callback_query(F.data == "menu:history")
async def cb_history(callback: CallbackQuery, db: Database) -> None:
    history = db.get_user_history(callback.from_user.id, limit=5)
    if not history:
        text = "📜 <b>История тренировок</b>\n\nВы ещё не завершили ни одной тренировки."
    else:
        lines = ["📜 <b>Последние тренировки</b>\n"]
        for rec in history:
            date_str = rec.created_at[:10]
            lines.append(
                f"• {date_str} | Ур. {rec.level} | "
                f"{rec.correct_answers}/{rec.total_tasks} ({rec.accuracy_percent}%) | "
                f"{rec.avg_time_sec} с"
            )
        text = "\n".join(lines)

    await callback.message.edit_text(text, reply_markup=back_to_menu_kb())
    await callback.answer()


@router.callback_query(F.data == "menu:train")
async def cb_start_training(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    user = db.get_or_create_user(callback.from_user.id)
    tasks = generate_session_tasks(level=user.current_level, count=user.tasks_per_session)

    await state.set_state(TrainingStates.solving)
    await state.update_data(
        level=user.current_level,
        tasks=[{"expression": t.expression, "answer": t.answer} for t in tasks],
        current_idx=0,
        results=[],
        current_input="",
        task_start_time=time.monotonic(),
        bot_message_id=callback.message.message_id,
    )

    first = tasks[0]
    await callback.message.edit_text(
        _format_task_text(first.expression, 0, len(tasks), ""),
        reply_markup=numpad_kb(),
    )
    await callback.answer()


async def _process_submitted_answer(
    user_id: int,
    user_input: str,
    state: FSMContext,
    db: Database,
    message: Message,
) -> None:
    data = await state.get_data()
    tasks = data["tasks"]
    idx = data["current_idx"]
    results = data["results"]
    bot_message_id = data["bot_message_id"]
    elapsed = time.monotonic() - data["task_start_time"]

    current_task = tasks[idx]
    is_correct = check_answer(user_input, current_task["answer"])
    results.append({"is_correct": is_correct, "time_spent": elapsed})

    if is_correct:
        feedback = f"✅ Верно! ({current_task['expression']} = {current_task['answer']})"
    else:
        feedback = (
            f"❌ Ошибка. {current_task['expression']} = {current_task['answer']} "
            f"(вы ввели: {user_input})"
        )

    next_idx = idx + 1

    if next_idx < len(tasks):
        await state.update_data(
            current_idx=next_idx,
            results=results,
            current_input="",
            task_start_time=time.monotonic(),
        )
        next_task = tasks[next_idx]
        text = _format_task_text(next_task["expression"], next_idx, len(tasks), "", feedback)
        await message.bot.edit_message_text(
            chat_id=message.chat.id,
            message_id=bot_message_id,
            text=text,
            reply_markup=numpad_kb(),
        )
        return

    # Сессия завершена
    await state.clear()
    task_results = [TaskResult(r["is_correct"], r["time_spent"]) for r in results]
    summary = calculate_session_summary(task_results)

    level = data["level"]
    db.save_session(user_id, level=level, summary=summary)
    recent = db.get_recent_sessions_for_level(user_id, level=level, limit=3)
    rec = evaluate_level_recommendation(current_level=level, recent_sessions=recent)

    summary_text = (
        f"{feedback}\n\n"
        f"🏁 <b>Тренировка завершена!</b>\n"
        f"Уровень: <b>{level}</b>\n"
        f"Заданий: <b>{summary.total_tasks}</b>\n"
        f"Правильных: <b>{summary.correct_answers}</b>\n"
        f"Точность: <b>{summary.accuracy_percent}%</b>\n"
        f"Среднее время: <b>{summary.avg_time_sec} с</b>"
    )

    if rec is not None:
        summary_text += f"\n\n💡 {rec.message}"
        kb = recommendation_kb(rec.recommended_level)
    else:
        kb = back_to_menu_kb()

    await message.bot.edit_message_text(
        chat_id=message.chat.id,
        message_id=bot_message_id,
        text=summary_text,
        reply_markup=kb,
    )


@router.callback_query(TrainingStates.solving, F.data.startswith("num:"))
async def cb_numpad(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    action = callback.data.split(":")[1]
    data = await state.get_data()
    current_input: str = data.get("current_input", "")

    if action == "ok":
        if not current_input:
            await callback.answer("Сначала введите число", show_alert=False)
            return
        await _process_submitted_answer(
            user_id=callback.from_user.id,
            user_input=current_input,
            state=state,
            db=db,
            message=callback.message,
        )
        await callback.answer()
        return

    if action == "del":
        new_input = current_input[:-1]
    else:
        # Ограничиваем длину ввода, чтобы избежать случайного спама цифрами
        new_input = (current_input + action)[:6]

    if new_input != current_input:
        await state.update_data(current_input=new_input)
        tasks = data["tasks"]
        idx = data["current_idx"]
        await callback.message.edit_text(
            _format_task_text(tasks[idx]["expression"], idx, len(tasks), new_input),
            reply_markup=numpad_kb(),
        )
    await callback.answer()


@router.message(TrainingStates.solving)
async def msg_text_answer(message: Message, state: FSMContext, db: Database) -> None:
    """Принимает ответ с физической клавиатуры, удаляет сообщение и обновляет окно примера."""
    if not message.text:
        return
    user_input = message.text.strip()
    try:
        await message.delete()
    except Exception:
        pass

    await _process_submitted_answer(
        user_id=message.from_user.id,
        user_input=user_input,
        state=state,
        db=db,
        message=message,
    )


@router.callback_query(F.data.startswith("rec:accept:"))
async def cb_accept_recommendation(callback: CallbackQuery, db: Database) -> None:
    new_level = int(callback.data.split(":")[2])
    db.update_user_level(callback.from_user.id, new_level)
    await callback.message.edit_text(
        f"Отлично! Уровень сложности изменён на <b>{new_level}</b>.",
        reply_markup=main_menu_kb(),
    )
    await callback.answer("Уровень обновлён")