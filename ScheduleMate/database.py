import sqlite3
from contextlib import closing, contextmanager
from datetime import date
from pathlib import Path
from typing import NamedTuple


DB_PATH = Path(__file__).with_name("schedule.db")


class Task(NamedTuple):
    id: int
    name: str
    deadline: str
    duration: float
    priority: str
    status: str
    category: str


class UnavailablePeriod(NamedTuple):
    id: int
    title: str
    date: str
    start: str
    end: str


@contextmanager
def connect_db():
    with closing(sqlite3.connect(DB_PATH, timeout=10)) as connection, connection:
        yield connection


def create_table():
    with connect_db() as db:
        # Serialize schema changes when two Streamlit sessions start together.
        db.execute("BEGIN IMMEDIATE")
        db.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_name TEXT NOT NULL,
                deadline TEXT NOT NULL,
                duration REAL NOT NULL,
                priority TEXT NOT NULL,
                status TEXT DEFAULT 'Pending',
                category TEXT DEFAULT 'Other'
            )
        """)
        columns = {row[1] for row in db.execute("PRAGMA table_info(tasks)")}
        if "category" not in columns:
            db.execute("ALTER TABLE tasks ADD COLUMN category TEXT DEFAULT 'Other'")

        db.execute("""
            CREATE TABLE IF NOT EXISTS unavailable_times (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                date TEXT NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL
            )
        """)


def add_task(name, deadline, duration, priority, category):
    with connect_db() as db:
        db.execute("""
            INSERT INTO tasks (task_name, deadline, duration, priority, category)
            VALUES (?, ?, ?, ?, ?)
        """, (name, deadline, duration, priority, category))


def get_tasks():
    with connect_db() as db:
        rows = db.execute("""
            SELECT id, task_name, deadline, duration, priority, status,
                   COALESCE(NULLIF(category, ''), 'Other')
            FROM tasks ORDER BY deadline, id
        """)
        return [Task(*row) for row in rows]


def update_task(task_id, name, deadline, duration, priority, category):
    with connect_db() as db:
        db.execute("""
            UPDATE tasks
            SET task_name = ?, deadline = ?, duration = ?, priority = ?, category = ?,
                status = CASE
                    WHEN status = 'Missed' AND deadline <> ? AND ? >= ? THEN 'Pending'
                    ELSE status
                END
            WHERE id = ?
        """, (name, deadline, duration, priority, category,
              deadline, deadline, date.today().isoformat(), task_id))


def update_task_status(task_id, status):
    if status not in {"Pending", "Completed"}:
        raise ValueError("Choose Pending or Completed.")
    with connect_db() as db:
        db.execute("UPDATE tasks SET status = ? WHERE id = ?", (status, task_id))


def delete_task(task_id):
    with connect_db() as db:
        db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))


def update_expired_tasks():
    with connect_db() as db:
        return db.execute("""
            UPDATE tasks SET status = 'Missed'
            WHERE status = 'Pending' AND deadline < ?
        """, (date.today().isoformat(),)).rowcount


def _commitment_column(db):
    columns = {row[1] for row in db.execute("PRAGMA table_info(unavailable_times)")}
    # Older databases used 'activity'. Keep their existing rows and schema.
    if "activity" in columns:
        return "activity"
    if "title" in columns:
        return "title"
    raise sqlite3.DatabaseError("The unavailable_times table has no commitment name column.")


def add_unavailable_time(title, selected_date, start_time, end_time):
    with connect_db() as db:
        column = _commitment_column(db)
        db.execute(f"""
            INSERT INTO unavailable_times ({column}, date, start_time, end_time)
            VALUES (?, ?, ?, ?)
        """, (title, selected_date, start_time, end_time))


def get_unavailable_times():
    with connect_db() as db:
        column = _commitment_column(db)
        rows = db.execute(f"""
            SELECT id, {column}, date, start_time, end_time
            FROM unavailable_times ORDER BY date, start_time, id
        """)
        return [UnavailablePeriod(*row) for row in rows]


def delete_unavailable_time(period_id):
    with connect_db() as db:
        db.execute("DELETE FROM unavailable_times WHERE id = ?", (period_id,))
