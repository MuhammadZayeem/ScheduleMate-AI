import sqlite3
from datetime import date


# ==========================================
# DATABASE CONNECTION
# ==========================================

def connect_db():
    return sqlite3.connect("schedule.db")


# ==========================================
# CREATE DATABASE TABLES
# ==========================================

def create_table():

    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute("""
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

    # Check existing columns
    cursor.execute("PRAGMA table_info(tasks)")

    columns = [
        column[1]
        for column in cursor.fetchall()
    ]

    # Add category if it does not exist
    if "category" not in columns:

        cursor.execute("""
            ALTER TABLE tasks
            ADD COLUMN category TEXT DEFAULT 'Other'
        """)

    # Create unavailable times table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS unavailable_times (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            title TEXT NOT NULL,

            date TEXT NOT NULL,

            start_time TEXT NOT NULL,

            end_time TEXT NOT NULL

        )
    """)

    connection.commit()
    connection.close()


# Keep this function for compatibility with app.py
def create_unavailable_table():
    create_table()


# ==========================================
# TASK FUNCTIONS
# ==========================================

def add_task(name, deadline, duration, priority, category):

    connection = connect_db()

    cursor = connection.cursor()

    cursor.execute("""
        INSERT INTO tasks
        (task_name, deadline, duration, priority, category)

        VALUES (?, ?, ?, ?, ?)
    """, (
        name,
        deadline,
        duration,
        priority,
        category
    ))

    connection.commit()

    connection.close()


def get_tasks():

    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute("SELECT * FROM tasks")

    tasks = cursor.fetchall()

    connection.close()

    return tasks

def update_task(task_id, name, deadline, duration, priority, category):

    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute("""
        UPDATE tasks
        SET task_name = ?,
            deadline = ?,
            duration = ?,
            priority = ?,
            category = ?
        WHERE id = ?
    """, (
        name,
        deadline,
        duration,
        priority,
        category,
        task_id
    ))

    connection.commit()
    connection.close()


def update_task_status(task_id, status):

    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute("""
        UPDATE tasks
        SET status = ?
        WHERE id = ?
    """, (status, task_id))

    connection.commit()
    connection.close()


def delete_task(task_id):

    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute("""
        DELETE FROM tasks
        WHERE id = ?
    """, (task_id,))

    connection.commit()
    connection.close()


def update_expired_tasks():

    connection = connect_db()
    cursor = connection.cursor()

    today = date.today().isoformat()

    cursor.execute("""
        UPDATE tasks
        SET status = 'Missed'
        WHERE status = 'Pending'
        AND deadline < ?
    """, (today,))

    updated_count = cursor.rowcount

    connection.commit()
    connection.close()

    return updated_count


# ==========================================
# UNAVAILABLE TIME FUNCTIONS
# ==========================================

def get_unavailable_column(cursor):

    cursor.execute("PRAGMA table_info(unavailable_times)")

    columns = [column[1] for column in cursor.fetchall()]

    if "activity" in columns:
        return "activity"

    if "title" in columns:
        return "title"

    raise ValueError("Unavailable times table has an unexpected structure.")


def add_unavailable_time(activity, selected_date, start_time, end_time):

    connection = connect_db()
    cursor = connection.cursor()

    column = get_unavailable_column(cursor)

    cursor.execute(f"""
        INSERT INTO unavailable_times
        ({column}, date, start_time, end_time)
        VALUES (?, ?, ?, ?)
    """, (activity, selected_date, start_time, end_time))

    connection.commit()
    connection.close()


def get_unavailable_times():

    connection = connect_db()
    cursor = connection.cursor()

    column = get_unavailable_column(cursor)

    cursor.execute(f"""
        SELECT id, {column}, date, start_time, end_time
        FROM unavailable_times
        ORDER BY date, start_time
    """)

    periods = cursor.fetchall()

    connection.close()

    return periods


def delete_unavailable_time(period_id):

    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute("""
        DELETE FROM unavailable_times
        WHERE id = ?
    """, (period_id,))

    connection.commit()
    connection.close()