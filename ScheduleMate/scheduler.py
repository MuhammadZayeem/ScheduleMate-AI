from datetime import datetime, date, time, timedelta

# ==========================================
# PRIORITY ORDER
# ==========================================

PRIORITY_ORDER = {
    "High": 1,
    "Medium": 2,
    "Low": 3
}


# ==========================================
# ROUND TIME TO NEXT HALF HOUR
# ==========================================

def round_to_next_half_hour(current_time):

    current_time = current_time.replace(
        second=0,
        microsecond=0
    )

    if current_time.minute < 30:
        return current_time.replace(minute=30)

    return current_time.replace(minute=0) + timedelta(hours=1)


# ==========================================
# GENERATE AUTOMATIC SCHEDULE
# ==========================================

def generate_schedule(
    tasks,
    daily_start=time(16, 0),
    daily_end=time(21, 0),
    days=7,
    unavailable_times=None
):

    today = date.today()

    current_time = round_to_next_half_hour(datetime.now())

    if unavailable_times is None:
        unavailable_times = []

    pending_tasks = [
        task for task in tasks
        if task[5] in ("Pending", "Missed")
    ]

    pending_tasks.sort(
        key=lambda task: (
            task[2],
            PRIORITY_ORDER.get(task[4], 3)
        )
    )

    schedule = []
    unscheduled = []

    daily_cursor = {}

    for task in pending_tasks:

        task_id = task[0]
        name = task[1]
        deadline = date.fromisoformat(task[2])
        duration = float(task[3])
        priority = task[4]
        status = task[5]

        if status == "Missed":

            deadline = max(
                deadline,
                today + timedelta(days=days - 1)
            )

        remaining_minutes = round(duration * 60)

        if deadline < today:

            unscheduled.append({
                "task": name,
                "reason": "Deadline has already passed"
            })

            continue

        current_day = today

        while (
            remaining_minutes > 0
            and current_day <= deadline
            and current_day < today + timedelta(days=days)
        ):

            day_start = datetime.combine(
                current_day,
                daily_start
            )

            day_end = datetime.combine(
                current_day,
                daily_end
            )

            if current_day == today:

                day_start = max(
                    day_start,
                    current_time
                )

            cursor = daily_cursor.get(
                current_day,
                day_start
            )

            blocked_periods = []

            for period in unavailable_times:

                if period[2] == current_day.isoformat():

                    blocked_start = datetime.combine(
                        current_day,
                        datetime.strptime(
                            period[3], "%H:%M"
                        ).time()
                    )

                    blocked_end = datetime.combine(
                        current_day,
                        datetime.strptime(
                            period[4], "%H:%M"
                        ).time()
                    )

                    blocked_periods.append(
                        (blocked_start, blocked_end)
                    )

            blocked_periods.sort()

            while remaining_minutes > 0 and cursor < day_end:

                # Skip unavailable periods
                blocking_period = next(
                    (
                        period for period in blocked_periods
                        if period[0] <= cursor < period[1]
                    ),
                    None
                )

                if blocking_period:

                    cursor = blocking_period[1]
                    continue

                # Find next unavailable period
                next_block = next(
                    (
                        period for period in blocked_periods
                        if period[0] > cursor
                    ),
                    None
                )

                available_until = day_end

                if next_block:

                    available_until = min(
                        available_until,
                        next_block[0]
                    )

                available_minutes = int(
                    (available_until - cursor).total_seconds() / 60
                )

                if available_minutes <= 0:
                    break

                allocated_minutes = min(
                    remaining_minutes,
                    available_minutes
                )

                end_time = cursor + timedelta(
                    minutes=allocated_minutes
                )

                schedule.append({

                    "Task ID": task_id,
                    "Task": name,

                    "Date": current_day.strftime("%Y-%m-%d"),

                    "Start": cursor.strftime("%I:%M %p"),

                    "End": end_time.strftime("%I:%M %p"),

                    "Duration": allocated_minutes / 60,

                    "Priority": priority

                })

                cursor = end_time

                remaining_minutes -= allocated_minutes

            daily_cursor[current_day] = cursor

            current_day += timedelta(days=1)

        if remaining_minutes > 0:

            unscheduled.append({

                "task": name,

                "reason": (
                    f"Not enough available time before {deadline}"
                )

            })

    return schedule, unscheduled


# ==========================================
# GENERATE SCHEDULING EXPLANATIONS
# ==========================================

def generate_explanations(tasks, schedule, unscheduled):

    explanations = []

    # Explain scheduled tasks
    for task in tasks:

        task_id = task[0]
        name = task[1]
        deadline = task[2]
        priority = task[4]
        status = task[5]

        task_slots = [
            slot for slot in schedule
            if slot["Task ID"] == task_id
        ]

        if task_slots:

            if status == "Missed":

                reason = (
                    f"{name} was previously missed, "
                    "so it was included in the new schedule."
                )

            else:

                reason = (
                    f"{name} was scheduled because it has a "
                    f"{priority} priority and a deadline of {deadline}."
                )

            for slot in task_slots:

                reason += (
                    f" Scheduled on {slot['Date']} "
                    f"from {slot['Start']} to {slot['End']}."
                )

            explanations.append(reason)

    # Explain unscheduled tasks
    for item in unscheduled:

        explanations.append(
            f"{item['task']} could not be scheduled: "
            f"{item['reason']}."
        )

    return explanations
def generate_task_advice(tasks):

    from datetime import date

    advice = []

    # Get today's date
    today = date.today()

    # Select only pending and missed tasks
    pending_tasks = [
        task for task in tasks
        if task[5] in ("Pending", "Missed")
    ]

    # Check if there are any pending tasks
    if not pending_tasks:
        return ["Great! You have no pending tasks."]

    # Sort tasks by deadline and priority
    pending_tasks.sort(
        key=lambda task: (
            task[2],
            PRIORITY_ORDER.get(task[4], 3)
        )
    )

    # Analyze each task
    for task in pending_tasks:

        name = task[1]
        deadline = date.fromisoformat(task[2])
        priority = task[4]
        status = task[5]

        days_left = (deadline - today).days

        if status == "Missed" or days_left < 0:

            advice.append(
                f"'{name}' has been missed. "
                "You should reschedule it."
            )

        elif days_left == 0:

            advice.append(
                f"'{name}' is due today. "
                "Complete it as soon as possible."
            )

        elif days_left == 1:

            advice.append(
                f"'{name}' is due tomorrow. "
                "Give it high attention."
            )

        elif days_left <= 3:

            advice.append(
                f"'{name}' is due in {days_left} days. "
                "Start working on it soon."
            )

        elif priority == "High":

            advice.append(
                f"'{name}' has high priority. "
                "Try to complete it early."
            )

    # Recommend the first task in the sorted list
    first_task = pending_tasks[0]

    advice.insert(
        0,
        f"Recommended next task: {first_task[1]}"
    )

    return advice
def analyze_workload(tasks, daily_start=time(16, 0), daily_end=time(21, 0), days=7):

    pending_tasks = [
        task for task in tasks
        if task[5] in ("Pending", "Missed")
    ]

    total_tasks = len(pending_tasks)

    total_hours = sum(
        task[3] for task in pending_tasks
    )

    daily_available_hours = (
        datetime.combine(date.today(), daily_end)
        - datetime.combine(date.today(), daily_start)
    ).total_seconds() / 3600

    available_hours = daily_available_hours * days

    if total_hours > available_hours:
        workload_status = "Overloaded"
    else:
        workload_status = "Manageable"

    return {
        "total_tasks": total_tasks,
        "total_hours": total_hours,
        "available_hours": available_hours,
        "workload_status": workload_status
    }