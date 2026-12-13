import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, datetime, time, timedelta
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import database
import ml_model
from database import Task, UnavailablePeriod
from scheduler import analyze_workload, generate_explanations, generate_schedule


class DatabaseTests(unittest.TestCase):
    def test_legacy_schema_and_task_lifecycle(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(database, "DB_PATH", Path(temp) / "legacy.db"):
            yesterday = (date.today() - timedelta(days=1)).isoformat()
            tomorrow = (date.today() + timedelta(days=1)).isoformat()
            with closing(sqlite3.connect(database.DB_PATH)) as db, db:
                db.executescript("""
                    CREATE TABLE tasks (id INTEGER PRIMARY KEY, task_name TEXT, deadline TEXT,
                                        duration REAL, priority TEXT, status TEXT DEFAULT 'Pending');
                    CREATE TABLE unavailable_times (id INTEGER PRIMARY KEY, activity TEXT NOT NULL,
                                                    date TEXT, start_time TEXT, end_time TEXT);
                    INSERT INTO unavailable_times VALUES (3, 'Class', '2026-01-07', '09:00', '10:00');
                """)
                db.execute("INSERT INTO tasks VALUES (9, 'Existing', ?, 2, 'High', 'Pending')", (yesterday,))

            database.create_table()
            database.create_table()
            self.assertEqual(database.get_tasks()[0].category, "Other")
            self.assertEqual(database.get_unavailable_times()[0].title, "Class")
            self.assertEqual(database.update_expired_tasks(), 1)
            self.assertEqual(database.get_tasks()[0].status, "Missed")
            database.update_task(9, "Resubmission", tomorrow, 3, "Medium", "Project")
            self.assertEqual(database.get_tasks(), [Task(9, "Resubmission", tomorrow, 3, "Medium", "Pending", "Project")])
            database.update_task_status(9, "Completed")
            database.update_task(9, "Edited after completion", tomorrow, 3, "Medium", "Project")
            self.assertEqual(database.get_tasks()[0].status, "Completed")
            database.add_unavailable_time("Lab", tomorrow, "09:15", "11:00")
            database.delete_unavailable_time(3)
            self.assertEqual([period.title for period in database.get_unavailable_times()], ["Lab"])
            database.delete_task(9)
            self.assertEqual(database.get_tasks(), [])


class ModelTests(unittest.TestCase):
    def test_prediction_and_missing_file(self):
        self.assertIn(ml_model.predict_priority(2, 5, "Assignment"), {"High", "Medium", "Low"})
        self.assertIn(ml_model.predict_priority(8, 1, "Other"), {"High", "Medium", "Low"})
        with tempfile.TemporaryDirectory() as temp, patch.object(ml_model, "MODEL_PATH", Path(temp) / "missing.pkl"):
            self.assertEqual(ml_model.estimate_priority(1, 2, "Exam"), ("High", False))
            with self.assertRaisesRegex(RuntimeError, "missing"):
                ml_model.predict_priority(1, 2, "Exam")


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 1, 5, 16, 1)
        self.timed_tasks = [
            Task(1, "Paper", "2026-01-05", 2, "Low", "Pending", "Assignment"),
            Task(2, "Exam", "2026-01-06", 5, "High", "Pending", "Exam"),
            Task(3, "Catch-up", "2026-01-04", 1, "High", "Missed", "Reading"),
            Task(4, "Finished", "2026-01-05", 8, "High", "Completed", "Project"),
        ]
        self.blocks = [
            UnavailablePeriod(1, "Lecture", "2026-01-05", "17:00", "18:30"),
            UnavailablePeriod(2, "Lab", "2026-01-05", "18:00", "19:00"),
        ]

    def test_deadlines_split_work_and_skip_overlapping_commitments(self):
        slots, unfinished = generate_schedule(self.timed_tasks, unavailable_times=self.blocks, now=self.now)
        self.assertFalse(unfinished)
        self.assertEqual(
            [(slot["Task"], slot["Date"], slot["Start"], slot["End"]) for slot in slots],
            [
                ("Paper", "2026-01-05", "16:30", "17:00"),
                ("Paper", "2026-01-05", "19:00", "20:30"),
                ("Exam", "2026-01-05", "20:30", "21:00"),
                ("Exam", "2026-01-06", "16:00", "20:30"),
                ("Catch-up", "2026-01-06", "20:30", "21:00"),
                ("Catch-up", "2026-01-07", "16:00", "16:30"),
            ],
        )
        self.assertIn("recovery", generate_explanations(self.timed_tasks, slots, unfinished)[-1])

    def test_partial_task_and_deadline_pressure_share_same_capacity(self):
        task = Task(1, "Paper", "2026-01-05", 3, "High", "Pending", "Assignment")
        slots, unfinished = generate_schedule([task], unavailable_times=self.blocks, now=self.now)
        self.assertEqual(sum(slot["Duration"] for slot in slots), 2.5)
        self.assertEqual(unfinished[0]["remaining_minutes"], 30)
        workload = analyze_workload([task], unavailable_times=self.blocks, now=self.now)
        self.assertEqual(workload["daily"]["2026-01-05"]["available_hours"], 2.5)
        self.assertEqual(workload["first_tight_deadline"], "2026-01-05")
        self.assertEqual(workload["workload_status"], "Overloaded")

    def test_exact_boundary_priority_tie_and_horizon(self):
        tasks = [
            Task(1, "Low", "2026-01-06", 1, "Low", "Pending", "Reading"),
            Task(2, "High", "2026-01-06", 1, "High", "Pending", "Exam"),
            Task(3, "Later", "2026-01-20", 1, "High", "Pending", "Project"),
        ]
        slots, unfinished = generate_schedule(
            tasks, time(16), time(17), days=1, now=self.now.replace(minute=0),
        )
        self.assertEqual([(slot["Task"], slot["Start"], slot["End"]) for slot in slots],
                         [("High", "16:00", "17:00")])
        self.assertEqual([item["task"] for item in unfinished], ["Low", "Later"])


class AppTests(unittest.TestCase):
    def test_student_workflow(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(database, "DB_PATH", Path(temp) / "app.db"):
            app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=35).run()

            def run(interaction):
                interaction.run()
                self.assertFalse(app.exception, [error.message for error in app.exception])

            def page(name):
                run(app.radio[0].set_value(name))

            def button(label):
                run(next(widget for widget in app.button if widget.label == label).click())

            self.assertFalse(app.exception)
            self.assertEqual(len(app.metric), 6)
            page("Tasks")
            app.text_input[0].set_value("Algorithms assignment")
            app.date_input[0].set_value(date.today() + timedelta(days=1))
            button("Add task")
            self.assertEqual(database.get_tasks()[0].name, "Algorithms assignment")

            app.text_input[1].set_value("Algorithms project")
            app.selectbox[1].set_value("Project")
            app.number_input[1].set_value(2.0)
            deadline = date.today() + timedelta(days=2)
            app.date_input[1].set_value(deadline)
            button("Save changes")
            task = database.get_tasks()[0]
            self.assertEqual((task.name, task.category, task.deadline, task.duration),
                             ("Algorithms project", "Project", deadline.isoformat(), 2.0))
            self.assertEqual(task.priority, ml_model.predict_priority(2, 2.0, "Project"))

            page("Availability")
            app.text_input[0].set_value("Lecture")
            app.date_input[0].set_value(deadline)
            button("Add commitment")
            self.assertEqual(database.get_unavailable_times()[0].title, "Lecture")

            page("Planner")
            button("Generate schedule")
            schedule = app.session_state["plan"][1]
            self.assertTrue(schedule)
            selected = date.fromisoformat(schedule[0]["Date"])
            run(next(widget for widget in app.date_input if widget.label == "Planner date").set_value(selected))
            self.assertIn("Scheduled hours", [metric.label for metric in app.metric])

            page("Analytics")
            self.assertEqual(len(app.get("vega_lite_chart")), 4)
            self.assertIn("Free time", [metric.label for metric in app.metric])

            page("Tasks")
            button("Mark completed")
            self.assertEqual(database.get_tasks()[0].status, "Completed")
            page("Planner")
            button("Generate schedule")
            self.assertEqual(app.session_state["plan"][1], [])
            page("Tasks")
            button("Mark pending")
            self.assertEqual(database.get_tasks()[0].status, "Pending")
            button("Delete task")
            button("Confirm deletion")
            self.assertEqual(database.get_tasks(), [])
            page("Availability")
            button("Remove")
            self.assertEqual(database.get_unavailable_times(), [])


if __name__ == "__main__":
    unittest.main()
