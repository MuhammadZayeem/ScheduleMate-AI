from collections import defaultdict, deque
from datetime import datetime, time, timedelta

from database import Task, UnavailablePeriod


PRIORITY_ORDER = {"High": 1, "Medium": 2, "Low": 3}
PLAN_DAYS = 7


def round_to_next_half_hour(moment):
    boundary = moment.replace(minute=(moment.minute // 30) * 30, second=0, microsecond=0)
    return boundary if moment == boundary else boundary + timedelta(minutes=30)


def _minutes(start, end):
    return int((end - start).total_seconds() // 60)


def available_intervals(daily_start, daily_end, unavailable_times=(), *, now=None, days=PLAN_DAYS):
    """Return free intervals for each date, including dates with zero capacity."""
    if daily_start >= daily_end:
        raise ValueError("Choose an end time later than the start time.")
    if days < 1:
        raise ValueError("The planning window must include at least one day.")

    now = now or datetime.now()
    today = now.date()
    blocks = defaultdict(list)
    for row in unavailable_times:
        period = UnavailablePeriod(*row)
        blocks[period.date].append((time.fromisoformat(period.start), time.fromisoformat(period.end)))

    availability = {}
    for offset in range(days):
        day = today + timedelta(days=offset)
        cursor = datetime.combine(day, daily_start)
        end = datetime.combine(day, daily_end)
        if offset == 0:
            cursor = max(cursor, round_to_next_half_hour(now))

        free = availability[day.isoformat()] = []
        for block_start, block_end in sorted(blocks[day.isoformat()]):
            start = datetime.combine(day, block_start)
            stop = datetime.combine(day, block_end)
            if stop <= cursor or stop <= start:
                continue
            if start >= end:
                break
            if cursor < start:
                free.append((cursor, start))
            cursor = max(cursor, stop)
        if cursor < end:
            free.append((cursor, end))

    return availability


def _open_tasks(tasks):
    return [Task(*task) for task in tasks if task[5] in ("Pending", "Missed")]


def _sort_key(task, today):
    recovery = task.status == "Missed" or task.deadline < today
    return recovery, task.deadline, PRIORITY_ORDER.get(task.priority, 3), task.id


def generate_schedule(tasks, daily_start=time(16), daily_end=time(21),
                      days=PLAN_DAYS, unavailable_times=None, *, now=None):
    now = now or datetime.now()
    today = now.date().isoformat()
    free_by_day = {
        day: deque(intervals)
        for day, intervals in available_intervals(
            daily_start, daily_end, unavailable_times or (), now=now, days=days
        ).items()
    }
    horizon_end = next(reversed(free_by_day))
    schedule, unscheduled = [], []

    for task in sorted(_open_tasks(tasks), key=lambda task: _sort_key(task, today)):
        recovery = task.status == "Missed" or task.deadline < today
        last_day = horizon_end if recovery else min(task.deadline, horizon_end)
        remaining = round(task.duration * 60)
        required = remaining

        for day, free in free_by_day.items():
            if day > last_day or remaining <= 0:
                break
            while free and remaining > 0:
                start, end = free.popleft()
                allocated = min(remaining, _minutes(start, end))
                if allocated <= 0:
                    continue
                finish = start + timedelta(minutes=allocated)
                schedule.append({
                    "Task ID": task.id, "Task": task.name, "Date": day,
                    "Start": start.strftime("%H:%M"), "End": finish.strftime("%H:%M"),
                    "Duration": allocated / 60, "Priority": task.priority,
                })
                remaining -= allocated
                if finish < end:
                    free.appendleft((finish, end))

        if remaining > 0:
            boundary = f"by its {task.deadline} deadline" if not recovery and task.deadline <= horizon_end else "within this planning window"
            reason = f"{remaining} of {required} minutes still need time {boundary}."
            unscheduled.append({
                "task_id": task.id, "task": task.name, "priority": task.priority,
                "deadline": task.deadline, "remaining_minutes": remaining, "reason": reason,
            })

    schedule.sort(key=lambda slot: (slot["Date"], slot["Start"]))
    return schedule, unscheduled


def generate_explanations(tasks, schedule, unscheduled):
    slots_by_task = defaultdict(list)
    for slot in schedule:
        slots_by_task[slot["Task ID"]].append(slot)

    explanations = []
    for task in _open_tasks(tasks):
        slots = slots_by_task[task.id]
        if not slots:
            continue
        first = slots[0]
        if task.status == "Missed" or task.deadline < first["Date"]:
            decision = f"used recovery time after current assignments were placed. Its original deadline was {task.deadline}."
        else:
            decision = f"was placed by its {task.deadline} deadline. Its {task.priority.lower()} priority breaks ties between tasks with the same deadline."
        sessions = ", ".join(f"{slot['Date']} at {slot['Start']}–{slot['End']}" for slot in slots)
        explanations.append(f"{task.name} {decision} Sessions: {sessions}.")
    explanations.extend(f"{item['task']} has unfinished work. {item['reason']}" for item in unscheduled)
    return explanations


def analyze_workload(tasks, daily_start=time(16), daily_end=time(21), days=PLAN_DAYS,
                     unavailable_times=None, *, now=None):
    now = now or datetime.now()
    today = now.date().isoformat()
    open_tasks = _open_tasks(tasks)
    by_day = available_intervals(daily_start, daily_end, unavailable_times or (), now=now, days=days)
    due = defaultdict(int)
    for task in open_tasks:
        if task.status == "Pending" and task.deadline in by_day:
            due[task.deadline] += round(task.duration * 60)
    cumulative_free = cumulative_due = 0
    first_tight_deadline = None
    daily = {}
    for day, intervals in by_day.items():
        minutes = sum(_minutes(start, end) for start, end in intervals)
        daily[day] = {"available_hours": round(minutes / 60, 2), "due_hours": round(due[day] / 60, 2)}
        cumulative_free += minutes
        cumulative_due += due[day]
        if due[day] and cumulative_due > cumulative_free and first_tight_deadline is None:
            first_tight_deadline = day
    total_minutes = sum(round(task.duration * 60) for task in open_tasks)
    return {
        "total_tasks": len(open_tasks),
        "total_hours": round(total_minutes / 60, 2),
        "available_hours": round(cumulative_free / 60, 2),
        "workload_status": "Overloaded" if total_minutes > cumulative_free or first_tight_deadline else "Manageable",
        "capacity_gap_hours": round(max(0, total_minutes - cumulative_free) / 60, 2),
        "first_tight_deadline": first_tight_deadline,
        "missed_count": sum(task.status == "Missed" or task.deadline < today for task in open_tasks),
        "daily": daily,
    }


def generate_task_advice(tasks, workload=None, *, now=None):
    now = now or datetime.now()
    today = now.date().isoformat()
    ordered = sorted(_open_tasks(tasks), key=lambda task: _sort_key(task, today))
    if not ordered:
        return ["You’re all caught up. Add your next assignment or study session when you’re ready."]

    workload = workload or analyze_workload(tasks, now=now)
    first = ordered[0]
    if first.status == "Missed" or first.deadline < today:
        advice = [f"Recover next: {first.name} ({first.duration:g} hours). Its deadline was {first.deadline}."]
    else:
        days_left = (datetime.fromisoformat(first.deadline).date() - now.date()).days
        due = {0: "today", 1: "tomorrow"}.get(days_left, f"in {days_left} days")
        advice = [f"Start with {first.name}. It’s due {due} and needs about {first.duration:g} hours."]

    tight_day = workload["first_tight_deadline"]
    if tight_day:
        advice.append(f"Work due by {tight_day} exceeds your available time before that deadline. Open another study block or review which tasks can be moved.")
    gap = workload["capacity_gap_hours"]
    if gap:
        advice.append(f"Your open tasks need {workload['total_hours']:g} hours and you have {workload['available_hours']:g} free this week. Move or defer at least {gap:g} hours.")
    if workload["missed_count"]:
        advice.append(f"You have {workload['missed_count']} missed task(s). The planner fits them into recovery time after current deadlines.")
    high_priority = [task.name for task in ordered if task.priority == "High" and task.id != first.id]
    if high_priority:
        advice.append(f"Also reserve time for these high-priority tasks: {', '.join(high_priority[:3])}.")
    return advice
