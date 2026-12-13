from dataclasses import dataclass
from datetime import datetime, timezone
import sqlite3

from src.core.analytics import SessionSummary


@dataclass(frozen=True)
class UserProfile:
    telegram_id: int
    current_level: int
    tasks_per_session: int
    reminders_enabled: bool
    reminder_time: str | None


@dataclass(frozen=True)
class UserStats:
    total_sessions: int
    total_tasks: int
    avg_accuracy: float
    avg_time_sec: float
    current_level: int


@dataclass(frozen=True)
class SessionRecord:
    id: int
    level: int
    total_tasks: int
    correct_answers: int
    incorrect_answers: int
    accuracy_percent: float
    avg_time_sec: float
    total_time_sec: float
    created_at: str


class Database:
    """Слой доступа к данным (SQLite) с изоляцией по telegram_id."""

    def __init__(self, db_path: str = "anzan.db") -> None:
        self.db_path = db_path
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self.init_db()

    def init_db(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    telegram_id INTEGER PRIMARY KEY,
                    current_level INTEGER NOT NULL DEFAULT 1,
                    tasks_per_session INTEGER NOT NULL DEFAULT 10,
                    reminders_enabled INTEGER NOT NULL DEFAULT 0,
                    reminder_time TEXT,
                    timezone_offset INTEGER NOT NULL DEFAULT 3,
                    last_reminder_date TEXT,
                    last_reminder_msg_id INTEGER,
                    created_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_id INTEGER NOT NULL,
                    level INTEGER NOT NULL,
                    total_tasks INTEGER NOT NULL,
                    correct_answers INTEGER NOT NULL,
                    incorrect_answers INTEGER NOT NULL,
                    accuracy_percent REAL NOT NULL,
                    avg_time_sec REAL NOT NULL,
                    total_time_sec REAL NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (telegram_id) REFERENCES users (telegram_id)
                )
                """
            )

            # Безопасная миграция для уже существующего файла anzan.db
            existing_cols = {
                row["name"]
                for row in self._conn.execute("PRAGMA table_info(users)").fetchall()
            }
            migrations = [
                ("timezone_offset", "INTEGER NOT NULL DEFAULT 3"),
                ("last_reminder_date", "TEXT"),
                ("last_reminder_msg_id", "INTEGER"),
            ]
            for col_name, col_def in migrations:
                if col_name not in existing_cols:
                    self._conn.execute(
                        f"ALTER TABLE users ADD COLUMN {col_name} {col_def}"
                    )

    def get_or_create_user(self, telegram_id: int) -> UserProfile:
        row = self._conn.execute(
            "SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)
        ).fetchone()

        if row is None:
            now = datetime.now(timezone.utc).isoformat()
            with self._conn:
                self._conn.execute(
                    "INSERT INTO users (telegram_id, created_at) VALUES (?, ?)",
                    (telegram_id, now),
                )
            row = self._conn.execute(
                "SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)
            ).fetchone()

        return UserProfile(
            telegram_id=row["telegram_id"],
            current_level=row["current_level"],
            tasks_per_session=row["tasks_per_session"],
            reminders_enabled=bool(row["reminders_enabled"]),
            reminder_time=row["reminder_time"],
        )

    def update_user_level(self, telegram_id: int, level: int) -> None:
        self.get_or_create_user(telegram_id)
        with self._conn:
            self._conn.execute(
                "UPDATE users SET current_level = ? WHERE telegram_id = ?",
                (level, telegram_id),
            )

    def update_reminders(
        self, telegram_id: int, enabled: bool, reminder_time: str | None = None
    ) -> None:
        self.get_or_create_user(telegram_id)
        with self._conn:
            self._conn.execute(
                """
                UPDATE users
                SET reminders_enabled = ?, reminder_time = ?, last_reminder_date = NULL
                WHERE telegram_id = ?
                """,
                (int(enabled), reminder_time, telegram_id),
            )

    def get_reminder_settings(self, telegram_id: int) -> dict:
        self.get_or_create_user(telegram_id)
        row = self._conn.execute(
            """
            SELECT reminders_enabled, reminder_time, timezone_offset
            FROM users
            WHERE telegram_id = ?
            """,
            (telegram_id,),
        ).fetchone()
        return {
            "enabled": bool(row["reminders_enabled"]),
            "time": row["reminder_time"] or "20:00",
            "tz_offset": int(row["timezone_offset"]),
        }

    def update_reminder_settings(
        self,
        telegram_id: int,
        enabled: bool | None = None,
        time_str: str | None = None,
        tz_offset: int | None = None,
    ) -> None:
        self.get_or_create_user(telegram_id)
        with self._conn:
            if enabled is not None:
                self._conn.execute(
                    """
                    UPDATE users
                    SET reminders_enabled = ?,
                        reminder_time = COALESCE(reminder_time, '20:00')
                    WHERE telegram_id = ?
                    """,
                    (int(enabled), telegram_id),
                )
            if time_str is not None:
                self._conn.execute(
                    """
                    UPDATE users
                    SET reminder_time = ?, last_reminder_date = NULL
                    WHERE telegram_id = ?
                    """,
                    (time_str, telegram_id),
                )
            if tz_offset is not None:
                clamped = max(-12, min(14, tz_offset))
                self._conn.execute(
                    """
                    UPDATE users
                    SET timezone_offset = ?, last_reminder_date = NULL
                    WHERE telegram_id = ?
                    """,
                    (clamped, telegram_id),
                )

    def get_users_with_reminders(self) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT
                telegram_id,
                reminder_time,
                timezone_offset,
                last_reminder_date,
                last_reminder_msg_id
            FROM users
            WHERE reminders_enabled = 1 AND reminder_time IS NOT NULL
            """
        ).fetchall()
        return [
            {
                "telegram_id": row["telegram_id"],
                "reminder_time": row["reminder_time"],
                "timezone_offset": int(row["timezone_offset"]),
                "last_reminder_date": row["last_reminder_date"],
                "last_reminder_msg_id": row["last_reminder_msg_id"],
            }
            for row in rows
        ]

    def mark_reminder_sent(
        self, telegram_id: int, date_str: str, msg_id: int | None = None
    ) -> None:
        with self._conn:
            self._conn.execute(
                """
                UPDATE users
                SET last_reminder_date = ?, last_reminder_msg_id = ?
                WHERE telegram_id = ?
                """,
                (date_str, msg_id, telegram_id),
            )

    def clear_reminder_msg(self, telegram_id: int) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE users SET last_reminder_msg_id = NULL WHERE telegram_id = ?",
                (telegram_id,),
            )

    def save_session(
        self, telegram_id: int, level: int, summary: SessionSummary
    ) -> int:
        self.get_or_create_user(telegram_id)
        now = datetime.now(timezone.utc).isoformat()
        with self._conn:
            cursor = self._conn.execute(
                """
                INSERT INTO sessions (
                    telegram_id, level, total_tasks, correct_answers,
                    incorrect_answers, accuracy_percent, avg_time_sec,
                    total_time_sec, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    telegram_id,
                    level,
                    summary.total_tasks,
                    summary.correct_answers,
                    summary.incorrect_answers,
                    summary.accuracy_percent,
                    summary.avg_time_sec,
                    summary.total_time_sec,
                    now,
                ),
            )
            return int(cursor.lastrowid)

    def get_user_stats(self, telegram_id: int) -> UserStats:
        user = self.get_or_create_user(telegram_id)
        row = self._conn.execute(
            """
            SELECT
                COUNT(*) AS total_sessions,
                COALESCE(SUM(total_tasks), 0) AS total_tasks,
                COALESCE(AVG(accuracy_percent), 0.0) AS avg_accuracy,
                COALESCE(AVG(avg_time_sec), 0.0) AS avg_time_sec
            FROM sessions
            WHERE telegram_id = ?
            """,
            (telegram_id,),
        ).fetchone()

        return UserStats(
            total_sessions=row["total_sessions"],
            total_tasks=row["total_tasks"],
            avg_accuracy=round(row["avg_accuracy"], 1),
            avg_time_sec=round(row["avg_time_sec"], 2),
            current_level=user.current_level,
        )

    def get_user_history(
        self, telegram_id: int, limit: int = 10
    ) -> list[SessionRecord]:
        rows = self._conn.execute(
            """
            SELECT * FROM sessions
            WHERE telegram_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (telegram_id, limit),
        ).fetchall()

        return [
            SessionRecord(
                id=r["id"],
                level=r["level"],
                total_tasks=r["total_tasks"],
                correct_answers=r["correct_answers"],
                incorrect_answers=r["incorrect_answers"],
                accuracy_percent=r["accuracy_percent"],
                avg_time_sec=r["avg_time_sec"],
                total_time_sec=r["total_time_sec"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def get_recent_sessions_for_level(
        self, telegram_id: int, level: int, limit: int = 3
    ) -> list[SessionSummary]:
        """Возвращает последние сессии на указанном уровне в хронологическом порядке."""
        rows = self._conn.execute(
            """
            SELECT * FROM sessions
            WHERE telegram_id = ? AND level = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (telegram_id, level, limit),
        ).fetchall()

        return [
            SessionSummary(
                total_tasks=r["total_tasks"],
                correct_answers=r["correct_answers"],
                incorrect_answers=r["incorrect_answers"],
                accuracy_percent=r["accuracy_percent"],
                avg_time_sec=r["avg_time_sec"],
                total_time_sec=r["total_time_sec"],
            )
            for r in reversed(rows)
        ]

    def close(self) -> None:
        self._conn.close()