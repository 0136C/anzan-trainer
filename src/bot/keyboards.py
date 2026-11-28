from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🚀 Начать тренировку", callback_data="menu:train")],
            [
                InlineKeyboardButton(text="📊 Статистика", callback_data="menu:stats"),
                InlineKeyboardButton(text="📜 История", callback_data="menu:history"),
            ],
            [InlineKeyboardButton(text="⚙️ Уровень сложности", callback_data="menu:settings")],
        ]
    )


def back_to_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="◀️ В главное меню", callback_data="menu:main")]
        ]
    )


def levels_kb(current_level: int) -> InlineKeyboardMarkup:
    buttons = []
    for lvl in range(1, 6):
        mark = " ✅" if lvl == current_level else ""
        buttons.append(
            [InlineKeyboardButton(text=f"Уровень {lvl}{mark}", callback_data=f"level:{lvl}")]
        )
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="menu:main")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def numpad_kb() -> InlineKeyboardMarkup:
    """Числовая inline-клавиатура согласно SyRS (раздел 3.1)."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="7", callback_data="num:7"),
                InlineKeyboardButton(text="8", callback_data="num:8"),
                InlineKeyboardButton(text="9", callback_data="num:9"),
            ],
            [
                InlineKeyboardButton(text="4", callback_data="num:4"),
                InlineKeyboardButton(text="5", callback_data="num:5"),
                InlineKeyboardButton(text="6", callback_data="num:6"),
            ],
            [
                InlineKeyboardButton(text="1", callback_data="num:1"),
                InlineKeyboardButton(text="2", callback_data="num:2"),
                InlineKeyboardButton(text="3", callback_data="num:3"),
            ],
            [
                InlineKeyboardButton(text="0", callback_data="num:0"),
                InlineKeyboardButton(text="←", callback_data="num:del"),
                InlineKeyboardButton(text="✓", callback_data="num:ok"),
            ],
            [InlineKeyboardButton(text="❌ Завершить досрочно", callback_data="menu:main")],
        ]
    )


def recommendation_kb(recommended_level: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"✅ Перейти на уровень {recommended_level}",
                    callback_data=f"rec:accept:{recommended_level}",
                )
            ],
            [InlineKeyboardButton(text="Оставить текущий", callback_data="menu:main")],
        ]
    )