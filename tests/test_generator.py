import pytest

from src.core.generator import (
    LEVEL_CONFIGS,
    check_answer,
    generate_session_tasks,
    generate_task,
)


@pytest.mark.parametrize("level", [1, 2, 3, 4, 5])
def test_generate_task_constraints(level: int) -> None:
    """Проверяем 100 случайных заданий на каждом уровне сложности."""
    cfg = LEVEL_CONFIGS[level]

    for _ in range(100):
        task = generate_task(level)

        assert task.level == level
        assert task.answer >= 0, f"Отрицательный результат в {task.expression}"
        # Сверяем вычисленный генератором ответ с реальным значением выражения
        assert eval(task.expression) == task.answer

        tokens = task.expression.split()
        ops = [t for t in tokens if t in ("+", "-")]
        nums = [int(t) for t in tokens if t not in ("+", "-")]

        assert cfg.min_ops <= len(ops) <= cfg.max_ops
        assert all(op in cfg.operations for op in ops)
        assert all(cfg.min_value <= n <= cfg.max_value for n in nums)


def test_generate_task_invalid_level() -> None:
    with pytest.raises(ValueError):
        generate_task(0)
    with pytest.raises(ValueError):
        generate_task(6)


def test_generate_session_tasks_count() -> None:
    tasks = generate_session_tasks(level=2, count=10)
    assert len(tasks) == 10
    assert all(t.level == 2 for t in tasks)


def test_generate_session_tasks_invalid_count() -> None:
    with pytest.raises(ValueError):
        generate_session_tasks(level=1, count=0)


@pytest.mark.parametrize(
    ("user_input", "correct", "expected"),
    [
        (42, 42, True),
        ("42", 42, True),
        ("  42  ", 42, True),
        ("41", 42, False),
        ("", 42, False),
        ("abc", 42, False),
        ("12.5", 12, False),
        (True, 1, False),
    ],
)
def test_check_answer(user_input, correct: int, expected: bool) -> None:
    assert check_answer(user_input, correct) is expected