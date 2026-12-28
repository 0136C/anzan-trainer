import asyncio
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from aiogram.types import CallbackQuery, Message
from aiogram_dialog import Dialog, DialogManager, ShowMode, Window
from aiogram_dialog.widgets.input import ManagedTextInput, TextInput
from aiogram_dialog.widgets.kbd import Button, Group, Row, Select, SwitchTo
from aiogram_dialog.widgets.text import Const, Format

from src.bot.states import AnzanSG
from src.core.analytics import (
    TaskResult,
    calculate_session_summary,
    evaluate_level_recommendation,
)
from src.core.generator import check_answer, generate_session_tasks
from src.db.database import Database


def _get_db(manager: DialogManager) -> Database:
    return manager.middleware_data["db"]


def _format_tz(offset: int) -> str:
    return f"UTC+{offset}" if offset >= 0 else f"UTC{offset}"


def _parse_time_input(raw_text: str) -> str | None:
    """Принимает 9:56, 09:56, 9.56, 9-56, 9 56 и приводит к ЧЧ:ММ."""
    match = re.fullmatch(r"(\d{1,2})\s*[:.\-\s]\s*(\d{2})", raw_text.strip())
    if not match:
        return None
    hours, minutes = int(match.group(1)), int(match.group(2))
    if not (0 <= hours <= 23 and 0 <= minutes <= 59):
        return None
    return f"{hours:02d}:{minutes:02d}"


async def _safe_delete(message: Message) -> None:
    try:
        await message.delete()
    except Exception:
        pass


# --- Геттеры (подготавливают данные для каждого окна) ---

async def menu_getter(dialog_manager: DialogManager, **kwargs: Any) -> dict[str, Any]:
    db = _get_db(dialog_manager)
    user = db.get_or_create_user(dialog_manager.event.from_user.id)
    return {"level": user.current_level}


async def settings_getter(dialog_manager: DialogManager, **kwargs: Any) -> dict[str, Any]:
    db = _get_db(dialog_manager)
    user = db.get_or_create_user(dialog_manager.event.from_user.id)
    levels = [
        (f"Уровень {lvl} ✅" if lvl == user.current_level else f"Уровень {lvl}", str(lvl))
        for lvl in range(1, 6)
    ]
    return {"levels": levels}


async def reminders_getter(dialog_manager: DialogManager, **kwargs: Any) -> dict[str, Any]:
    db = _get_db(dialog_manager)
    cfg = db.get_reminder_settings(dialog_manager.event.from_user.id)
    local_now = datetime.now(timezone.utc) + timedelta(hours=cfg["tz_offset"])
    return {
        "status_text": "🟢 Включены" if cfg["enabled"] else "🔴 Выключены",
        "toggle_btn_text": "🔕 Выключить" if cfg["enabled"] else "🔔 Включить",
        "time": cfg["time"],
        "tz_text": _format_tz(cfg["tz_offset"]),
        "local_now": local_now.strftime("%H:%M"),
        "notice": dialog_manager.dialog_data.get("reminder_notice", ""),
    }


async def stats_getter(dialog_manager: DialogManager, **kwargs: Any) -> dict[str, Any]:
    db = _get_db(dialog_manager)
    stats = db.get_user_stats(dialog_manager.event.from_user.id)
    return {
        "level": stats.current_level,
        "total_sessions": stats.total_sessions,
        "total_tasks": stats.total_tasks,
        "avg_accuracy": stats.avg_accuracy,
        "avg_time_sec": stats.avg_time_sec,
    }


async def history_getter(dialog_manager: DialogManager, **kwargs: Any) -> dict[str, Any]:
    db = _get_db(dialog_manager)
    history = db.get_user_history(dialog_manager.event.from_user.id, limit=5)
    if not history:
        text = "Вы ещё не завершили ни одной тренировки."
    else:
        lines = [
            f"• {rec.created_at[:10]} | Ур. {rec.level} | "
            f"{rec.correct_answers}/{rec.total_tasks} ({rec.accuracy_percent}%) | "
            f"{rec.avg_time_sec} с"
            for rec in history
        ]
        text = "\n".join(lines)
    return {"history_text": text}


async def training_getter(dialog_manager: DialogManager, **kwargs: Any) -> dict[str, Any]:
    data = dialog_manager.dialog_data
    tasks = data["tasks"]
    idx = data["current_idx"]
    current_input = data.get("current_input", "")
    return {
        "feedback": data.get("feedback", "🎯 Поехали! Вводите ответ"),
        "idx_display": idx + 1,
        "total": len(tasks),
        "expression": tasks[idx]["expression"],
        "display_input": current_input if current_input else "—",
    }


async def summary_getter(dialog_manager: DialogManager, **kwargs: Any) -> dict[str, Any]:
    data = dialog_manager.dialog_data
    return {
        "feedback": data["feedback"],
        "level": data["level"],
        "total_tasks": data["summary_total"],
        "correct_answers": data["summary_correct"],
        "accuracy": data["summary_accuracy"],
        "avg_time": data["summary_avg_time"],
        "rec_message": data.get("rec_message", ""),
        "has_rec": data.get("rec_level") is not None,
        "rec_level": data.get("rec_level", 1),
    }


# --- Обработчики действий ---

async def on_level_selected(
    callback: CallbackQuery, widget: Any, manager: DialogManager, item_id: str
) -> None:
    db = _get_db(manager)
    db.update_user_level(callback.from_user.id, int(item_id))
    await callback.answer(f"Уровень {item_id} сохранён")
    await manager.switch_to(AnzanSG.menu)


async def on_toggle_reminder(
    callback: CallbackQuery, button: Button, manager: DialogManager
) -> None:
    db = _get_db(manager)
    cfg = db.get_reminder_settings(callback.from_user.id)
    new_state = not cfg["enabled"]
    db.update_reminder_settings(callback.from_user.id, enabled=new_state)
    manager.dialog_data["reminder_notice"] = (
        "\n\n✅ Напоминания включены." if new_state else "\n\n🔕 Напоминания выключены."
    )


async def on_preset_time(
    callback: CallbackQuery, button: Button, manager: DialogManager
) -> None:
    parts = button.widget_id.split("_")
    time_str = f"{parts[1]}:{parts[2]}"
    db = _get_db(manager)
    db.update_reminder_settings(callback.from_user.id, time_str=time_str, enabled=True)
    manager.dialog_data["reminder_notice"] = f"\n\n✅ Время напоминания установлено: <b>{time_str}</b>"


async def on_custom_time_input(
    message: Message,
    widget: ManagedTextInput,
    manager: DialogManager,
    text: str,
) -> None:
    asyncio.create_task(_safe_delete(message))
    manager.show_mode = ShowMode.EDIT

    parsed = _parse_time_input(text)
    if parsed is None:
        manager.dialog_data["reminder_notice"] = (
            f"\n\n⚠️ Не удалось распознать «<code>{text.strip()[:20]}</code>».\n"
            "Введите время в формате <code>9:30</code>, <code>09.30</code> или <code>20 15</code>."
        )
        return

    db = _get_db(manager)
    db.update_reminder_settings(message.from_user.id, time_str=parsed, enabled=True)
    manager.dialog_data["reminder_notice"] = (
        f"\n\n✅ Время напоминания установлено: <b>{parsed}</b> (включены)"
    )


async def on_tz_shift(
    callback: CallbackQuery, button: Button, manager: DialogManager
) -> None:
    db = _get_db(manager)
    cfg = db.get_reminder_settings(callback.from_user.id)
    delta = -1 if button.widget_id == "tz_minus" else 1
    new_tz = max(-12, min(14, cfg["tz_offset"] + delta))
    db.update_reminder_settings(callback.from_user.id, tz_offset=new_tz)
    manager.dialog_data["reminder_notice"] = f"\n\n✅ Часовой пояс обновлён: <b>{_format_tz(new_tz)}</b>"


async def on_start_training(
    callback: CallbackQuery, button: Button, manager: DialogManager
) -> None:
    db = _get_db(manager)
    user = db.get_or_create_user(callback.from_user.id)
    tasks = generate_session_tasks(level=user.current_level, count=user.tasks_per_session)

    manager.dialog_data.update(
        level=user.current_level,
        tasks=[{"expression": t.expression, "answer": t.answer} for t in tasks],
        current_idx=0,
        results=[],
        current_input="",
        feedback="🎯 Поехали! Вводите ответ",
        task_start_time=time.monotonic(),
    )
    await manager.switch_to(AnzanSG.training)


async def _submit_answer(
    user_id: int, user_input: str, manager: DialogManager
) -> None:
    data = manager.dialog_data
    tasks = data["tasks"]
    idx = data["current_idx"]
    results = data["results"]
    elapsed = time.monotonic() - data["task_start_time"]

    current_task = tasks[idx]
    is_correct = check_answer(user_input, current_task["answer"])
    results.append({"is_correct": is_correct, "time_spent": elapsed})

    if is_correct:
        feedback = f"✅ Верно! {current_task['expression']} = {current_task['answer']}"
    else:
        feedback = f"❌ {current_task['expression']} = {current_task['answer']} (вы: {user_input})"

    next_idx = idx + 1
    if next_idx < len(tasks):
        data["current_idx"] = next_idx
        data["results"] = results
        data["current_input"] = ""
        data["feedback"] = feedback
        data["task_start_time"] = time.monotonic()
        return

    db = _get_db(manager)
    task_results = [TaskResult(r["is_correct"], r["time_spent"]) for r in results]
    summary = calculate_session_summary(task_results)

    level = data["level"]
    db.save_session(user_id, level=level, summary=summary)
    recent = db.get_recent_sessions_for_level(user_id, level=level, limit=3)
    rec = evaluate_level_recommendation(current_level=level, recent_sessions=recent)

    data["feedback"] = feedback
    data["summary_total"] = summary.total_tasks
    data["summary_correct"] = summary.correct_answers
    data["summary_accuracy"] = summary.accuracy_percent
    data["summary_avg_time"] = summary.avg_time_sec
    data["rec_level"] = rec.recommended_level if rec else None
    data["rec_message"] = f"\n\n💡 {rec.message}" if rec else ""

    await manager.switch_to(AnzanSG.summary)


async def on_num_click(
    callback: CallbackQuery, button: Button, manager: DialogManager
) -> None:
    action = button.widget_id.split("_")[1]
    current_input: str = manager.dialog_data.get("current_input", "")

    if action == "ok":
        if not current_input:
            await callback.answer("Сначала введите число", show_alert=False)
            return
        await _submit_answer(callback.from_user.id, current_input, manager)
        return

    if action == "del":
        if not current_input:
            await callback.answer("Поле ответа уже пустое")
            return
        manager.dialog_data["current_input"] = current_input[:-1]
    else:
        manager.dialog_data["current_input"] = (current_input + action)[:6]


async def on_text_answer(
    message: Message,
    widget: ManagedTextInput,
    manager: DialogManager,
    text: str,
) -> None:
    user_input = text.strip()
    if not user_input:
        return

    asyncio.create_task(_safe_delete(message))
    manager.show_mode = ShowMode.EDIT

    await _submit_answer(message.from_user.id, user_input, manager)


async def on_accept_rec(
    callback: CallbackQuery, button: Button, manager: DialogManager
) -> None:
    db = _get_db(manager)
    new_level = manager.dialog_data["rec_level"]
    db.update_user_level(callback.from_user.id, new_level)
    await callback.answer(f"Уровень изменён на {new_level}")
    await manager.switch_to(AnzanSG.menu)


# --- Описание окон диалога ---

anzan_dialog = Dialog(
    # 1. Главное меню
    Window(
        Format(
            "<b>Anzan Trainer</b> — тренажёр быстрого устного счёта.\n"
            "Текущий уровень сложности: <b>{level}</b>."
        ),
        Button(Const("🚀 Начать тренировку"), id="btn_train", on_click=on_start_training),
        Row(
            SwitchTo(Const("📊 Статистика"), id="btn_stats", state=AnzanSG.stats),
            SwitchTo(Const("📜 История"), id="btn_history", state=AnzanSG.history),
        ),
        Row(
            SwitchTo(Const("⚙️ Уровень"), id="btn_settings", state=AnzanSG.settings),
            SwitchTo(Const("⏰ Напоминания"), id="btn_reminders", state=AnzanSG.reminders),
        ),
        SwitchTo(Const("❓ Справка"), id="btn_help", state=AnzanSG.help),
        state=AnzanSG.menu,
        getter=menu_getter,
    ),
    # 2. Справка
    Window(
        Const(
            "❓ <b>О тренажёре Anzan Trainer</b>\n\n"
            "Бот помогает развивать скорость и точность устного счёта.\n\n"
            "• <b>Тренировка:</b> сессия из 10 примеров. Отвечать можно как кнопками на экране, "
            "так и просто отправляя число с клавиатуры.\n"
            "• <b>Уровни (1–5):</b> от простого сложения до многошаговых выражений. "
            "После серии успешных тренировок бот сам предложит повысить уровень.\n"
            "• <b>Статистика и история:</b> отслеживайте точность и среднее время ответа.\n"
            "• <b>Напоминания:</b> настройте удобное время и часовой пояс, чтобы заниматься регулярно."
        ),
        SwitchTo(Const("◀️ В главное меню"), id="back_help", state=AnzanSG.menu),
        state=AnzanSG.help,
    ),
    # 3. Выбор уровня
    Window(
        Const("Выберите уровень сложности (1 — простой, 5 — многошаговый счёт):"),
        Group(
            Select(
                Format("{item[0]}"),
                id="s_level",
                item_id_getter=lambda x: x[1],
                items="levels",
                on_click=on_level_selected,
            ),
            width=1,
        ),
        SwitchTo(Const("◀️ Назад"), id="back_settings", state=AnzanSG.menu),
        state=AnzanSG.settings,
        getter=settings_getter,
    ),
    # 4. Настройка напоминаний
    Window(
        Format(
            "⏰ <b>Ежедневные напоминания</b>\n\n"
            "Статус: <b>{status_text}</b>\n"
            "Время: <b>{time}</b>\n"
            "Часовой пояс: <b>{tz_text}</b> (сейчас у вас {local_now})\n\n"
            "Выберите время кнопкой или отправьте своё "
            "(например: <code>9:30</code>, <code>09.30</code> или <code>20 15</code>)."
            "{notice}"
        ),
        Button(Format("{toggle_btn_text}"), id="btn_toggle_rem", on_click=on_toggle_reminder),
        Row(
            Button(Const("09:00"), id="time_09_00", on_click=on_preset_time),
            Button(Const("14:00"), id="time_14_00", on_click=on_preset_time),
            Button(Const("19:00"), id="time_19_00", on_click=on_preset_time),
            Button(Const("21:00"), id="time_21_00", on_click=on_preset_time),
        ),
        Row(
            Button(Const("◀️ -1 ч"), id="tz_minus", on_click=on_tz_shift),
            Button(Format("{tz_text}"), id="tz_current"),
            Button(Const("+1 ч ▶️"), id="tz_plus", on_click=on_tz_shift),
        ),
        SwitchTo(Const("◀️ В главное меню"), id="back_reminders", state=AnzanSG.menu),
        TextInput(id="custom_time_input", on_success=on_custom_time_input),
        state=AnzanSG.reminders,
        getter=reminders_getter,
    ),
    # 5. Статистика
    Window(
        Format(
            "📊 <b>Ваша статистика</b>\n\n"
            "Текущий уровень: <b>{level}</b>\n"
            "Проведено тренировок: <b>{total_sessions}</b>\n"
            "Всего решено заданий: <b>{total_tasks}</b>\n"
            "Средняя точность: <b>{avg_accuracy}%</b>\n"
            "Среднее время ответа: <b>{avg_time_sec} с</b>"
        ),
        SwitchTo(Const("◀️ В главное меню"), id="back_stats", state=AnzanSG.menu),
        state=AnzanSG.stats,
        getter=stats_getter,
    ),
    # 6. История
    Window(
        Format("📜 <b>Последние тренировки</b>\n\n{history_text}"),
        SwitchTo(Const("◀️ В главное меню"), id="back_history", state=AnzanSG.menu),
        state=AnzanSG.history,
        getter=history_getter,
    ),
    # 7. Тренировка
    Window(
        Format(
            "{feedback}\n\n"
            "Задание {idx_display} из {total}\n"
            "🧮 <b>{expression} = ?</b>\n"
            "Ваш ответ: <code>{display_input}</code>"
        ),
        Row(
            Button(Const("7"), id="num_7", on_click=on_num_click),
            Button(Const("8"), id="num_8", on_click=on_num_click),
            Button(Const("9"), id="num_9", on_click=on_num_click),
        ),
        Row(
            Button(Const("4"), id="num_4", on_click=on_num_click),
            Button(Const("5"), id="num_5", on_click=on_num_click),
            Button(Const("6"), id="num_6", on_click=on_num_click),
        ),
        Row(
            Button(Const("1"), id="num_1", on_click=on_num_click),
            Button(Const("2"), id="num_2", on_click=on_num_click),
            Button(Const("3"), id="num_3", on_click=on_num_click),
        ),
        Row(
            Button(Const("0"), id="num_0", on_click=on_num_click),
            Button(Const("←"), id="num_del", on_click=on_num_click),
            Button(Const("✓"), id="num_ok", on_click=on_num_click),
        ),
        SwitchTo(Const("❌ Завершить досрочно"), id="stop_train", state=AnzanSG.menu),
        TextInput(id="answer_input", on_success=on_text_answer),
        state=AnzanSG.training,
        getter=training_getter,
    ),
    # 8. Итоги тренировки
    Window(
        Format(
            "{feedback}\n\n"
            "🏁 <b>Тренировка завершена!</b>\n"
            "Уровень: <b>{level}</b>\n"
            "Заданий: <b>{total_tasks}</b>\n"
            "Правильных: <b>{correct_answers}</b>\n"
            "Точность: <b>{accuracy}%</b>\n"
            "Среднее время: <b>{avg_time} с</b>"
            "{rec_message}"
        ),
        Button(
            Format("✅ Перейти на уровень {rec_level}"),
            id="btn_accept_rec",
            on_click=on_accept_rec,
            when="has_rec",
        ),
        SwitchTo(Const("◀️ В главное меню"), id="back_summary", state=AnzanSG.menu),
        state=AnzanSG.summary,
        getter=summary_getter,
    ),
)