from dataclasses import dataclass

MIN_LEVEL = 1
MAX_LEVEL = 5

# Настраиваемые пороги адаптации (SyRS, раздел 3.11)
REQUIRED_SESSIONS_COUNT = 3
LEVEL_UP_ACCURACY = 90.0
LEVEL_DOWN_ACCURACY = 60.0

# Максимальное среднее время на одно задание (в секундах) для перехода выше
LEVEL_TIME_THRESHOLDS: dict[int, float] = {
    1: 5.0,
    2: 7.0,
    3: 10.0,
    4: 15.0,
    5: 20.0,
}


@dataclass(frozen=True)
class TaskResult:
    """Результат выполнения одного задания."""
    is_correct: bool
    time_spent: float  # в секундах


@dataclass(frozen=True)
class SessionSummary:
    """Итоговые показатели завершённой тренировочной сессии."""
    total_tasks: int
    correct_answers: int
    incorrect_answers: int
    accuracy_percent: float
    avg_time_sec: float
    total_time_sec: float


@dataclass(frozen=True)
class LevelRecommendation:
    """Рекомендация по изменению уровня сложности."""
    current_level: int
    recommended_level: int
    direction: str  # "up" или "down"
    message: str


def calculate_session_summary(results: list[TaskResult]) -> SessionSummary:
    """Рассчитывает итоговую статистику по списку результатов заданий."""
    if not results:
        raise ValueError("Список результатов не может быть пустым.")

    total_tasks = len(results)
    correct_answers = sum(1 for r in results if r.is_correct)
    incorrect_answers = total_tasks - correct_answers
    accuracy_percent = round((correct_answers / total_tasks) * 100, 1)

    total_time_sec = round(sum(max(0.0, r.time_spent) for r in results), 2)
    avg_time_sec = round(total_time_sec / total_tasks, 2)

    return SessionSummary(
        total_tasks=total_tasks,
        correct_answers=correct_answers,
        incorrect_answers=incorrect_answers,
        accuracy_percent=accuracy_percent,
        avg_time_sec=avg_time_sec,
        total_time_sec=total_time_sec,
    )


def evaluate_level_recommendation(
    current_level: int,
    recent_sessions: list[SessionSummary],
) -> LevelRecommendation | None:
    """
    Оценивает последние сессии на текущем уровне и возвращает рекомендацию
    по смене сложности, либо None, если уровень менять не нужно.
    """
    if not (MIN_LEVEL <= current_level <= MAX_LEVEL):
        raise ValueError(f"Некорректный уровень: {current_level}")

    # Рекомендация не формируется по одной сессии — нужно минимум 3
    if len(recent_sessions) < REQUIRED_SESSIONS_COUNT:
        return None

    window = recent_sessions[-REQUIRED_SESSIONS_COUNT:]
    time_limit = LEVEL_TIME_THRESHOLDS[current_level]

    # Проверка на повышение уровня
    if current_level < MAX_LEVEL:
        all_accurate = all(s.accuracy_percent >= LEVEL_UP_ACCURACY for s in window)
        all_fast = all(s.avg_time_sec <= time_limit for s in window)
        if all_accurate and all_fast:
            next_level = current_level + 1
            return LevelRecommendation(
                current_level=current_level,
                recommended_level=next_level,
                direction="up",
                message=(
                    f"Вы стабильно решаете задания уровня {current_level} "
                    f"с высокой точностью и скоростью. Перейти на уровень {next_level}?"
                ),
            )

    # Проверка на понижение уровня
    if current_level > MIN_LEVEL:
        all_struggling = all(s.accuracy_percent < LEVEL_DOWN_ACCURACY for s in window)
        if all_struggling:
            prev_level = current_level - 1
            return LevelRecommendation(
                current_level=current_level,
                recommended_level=prev_level,
                direction="down",
                message=(
                    f"В последних тренировках точность на уровне {current_level} снизилась. "
                    f"Хотите временно вернуться на уровень {prev_level}?"
                ),
            )

    return None