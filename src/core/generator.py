from dataclasses import dataclass
import random


@dataclass(frozen=True)
class LevelConfig:
    """Параметры генерации заданий для конкретного уровня сложности."""
    min_value: int
    max_value: int
    min_ops: int
    max_ops: int
    operations: tuple[str, ...]


@dataclass(frozen=True)
class Task:
    """Сгенерированное арифметическое задание."""
    expression: str
    answer: int
    level: int


# 5 уровней сложности согласно SyRS (раздел 3.6)
LEVEL_CONFIGS: dict[int, LevelConfig] = {
    1: LevelConfig(min_value=1, max_value=15, min_ops=1, max_ops=1, operations=("+",)),
    2: LevelConfig(min_value=1, max_value=50, min_ops=1, max_ops=1, operations=("+", "-")),
    3: LevelConfig(min_value=1, max_value=50, min_ops=2, max_ops=3, operations=("+", "-")),
    4: LevelConfig(min_value=10, max_value=300, min_ops=2, max_ops=3, operations=("+", "-")),
    5: LevelConfig(min_value=10, max_value=500, min_ops=3, max_ops=4, operations=("+", "-")),
}


def generate_task(level: int) -> Task:
    """Генерирует одно арифметическое задание по правилам выбранного уровня."""
    if level not in LEVEL_CONFIGS:
        raise ValueError(f"Неподдерживаемый уровень сложности: {level}. Допустимы: 1–5.")

    cfg = LEVEL_CONFIGS[level]
    num_ops = random.randint(cfg.min_ops, cfg.max_ops)

    first_num = random.randint(cfg.min_value, cfg.max_value)
    current_total = first_num
    parts = [str(first_num)]

    for _ in range(num_ops):
        op = random.choice(cfg.operations)

        # Гарантируем, что промежуточный и итоговый результаты >= 0
        if op == "-":
            if current_total < cfg.min_value:
                op = "+"
                next_num = random.randint(cfg.min_value, cfg.max_value)
                current_total += next_num
            else:
                upper_bound = min(cfg.max_value, current_total)
                next_num = random.randint(cfg.min_value, upper_bound)
                current_total -= next_num
        else:
            next_num = random.randint(cfg.min_value, cfg.max_value)
            current_total += next_num

        parts.append(f"{op} {next_num}")

    expression = " ".join(parts)
    return Task(expression=expression, answer=current_total, level=level)


def generate_session_tasks(level: int, count: int = 10) -> list[Task]:
    """Генерирует список заданий для одной тренировочной сессии."""
    if count <= 0:
        raise ValueError("Количество заданий должно быть положительным числом.")
    return [generate_task(level) for _ in range(count)]


def check_answer(user_answer: str | int, correct_answer: int) -> bool:
    """Проверяет ответ пользователя (безопасно обрабатывает строки и пробелы)."""
    if isinstance(user_answer, bool):
        return False
    try:
        parsed = int(str(user_answer).strip())
    except (ValueError, TypeError):
        return False
    return parsed == correct_answer