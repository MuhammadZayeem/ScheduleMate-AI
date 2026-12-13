import streamlit as st
import pandas as pd
import joblib
from ml_model import predict_priority

from datetime import date, time

from scheduler import (
    generate_schedule,
    generate_explanations,
    generate_task_advice,
    analyze_workload
)

from database import (
    create_table,
    create_unavailable_table,
    add_task,
    get_tasks,
    update_expired_tasks,
    update_task,
    update_task_status,
    delete_task,
    add_unavailable_time,
    get_unavailable_times,
    delete_unavailable_time
)
# Load the trained machine learning model
model_data = joblib.load("priority_model.pkl")

priority_model = model_data["model"]
priority_label_encoder = model_data["label_encoder"]


# ==========================================
# INITIALIZE DATABASE
# ==========================================

create_table()
create_unavailable_table()
# Automatically mark overdue pending tasks as missed
updated_count = update_expired_tasks()

if updated_count > 0:

    st.session_state.pop("schedule", None)
    st.session_state.pop("unscheduled", None)
    st.session_state.pop("explanations", None)


# ==========================================
# PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="ScheduleMate AI",
    page_icon="📅",
    layout="wide"
)


# ==========================================
# APPLICATION HEADING
# ==========================================

st.title("📅 ScheduleMate AI")

st.subheader(
    "Your Intelligent Personal Scheduling Assistant"
)

st.write(
    "Manage your tasks, organize your time, "
    "and let ScheduleMate create your weekly schedule."
)

st.divider()


# ==========================================
# FUNCTION TO CLEAR OLD SCHEDULE
# ==========================================

def clear_schedule():

    st.session_state.pop("schedule", None)
    st.session_state.pop("unscheduled", None)
    st.session_state.pop("explanations", None)


# ==========================================
# ADD NEW TASK WITH ML PRIORITY PREDICTION
# ==========================================

st.header("➕ Add a New Task")

with st.form("task_form"):

    task_name = st.text_input("Enter Task Name")

    category = st.selectbox(
        "Select Task Category",
        ["Assignment", "Exam", "Project", "Reading"]
    )

    deadline = st.date_input(
        "Select Deadline",
        min_value=date.today()
    )

    duration = st.number_input(
        "Estimated Duration (hours)",
        min_value=0.5,
        value=1.0,
        step=0.5
    )

    submitted = st.form_submit_button("Add Task")

    if submitted:

        if not task_name.strip():
            st.warning("Please enter a task name.")

        else:
            try:
                # Calculate remaining days
                days_left = (deadline - date.today()).days

                # Predict priority using the trained ML model
                predicted_priority = predict_priority(
                    days_left,
                    duration,
                    category
                )

                # Save task and its predicted priority
                add_task(
                    task_name.strip(),
                    str(deadline),
                    float(duration),
                    predicted_priority,
                    category
                )

                # Clear previously generated schedule
                clear_schedule()

                st.success("Task added successfully!")

                st.info(
                    f"🤖 AI Predicted Task Priority: {predicted_priority}"
                )

                st.rerun()

            except Exception as e:
                st.error(f"Unable to add task: {e}")

# ==========================================
# DISPLAY TASKS
# ==========================================

st.header("📋 My Tasks")

tasks = get_tasks()

if tasks:

    for task in tasks:

        task_id = task[0]
        name = task[1]
        deadline = task[2]
        duration = task[3]
        priority = task[4]
        status = task[5]
        category = task[6]

        with st.expander(
            f"{name} — {status}"
        ):

            st.write(f"**Deadline:** {deadline}")
            st.write(f"**Category:** {category}")
            st.write(f"**Duration:** {duration} hours")
            st.write(f"**AI Predicted Priority:** {priority}")
            st.write(f"**Status:** {status}")
            col1, col2 = st.columns(2)


            # MARK COMPLETED / PENDING

            with col1:

                if status != "Completed":

                    if st.button(
                        "Mark Completed",
                        key=f"complete_{task_id}"
                    ):

                        update_task_status(
                            task_id,
                            "Completed"
                        )

                        clear_schedule()

                        st.rerun()


                if status != "Pending":

                    if st.button(
                        "Mark Pending",
                        key=f"pending_{task_id}"
                    ):

                        update_task_status(
                            task_id,
                            "Pending"
                        )

                        clear_schedule()

                        st.rerun()


            # DELETE TASK

            with col2:

                if st.button(
                    "Delete Task",
                    key=f"delete_{task_id}"
                ):

                    delete_task(task_id)

                    clear_schedule()

                    st.rerun()


            # EDIT TASK

            st.subheader("✏️ Edit Task")

            with st.form(f"edit_form_{task_id}"):

                new_name = st.text_input(
                    "Task Name",
                    value=name,
                    key=f"name_{task_id}"
                )

                new_category = st.selectbox(
                    "Category",
                    ["Assignment", "Exam", "Project", "Reading"],
                    index=(
                        ["Assignment", "Exam", "Project", "Reading"].index(
                            task[6]
                        )
                        if task[6] in ["Assignment", "Exam", "Project", "Reading"]
                        else 0
                    ),
                    key=f"category_{task_id}"
                )

                new_deadline = st.date_input("Deadline",
                   value=date.fromisoformat(deadline),
                   key=f"deadline_{task_id}")


                new_duration = st.number_input(
                    "Duration (hours)",
                    min_value=0.5,
                    value=float(duration),
                    step=0.5,
                    key=f"duration_{task_id}"
                )

                save_changes = st.form_submit_button(
                    "Save Changes"
                )

                if save_changes:

                    if new_name.strip():

                        days_left = (
                            new_deadline - date.today()
                        ).days

                        new_predicted_priority = predict_priority(
                            days_left,
                            new_duration,
                            new_category
                        )

                        update_task(
                            task_id,
                            new_name.strip(),
                            str(new_deadline),
                            new_duration,
                            new_predicted_priority,
                            new_category
                        )

                        clear_schedule()

                        st.success(
                            f"Task updated successfully! "
                            f"Predicted Priority: {new_predicted_priority}"
                        )

                        st.rerun()

                    else:

                        st.warning(
                            "Task name cannot be empty."
                        )

        st.divider()


else:

    st.info(
        "No tasks added yet. Add your first task above!"
    )

# --------------------------------
# AI TASK ADVISOR
# --------------------------------

st.header("🤖 AI Task Advisor")

st.write(
    "Let ScheduleMate analyze your tasks "
    "and recommend what you should do next."
)

if tasks:

    advice = generate_task_advice(tasks)

    st.subheader("🧠 Personalized Recommendations")

    for recommendation in advice:

        st.info(recommendation)

else:

    st.success("Add some tasks to receive recommendations!")

# ==========================================
# AUTOMATIC SCHEDULING
# ==========================================

st.header("🧠 Generate My Weekly Schedule")
# ==========================================
# UNAVAILABLE TIME MANAGEMENT
# ==========================================

st.header("🚫 Manage Unavailable Times")

st.write(
    "Add university classes, meetings, appointments "
    "or other commitments."
)

with st.form("unavailable_form"):

    title = st.text_input("Commitment Name")

    selected_date = st.date_input(
        "Select Date",
        min_value=date.today(),
        key="unavailable_date"
    )

    col1, col2 = st.columns(2)

    with col1:

        start_time = st.time_input(
            "Start Time",
            value=time(9, 0),
            key="unavailable_start"
        )

    with col2:

        end_time = st.time_input(
            "End Time",
            value=time(10, 0),
            key="unavailable_end"
        )

    save_unavailable = st.form_submit_button(
        "Add Unavailable Time"
    )

    if save_unavailable:

        if not title.strip():

            st.warning("Please enter a commitment name.")

        elif start_time >= end_time:

            st.error("End time must be later than start time.")

        else:

            add_unavailable_time(
                title,
                str(selected_date),
                start_time.strftime("%H:%M"),
                end_time.strftime("%H:%M")
            )

            st.session_state.pop("schedule", None)
            st.session_state.pop("unscheduled", None)

            st.success("Unavailable time added successfully!")

            st.rerun()


# Display saved unavailable periods

st.subheader("📋 Your Unavailable Times")

unavailable_periods = get_unavailable_times()

if unavailable_periods:

    for period in unavailable_periods:

        period_id = period[0]
        title = period[1]
        selected_date = period[2]
        start = period[3]
        end = period[4]

        col1, col2 = st.columns([4, 1])

        with col1:

            st.write(
                f"**{title}** | {selected_date} | "
                f"{start} - {end}"
            )

        with col2:

            if st.button(
                "Delete",
                key=f"delete_unavailable_{period_id}"
            ):

                delete_unavailable_time(period_id)

                st.session_state.pop("schedule", None)
                st.session_state.pop("unscheduled", None)

                st.rerun()

else:

    st.info("No unavailable times added yet.")
st.write(
    "Let ScheduleMate intelligently organize "
    "your pending and missed tasks."
)

col1, col2 = st.columns(2)

with col1:

    daily_start = st.time_input(
        "Available From",
        value=time(16, 0)
    )

with col2:

    daily_end = st.time_input(
        "Available Until",
        value=time(21, 0)
    )


if st.button(
    "🚀 Generate My Schedule",
    use_container_width=True
):

    if daily_start >= daily_end:

        st.error(
            "End time must be later than start time."
        )

    else:

        tasks = get_tasks()

        unavailable_periods = get_unavailable_times()

        schedule, unscheduled = generate_schedule(
            tasks,
            daily_start,
            daily_end,
            unavailable_times=unavailable_periods
)

        explanations = generate_explanations(
            tasks,
            schedule,
            unscheduled
        )

        st.session_state["schedule"] = schedule

        st.session_state["unscheduled"] = unscheduled

        st.session_state["explanations"] = explanations


# ==========================================
# DISPLAY GENERATED SCHEDULE
# ==========================================

if "schedule" in st.session_state:

    schedule = st.session_state["schedule"]

    unscheduled = st.session_state["unscheduled"]

    st.divider()

    st.header("📅 Your Weekly Schedule")

    if schedule:

        schedule_df = pd.DataFrame(schedule)

        st.dataframe(
            schedule_df,
            use_container_width=True,
            hide_index=True
        )

        st.success(
            "Your schedule has been generated successfully!"
        )

    else:

        st.info(
            "No tasks could be scheduled."
        )


    # ======================================
    # UNSCHEDULED TASKS
    # ======================================

    if unscheduled:

        st.subheader(
            "⚠️ Tasks That Could Not Be Scheduled"
        )

        for task in unscheduled:

            st.warning(
                f"{task['task']}: {task['reason']}"
            )


    # ======================================
    # AI SCHEDULING EXPLANATIONS
    # ======================================

    explanations = st.session_state.get(
        "explanations",
        []
    )

    if explanations:

        st.divider()

        st.header(
            "🧠 ScheduleMate's Decisions"
        )

        st.write(
            "Understand why ScheduleMate organized "
            "your tasks this way."
        )

        for explanation in explanations:

            st.info(explanation)


# ==========================================
# APPLICATION FOOTER
# ==========================================

st.divider()

st.caption(
    "ScheduleMate AI | Your Intelligent Personal "
    "Scheduling Assistant"
)
# --------------------------------
# WORKLOAD ANALYSIS
# --------------------------------

st.header("📊 Workload Analysis")

st.write(
    "ScheduleMate analyzes your pending workload "
    "and compares it with your available time."
)

if tasks:

    workload = analyze_workload(
        tasks,
        daily_start,
        daily_end
    )

    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric(
            "Pending Tasks",
            workload["total_tasks"]
        )

    with col2:
        st.metric(
            "Total Workload",
            f"{workload['total_hours']} hours"
        )

    with col3:
        st.metric(
            "Available Hours",
            f"{workload['available_hours']} hours"
        )

    if workload["workload_status"] == "Overloaded":

        st.error(
            "⚠️ Your workload exceeds your available time!"
        )

    else:

        st.success(
            "✅ Your workload is manageable."
        )

else:

    st.info("Add tasks to analyze your workload.")
# --------------------------------
# DAILY PLANNER
# --------------------------------

st.header("📅 Daily Planner")

st.write(
    "Select a date to view your scheduled tasks for that day."
)

if "schedule" in st.session_state:

    selected_date = st.date_input(
        "Select Date",
        value=date.today()
    )

    daily_tasks = [
        slot for slot in st.session_state["schedule"]
        if str(slot["Date"]) == str(selected_date)
    ]

    if daily_tasks:

        st.subheader(
            f"Tasks for {selected_date.strftime('%A, %d %B %Y')}"
        )

        st.dataframe(
            daily_tasks,
            use_container_width=True
        )

        total_daily_hours = sum(
            float(task["Duration"])
            for task in daily_tasks
        )

        st.metric(
            "Total Scheduled Hours",
            f"{total_daily_hours} hours"
        )

    else:
        st.info("No tasks scheduled for this date.")

else:
    st.info("Generate a schedule first to use the Daily Planner.")