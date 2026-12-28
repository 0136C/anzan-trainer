from aiogram.fsm.state import State, StatesGroup


class AnzanSG(StatesGroup):
    """Состояния окон интерфейса Anzan Trainer."""
    menu = State()
    help = State()
    settings = State()
    reminders = State()
    stats = State()
    history = State()
    training = State()
    summary = State()