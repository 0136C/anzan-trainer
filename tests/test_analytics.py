import pytest

from src.core.analytics import (
    SessionSummary,
    TaskResult,
    calculate_session_summary,
    evaluate_level_recommendation,
)


def _make_session(accuracy: float, avg_time: float) -> SessionSummary:
    """Вспомогательная функция для создания тестовой сессии."""
    return SessionSummary(
        total_tasks=10,
        correct_answers=int(accuracy // 10),
        incorrect_answers=10 - int(accuracy // 10),
        accuracy_percent=accuracy,
        avg_time_sec=avg_time,
        total_time_sec=avg_time * 10,
    )


def test_calculate_session_summary_mixed() -> None:
    results = [
        TaskResult(is_correct=True, time_spent=2.0),
        TaskResult(is_correct=True, time_spent=4.0),
        TaskResult(is_correct=False, time_spent=6.0),
        TaskResult(is_correct=True, time_spent=8.0),
    ]
    summary = calculate_session_summary(results)

    assert summary.total_tasks == 4
    assert summary.correct_answers == 3
    assert summary.incorrect_answers == 1
    assert summary.accuracy_percent == 75.0
    assert summary.total_time_sec == 20.0
    assert summary.avg_time_sec == 5.0


def test_calculate_session_summary_empty_raises() -> None:
    with pytest.raises(ValueError):
        calculate_session_summary([])


def test_recommendation_requires_at_least_three_sessions() -> None:
    sessions = [_make_session(100.0, 2.0), _make_session(100.0, 2.0)]
    assert evaluate_level_recommendation(current_level=1, recent_sessions=sessions) is None


def test_recommendation_level_up() -> None:
    sessions = [
        _make_session(90.0, 5.0),
        _make_session(100.0, 3.5),
        _make_session(90.0, 4.2),
    ]
    rec = evaluate_level_recommendation(current_level=1, recent_sessions=sessions)

    assert rec is not None
    assert rec.direction == "up"
    assert rec.recommended_level == 2


def test_no_level_up_when_too_slow() -> None:
    # Точность высокая, но среднее время выше порога для 1-го уровня (5.0 с)
    sessions = [
        _make_session(100.0, 6.0),
        _make_session(100.0, 5.5),
        _make_session(100.0, 5.1),
    ]
    assert evaluate_level_recommendation(current_level=1, recent_sessions=sessions) is None


def test_no_level_up_at_max_level() -> None:
    sessions = [_make_session(100.0, 5.0) for _ in range(3)]
    assert evaluate_level_recommendation(current_level=5, recent_sessions=sessions) is None


def test_recommendation_level_down() -> None:
    sessions = [
        _make_session(50.0, 8.0),
        _make_session(40.0, 9.0),
        _make_session(59.9, 7.0),
    ]
    rec = evaluate_level_recommendation(current_level=3, recent_sessions=sessions)

    assert rec is not None
    assert rec.direction == "down"
    assert rec.recommended_level == 2


def test_no_level_down_at_min_level() -> None:
    sessions = [_make_session(30.0, 10.0) for _ in range(3)]
    assert evaluate_level_recommendation(current_level=1, recent_sessions=sessions) is None


def test_no_recommendation_in_normal_range() -> None:
    sessions = [
        _make_session(80.0, 6.0),
        _make_session(70.0, 6.5),
        _make_session(80.0, 5.5),
    ]
    assert evaluate_level_recommendation(current_level=2, recent_sessions=sessions) is None