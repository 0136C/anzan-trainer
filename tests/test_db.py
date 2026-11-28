import pytest

from src.core.analytics import SessionSummary
from src.db.database import Database


@pytest.fixture
def db() -> Database:
    """Создаёт чистую БД в оперативной памяти для каждого теста."""
    database = Database(":memory:")
    yield database
    database.close()


def _sample_summary(accuracy: float = 90.0, avg_time: float = 4.0) -> SessionSummary:
    return SessionSummary(
        total_tasks=10,
        correct_answers=int(accuracy // 10),
        incorrect_answers=10 - int(accuracy // 10),
        accuracy_percent=accuracy,
        avg_time_sec=avg_time,
        total_time_sec=avg_time * 10,
    )


def test_get_or_create_user(db: Database) -> None:
    user = db.get_or_create_user(1001)
    assert user.telegram_id == 1001
    assert user.current_level == 1
    assert user.reminders_enabled is False
    assert user.reminder_time is None


def test_update_level_and_reminders(db: Database) -> None:
    db.update_user_level(1001, 3)
    db.update_reminders(1001, enabled=True, reminder_time="19:30")

    user = db.get_or_create_user(1001)
    assert user.current_level == 3
    assert user.reminders_enabled is True
    assert user.reminder_time == "19:30"


def test_save_session_and_stats(db: Database) -> None:
    db.save_session(1001, level=1, summary=_sample_summary(80.0, 5.0))
    db.save_session(1001, level=1, summary=_sample_summary(100.0, 3.0))

    stats = db.get_user_stats(1001)
    assert stats.total_sessions == 2
    assert stats.total_tasks == 20
    assert stats.avg_accuracy == 90.0
    assert stats.avg_time_sec == 4.0

    history = db.get_user_history(1001)
    assert len(history) == 2
    assert history[0].accuracy_percent == 100.0  # последняя сессия сверху


def test_user_data_isolation(db: Database) -> None:
    """Проверяем, что данные пользователя 1001 не видны пользователю 2002."""
    db.save_session(1001, level=2, summary=_sample_summary(100.0, 2.5))
    db.update_user_level(1001, 4)

    stats_other = db.get_user_stats(2002)
    history_other = db.get_user_history(2002)

    assert stats_other.total_sessions == 0
    assert stats_other.current_level == 1
    assert history_other == []


def test_get_recent_sessions_for_level(db: Database) -> None:
    db.save_session(1001, level=1, summary=_sample_summary(70.0, 5.0))
    db.save_session(1001, level=2, summary=_sample_summary(90.0, 4.0))
    db.save_session(1001, level=2, summary=_sample_summary(100.0, 3.0))

    recent_l2 = db.get_recent_sessions_for_level(1001, level=2, limit=3)
    assert len(recent_l2) == 2
    assert recent_l2[0].accuracy_percent == 90.0
    assert recent_l2[1].accuracy_percent == 100.0