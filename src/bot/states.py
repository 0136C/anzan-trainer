from aiogram.fsm.state import State, StatesGroup


class TrainingStates(StatesGroup):
    """Состояния машины состояний (FSM) во время тренировки."""
    solving = State()