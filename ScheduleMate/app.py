import math
import sqlite3
from datetime import date, datetime, time

import pandas as pd
import streamlit as st

from database import (
    add_task, add_unavailable_time, create_table, delete_task, delete_unavailable_time,
    get_tasks, get_unavailable_times, update_expired_tasks, update_task, update_task_status,
)
from ml_model import CATEGORIES, estimate_priority, get_model
from scheduler import analyze_workload, generate_explanations, generate_schedule, generate_task_advice


st.set_page_config(page_title="ScheduleMate AI", page_icon="📅", layout="wide")

PAGE_OPTIONS = {
    "Dashboard": "🏠",
    "Tasks": "📝",
    "Planner": "📅",
    "Availability": "🕒",
    "Analytics": "📊",
}
PRIORITY_BADGES = {"High": "red", "Medium": "orange", "Low": "green"}


def priority_badge(priority):
    return f":{PRIORITY_BADGES.get(priority, 'gray')}-badge[{priority}]"


def table(rows):
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)


def write_change(action, args, message):
    try:
        action(*args)
    except (sqlite3.Error, ValueError):
        st.error("Could not save this change. Check your input and try again.")
        return
    st.session_state.pop("plan", None)
    st.session_state["notice"] = message
    st.rerun()


def render_dashboard(tasks, workload, now):
    st.title("Dashboard")
    st.write("Keep track of deadlines and see what to work on next.")
    pending = [task for task in tasks if task.status == "Pending"]
    missed = [task for task in tasks if task.status == "Missed"]
    high = [task for task in pending + missed if task.priority == "High"]

    for column, (label, value) in zip(st.columns(3), [
        ("Total tasks", len(tasks)), ("Pending", len(pending)),
        ("Completed", sum(task.status == "Completed" for task in tasks)),
    ]):
        column.metric(label, value, border=True)
    for column, (label, value) in zip(st.columns(3), [
        ("Missed", len(missed)), ("Pending workload", f"{sum(task.duration for task in pending):g} h"),
        ("Open high priority", len(high)),
    ]):
        column.metric(label, value, border=True)

    deadlines, advisor = st.columns([3, 2], gap="large")
    with deadlines:
        st.subheader("Upcoming deadlines")
        if pending:
            table([
                {"Task": task.name, "Due": task.deadline, "Category": task.category,
                 "Hours": task.duration, "Priority": task.priority}
                for task in pending[:8]
            ])
        else:
            st.info("You have no upcoming deadlines.")
    with advisor:
        st.subheader("Task advisor")
        if workload:
            for recommendation in generate_task_advice(tasks, workload, now=now):
                st.markdown(f"- {recommendation}")
        else:
            st.info("Set valid working hours in the sidebar to see recommendations.")


def render_task_form(today, task=None):
    editing = task is not None
    categories = list(CATEGORIES)
    original_date = date.fromisoformat(task.deadline) if editing else today
    if editing and task.category not in categories:
        categories.append(task.category)

    with st.form(f"edit_{task.id}" if editing else "add_task"):
        name = st.text_input("Task name", value=task.name if editing else "", max_chars=150)
        first, second, third = st.columns(3)
        category = first.selectbox("Category", categories, index=categories.index(task.category) if editing else 0)
        deadline = second.date_input(
            "Deadline", value=original_date, min_value=min(today, original_date),
            max_value=date(max(today.year + 10, original_date.year), 12, 31),
        )
        duration = third.number_input(
            "Estimated hours", min_value=min(0.5, float(task.duration)) if editing else 0.5,
            value=float(task.duration) if editing else 1.0, step=0.5,
        )
        submitted = st.form_submit_button("Save changes" if editing else "Add task", type="primary")

    if submitted:
        if not name.strip() or not math.isfinite(duration) or duration <= 0:
            st.error("Enter a task name and a positive duration.")
            return
        if deadline < today and deadline != original_date:
            st.error("Choose today or a future date when changing a deadline.")
            return

        priority, from_model = estimate_priority((deadline - today).days, duration, category)
        details = (name.strip(), deadline.isoformat(), duration, priority, category)
        source = "model prediction" if from_model else "rule-based estimate"
        message = f"{'Task updated' if editing else 'Task added'}. Priority: {priority} ({source})."
        if editing:
            write_change(update_task, (task.id, *details), message)
        else:
            write_change(add_task, details, message)


def render_tasks(tasks, today):
    st.title("Tasks")
    st.write("Manage assignments, exams, projects, and readings.")
    with st.expander("Add a task", icon="➕", expanded=not tasks):
        render_task_form(today)

    status = st.segmented_control(
        "Filter by status", ["All", "Pending", "Completed", "Missed"], default="All", required=True,
    )
    visible = [task for task in tasks if status == "All" or task.status == status]
    if not visible:
        st.info("No tasks match this filter.")
    for task in visible:
        with st.expander(f"{task.name} · {task.status}"):
            st.markdown(f"{priority_badge(task.priority)} **{task.category}**  ·  Due {task.deadline}  ·  {task.duration:g} h")
            status_column, delete_column = st.columns(2)
            if task.status != "Completed":
                if status_column.button("Mark completed", key=f"complete_{task.id}"):
                    write_change(update_task_status, (task.id, "Completed"), "Task completed.")
            elif task.deadline >= today.isoformat():
                if status_column.button("Mark pending", key=f"pending_{task.id}"):
                    write_change(update_task_status, (task.id, "Pending"), "Task reopened.")
            elif status_column.button("Reopen as missed", key=f"pending_{task.id}"):
                write_change(update_task_status, (task.id, "Pending"), "Overdue task reopened for recovery.")

            if delete_column.button("Delete task", key=f"delete_{task.id}"):
                st.session_state["confirm_delete"] = task.id
            if st.session_state.get("confirm_delete") == task.id:
                st.warning(f"Delete {task.name}?")
                yes, cancel = st.columns(2)
                if yes.button("Confirm deletion", key=f"confirm_{task.id}", type="primary"):
                    st.session_state.pop("confirm_delete", None)
                    write_change(delete_task, (task.id,), "Task deleted.")
                if cancel.button("Cancel", key=f"cancel_{task.id}"):
                    st.session_state.pop("confirm_delete", None)
                    st.rerun()

            st.markdown("**Edit task**")
            render_task_form(today, task)


def render_availability(periods, today):
    st.title("Availability")
    st.write("Set your daily working hours in the sidebar. Block specific times for classes or other commitments.")
    with st.form("add_commitment", clear_on_submit=True):
        title = st.text_input("Commitment name", max_chars=150)
        first, second, third = st.columns(3)
        day = first.date_input("Date", min_value=today)
        start = second.time_input("Starts", time(9), step=900)
        end = third.time_input("Ends", time(10), step=900)
        if st.form_submit_button("Add commitment", type="primary"):
            if not title.strip() or start >= end:
                st.error("Enter a commitment name and choose an end time after its start.")
            else:
                write_change(
                    add_unavailable_time, (title.strip(), day.isoformat(), start.isoformat(timespec="minutes"),
                                           end.isoformat(timespec="minutes")), "Commitment added.",
                )

    st.subheader("Saved commitments")
    if not periods:
        st.info("No unavailable times have been added.")
    for period in periods:
        details, action = st.columns([4, 1])
        details.write(f"**{period.title}** · {period.date} · {period.start}–{period.end}")
        if action.button("Remove", key=f"remove_{period.id}"):
            write_change(delete_unavailable_time, (period.id,), "Commitment removed.")


def render_planner(tasks, periods, daily_start, daily_end, now, workload):
    st.title("Planner")
    st.write("Build seven days of study sessions around your deadlines and commitments.")
    if workload is None:
        st.error("Choose an end time later than the start time in the sidebar.")
        return

    signature = (tasks, periods, daily_start, daily_end, now.date())
    if st.button("Generate schedule", type="primary"):
        schedule, unfinished = generate_schedule(tasks, daily_start, daily_end, unavailable_times=periods, now=now)
        st.session_state["plan"] = (signature, schedule, unfinished, generate_explanations(tasks, schedule, unfinished))

    plan = st.session_state.get("plan")
    if not plan or plan[0] != signature:
        st.info("Generate a schedule to see your weekly and daily plans.")
        return
    _, schedule, unfinished, explanations = plan
    weekly, daily, decisions = st.tabs(["Weekly plan", "Daily planner", "Decisions"])
    with weekly:
        if schedule:
            render_sessions(schedule)
        else:
            st.info("There are no study sessions in this plan.")
        render_unfinished(unfinished)
    with daily:
        first_day = now.date()
        last_day = date.fromisoformat(next(reversed(workload["daily"])))
        selected = st.date_input("Planner date", min_value=first_day, max_value=last_day, key="planner_date")
        daily_sessions = [slot for slot in schedule if slot["Date"] == selected.isoformat()]
        st.metric("Scheduled hours", f"{round(sum(slot['Duration'] for slot in daily_sessions), 2):g} h", border=True)
        if daily_sessions:
            render_sessions(daily_sessions, include_date=False)
        else:
            st.info("No study sessions are planned for this date.")
        render_unfinished(unfinished)
    with decisions:
        if explanations:
            for explanation in explanations:
                st.markdown(f"- {explanation}")
        else:
            st.info("There are no scheduling decisions to explain.")


def render_sessions(slots, include_date=True):
    rows = []
    for slot in slots:
        row = {"Date": slot["Date"]} if include_date else {}
        row.update({key: slot[key] for key in ("Task", "Start", "End", "Priority")})
        row["Hours"] = round(slot["Duration"], 2)
        rows.append(row)
    table(rows)


def render_unfinished(unfinished):
    if unfinished:
        st.subheader("Unscheduled work this week")
        table([
            {"Task": item["task"], "Deadline": item["deadline"], "Priority": item["priority"],
             "Remaining minutes": item["remaining_minutes"], "Reason": item["reason"]}
            for item in unfinished
        ])


def render_analytics(tasks, workload, plan):
    st.title("Analytics")
    st.write("Compare your task mix, weekly commitments, and scheduled study hours.")
    if tasks:
        frame = pd.DataFrame(tasks, columns=tasks[0]._fields)
        for column, title, field in zip(
            st.columns(3), ["By category", "By priority", "By status"], ["category", "priority", "status"],
        ):
            column.subheader(title)
            column.bar_chart(frame[field].value_counts().rename("Tasks"), height=240)
    else:
        st.info("Add tasks to see category, priority, and status charts.")

    if workload is None:
        st.info("Set valid working hours to view workload.")
        return
    st.subheader("Weekly workload")
    first, second, third = st.columns(3)
    first.metric("Open work", f"{workload['total_hours']:g} h", border=True)
    second.metric("Free time", f"{workload['available_hours']:g} h", border=True)
    third.metric("Capacity", workload["workload_status"], border=True)
    if workload["first_tight_deadline"]:
        st.warning(f"Work due by {workload['first_tight_deadline']} exceeds the time available before that deadline.")

    st.subheader("Daily workload")
    scheduled = pd.Series(dtype=float)
    if plan and plan[1]:
        scheduled = pd.DataFrame(plan[1]).groupby("Date")["Duration"].sum()
    daily = pd.DataFrame.from_dict(workload["daily"], orient="index").rename(
        columns={"available_hours": "Free hours", "due_hours": "Hours due"},
    )
    if plan:
        daily["Scheduled hours"] = scheduled.reindex(daily.index, fill_value=0).round(2)
    daily = daily.rename_axis("Date").reset_index()
    st.bar_chart(daily, x="Date", y=list(daily.columns[1:]), stack=False)


def main():
    now = datetime.now()
    try:
        create_table()
        update_expired_tasks()
        tasks = get_tasks()
        periods = get_unavailable_times()
    except sqlite3.Error as error:
        st.error(f"ScheduleMate could not open its database. {error}")
        st.stop()

    with st.sidebar:
        st.header("ScheduleMate AI")
        page = st.radio("Navigation", list(PAGE_OPTIONS), format_func=lambda label: f"{PAGE_OPTIONS[label]}  {label}",
                        label_visibility="collapsed")
        st.divider()
        st.subheader("Daily working hours")
        daily_start = st.time_input("Available from", value=time(16), step=900, key="work_start")
        daily_end = st.time_input("Available until", value=time(21), step=900, key="work_end")
        if daily_start >= daily_end:
            st.error("End time must be later than start time.")
        try:
            get_model()
        except RuntimeError:
            st.warning("Priority model unavailable. New and edited tasks use scheduling rules.")

    workload = None
    if daily_start < daily_end:
        workload = analyze_workload(tasks, daily_start, daily_end, unavailable_times=periods, now=now)
    signature = (tasks, periods, daily_start, daily_end, now.date())
    plan = st.session_state.get("plan")
    if plan and plan[0] != signature:
        st.session_state.pop("plan")
        plan = None

    notice = st.session_state.pop("notice", None)
    if notice:
        st.success(notice)

    if page == "Dashboard":
        render_dashboard(tasks, workload, now)
    elif page == "Tasks":
        render_tasks(tasks, now.date())
    elif page == "Planner":
        render_planner(tasks, periods, daily_start, daily_end, now, workload)
    elif page == "Availability":
        render_availability(periods, now.date())
    elif page == "Analytics":
        render_analytics(tasks, workload, plan)


if __name__ == "__main__":
    main()
