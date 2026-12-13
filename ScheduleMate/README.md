# ScheduleMate AI

ScheduleMate AI helps university students manage coursework and build a study plan around deadlines, estimated effort, and commitments. The dashboard shows task counts, upcoming deadlines, open high-priority work, and advice. The planner includes weekly and daily views, explanations, and any work that still needs time.

## Run on Windows

From PowerShell, open the folder containing `app.py`. Use Python 3.13.

```powershell
py -3.13 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe -m streamlit run app.py
```

If the project environment is already set up, run the last command directly. Streamlit prints the local browser address. The app opens `schedule.db` beside `app.py`; a fresh checkout creates an empty database. Existing databases with legacy task categories or commitment columns are supported. This workspace includes a verified local snapshot, `schedule.backup.db`, taken before the upgrade. Both databases are ignored by Git.

## Demonstration

1. Open **Tasks** and add an assignment, exam, project, or reading with a deadline and estimated hours. The app predicts a priority when you add or save changes to a task.
2. Set **Daily working hours** in the sidebar and open **Availability** to block time for a class or meeting.
3. Open **Planner** and choose **Generate schedule**. Review the weekly plan, choose a date in the daily planner, and open **Decisions** to see how the planner handled each task.
4. Use **Dashboard** for deadlines and advice and **Analytics** for task counts, hours due each day, weekly free time, and scheduled hours after generating a plan.

Schedules are held in the current Streamlit session. Generate a fresh plan when task details, commitments, working hours, or the planning date change. A past-due Pending task becomes Missed on the next app run. Moving its deadline to today or later returns it to Pending. You can also complete, reopen, or delete tasks.

## How the scheduling agent works

The agent reads current tasks and commitments, builds free intervals from the chosen working hours, and removes today’s elapsed time and any blocked periods. Today starts at the next half-hour boundary when the current time falls between boundaries.

It allocates pending tasks by earliest deadline, with predicted priority breaking ties. It can use several free intervals or several days for one task. Completed tasks are excluded. Missed tasks can use remaining time after pending tasks have been considered. The seven-day horizon starts today. Pending tasks with deadlines beyond that horizon can still use this week’s free time. If only part of a task fits, the planner keeps the sessions that fit and shows the exact minutes still needed.

The Task Advisor uses deadline urgency, high priority, missed tasks, and workload capacity. Analytics uses the same free intervals as the planner and checks cumulative capacity against each deadline. For your viva, explain that the decision tree predicts a priority label, while the agent uses deterministic rules to produce actions and explanations.

## Priority model

The scikit-learn pipeline uses `days_left`, `duration`, and `category`. It standardizes numeric features, one-hot encodes categories, and uses a depth-three decision tree to predict High, Medium, or Low. Joblib stores the fitted preprocessing pipeline and label encoder together. When the model file is unavailable, the app displays a warning and uses a deadline-and-effort estimate.

```powershell
.\venv\Scripts\python.exe train_model.py --evaluate-only
.\venv\Scripts\python.exe train_model.py
```

Five-fold stratified cross-validation on the 24 distinct labeled examples classified **19 of 24 correctly (79.2%)**. The dataset has nine High, seven Medium, and eight Low examples. These results describe performance on this dataset. Accuracy on new students’ tasks is unknown. After evaluation, training fits the shipped model on all 24 examples. Use `--output` to save to a different model file.

## Code and tests

| File | Responsibility |
| --- | --- |
| `app.py` | Streamlit navigation, task and commitment forms, dashboard, planner, and analytics |
| `database.py` | SQLite schema, migration, and persistence |
| `scheduler.py` | Free time, scheduling, decision explanations, advice, and workload |
| `ml_model.py` | Joblib loading, prediction, and fallback rules |
| `train_model.py` | Cross-validation and training from `cleaned_data.csv` |
| `test_schedulemate.py` | Database, model, scheduling, and Streamlit interaction tests |

The UI uses Streamlit charts, with Pandas for tabular data, SQLite for storage, and scikit-learn and Joblib for machine learning.

```powershell
.\venv\Scripts\python.exe -m unittest -v test_schedulemate
.\venv\Scripts\python.exe test_prediction.py
```

The tests use temporary databases and do not change your saved tasks.
