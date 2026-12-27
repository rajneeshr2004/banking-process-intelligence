from pathlib import Path
import pandas as pd
import time

TASK_FILE = Path("data/processed/workflow_task_instances.csv")
OUTCOME_FILE = Path("reports/application_outcomes.csv")
OUTPUT_DIR = Path("reports")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

ACTIVITIES = [
    "W_Call after offers",
    "W_Call incomplete files"
]

start_time = time.perf_counter()

print("=" * 75)
print("CUSTOMER CONTACT DURATION BY APPLICATION OUTCOME")
print("=" * 75)

# ------------------------------------------------------------
# 1. LOAD DATA
# ------------------------------------------------------------

required = [
    "task_instance_id",
    "case_id",
    "activity",
    "terminal_transition",
    "is_closed",
    "start_count",
    "schedule_to_terminal_elapsed_minutes",
    "recorded_active_minutes",
    "completed_interruption_minutes",
    "suspended_until_terminal_minutes"
]

tasks = pd.read_csv(
    TASK_FILE,
    usecols=required,
    low_memory=False
)

outcomes = pd.read_csv(OUTCOME_FILE)

if outcomes["case_id"].duplicated().any():
    raise ValueError("Duplicate application outcomes.")

tasks = tasks[
    tasks["activity"].isin(ACTIVITIES)
].copy()

# ------------------------------------------------------------
# 2. CONVERT DATA TYPES
# ------------------------------------------------------------

tasks["is_closed"] = (
    tasks["is_closed"]
    .astype(str)
    .str.lower()
    .map({"true": True, "false": False})
)

if tasks["is_closed"].isna().any():
    raise ValueError("Invalid task closure indicators.")

numeric_columns = [
    "start_count",
    "schedule_to_terminal_elapsed_minutes",
    "recorded_active_minutes",
    "completed_interruption_minutes",
    "suspended_until_terminal_minutes"
]

for column in numeric_columns:
    tasks[column] = pd.to_numeric(
        tasks[column],
        errors="coerce"
    )

tasks["total_recorded_suspension_minutes"] = (
    tasks["completed_interruption_minutes"].fillna(0)
    + tasks["suspended_until_terminal_minutes"].fillna(0)
)

tasks["started"] = tasks["start_count"] > 0

# ------------------------------------------------------------
# 3. APPLICATION-LEVEL AGGREGATION
# ------------------------------------------------------------

application_records = []

for activity in ACTIVITIES:

    print(f"\nProcessing {activity}...")

    group = tasks[
        tasks["activity"] == activity
    ].copy()

    # Only completed tasks with recorded starts are used
    # for comparable elapsed-time statistics.
    started_closed = group[
        group["is_closed"] & group["started"]
    ].copy()

    # All closed tasks, including those withdrawn before start.
    closed = group[group["is_closed"]].copy()

    # Aggregate task counts independently.
    task_counts = group.groupby("case_id").agg(
        total_task_instances=("task_instance_id", "nunique"),

        closed_task_instances=("is_closed", "sum"),

        started_task_instances=("started", "sum")
    )

    # Application-level duration statistics.
    if not started_closed.empty:

        durations = (
            started_closed.groupby("case_id")
            .agg(
                median_started_task_elapsed_minutes=(
                    "schedule_to_terminal_elapsed_minutes",
                    "median"
                ),

                p90_started_task_elapsed_minutes=(
                    "schedule_to_terminal_elapsed_minutes",
                    lambda x: x.quantile(0.90)
                ),

                maximum_started_task_elapsed_minutes=(
                    "schedule_to_terminal_elapsed_minutes",
                    "max"
                ),

                median_recorded_active_minutes=(
                    "recorded_active_minutes",
                    "median"
                ),

                median_recorded_suspension_minutes=(
                    "total_recorded_suspension_minutes",
                    "median"
                ),

                maximum_recorded_suspension_minutes=(
                    "total_recorded_suspension_minutes",
                    "max"
                ),

                cumulative_recorded_active_minutes=(
                    "recorded_active_minutes",
                    "sum"
                ),

                cumulative_recorded_suspension_minutes=(
                    "total_recorded_suspension_minutes",
                    "sum"
                )
            )
        )

        metrics = task_counts.join(
            durations,
            how="left"
        )

    else:
        metrics = task_counts.copy()

    metrics = metrics.reset_index()

    metrics["activity"] = activity

    application_records.append(metrics)

# ------------------------------------------------------------
# 4. COMBINE AND JOIN OUTCOMES
# ------------------------------------------------------------

application_metrics = pd.concat(
    application_records,
    ignore_index=True
)

application = application_metrics.merge(
    outcomes[
        ["case_id", "outcome_label"]
    ],
    on="case_id",
    how="left",
    validate="many_to_one"
)

if application["outcome_label"].isna().any():
    raise ValueError("Some applications have no outcome record.")

# ------------------------------------------------------------
# 5. GROUP BY ACTIVITY AND OUTCOME
# ------------------------------------------------------------

print("\nCalculating application-level outcome comparisons...")

summary = (
    application.groupby(
        ["activity", "outcome_label"]
    )
    .agg(
        applications=("case_id", "nunique"),

        median_task_instances=(
            "total_task_instances",
            "median"
        ),

        median_closed_tasks=(
            "closed_task_instances",
            "median"
        ),

        median_started_tasks=(
            "started_task_instances",
            "median"
        ),

        median_application_task_elapsed_minutes=(
            "median_started_task_elapsed_minutes",
            "median"
        ),

        p90_application_task_elapsed_minutes=(
            "median_started_task_elapsed_minutes",
            lambda x: x.quantile(0.90)
        ),

        median_max_task_elapsed_minutes=(
            "maximum_started_task_elapsed_minutes",
            "median"
        ),

        median_recorded_active_minutes=(
            "median_recorded_active_minutes",
            "median"
        ),

        median_recorded_suspension_minutes=(
            "median_recorded_suspension_minutes",
            "median"
        ),

        median_cumulative_active_minutes=(
            "cumulative_recorded_active_minutes",
            "median"
        ),

        median_cumulative_suspension_minutes=(
            "cumulative_recorded_suspension_minutes",
            "median"
        )
    )
    .reset_index()
)

duration_columns = [
    column for column in summary.columns
    if column.endswith("_minutes")
]

summary[duration_columns] = summary[duration_columns].round(2)

# ------------------------------------------------------------
# 6. SAVE OUTPUTS
# ------------------------------------------------------------

application_output = (
    OUTPUT_DIR / "contact_duration_application_level.csv"
)

summary_output = (
    OUTPUT_DIR / "contact_duration_by_outcome.csv"
)

application.to_csv(
    application_output,
    index=False,
    encoding="utf-8-sig"
)

summary.to_csv(
    summary_output,
    index=False,
    encoding="utf-8-sig"
)

# ------------------------------------------------------------
# 7. DISPLAY RESULTS
# ------------------------------------------------------------

print("\n" + "=" * 75)
print("APPLICATION-LEVEL DURATION COMPARISON")
print("=" * 75)

print(summary.to_string(index=False))

print("\nGENERATED REPORTS")
print(application_output.resolve())
print(summary_output.resolve())

print(
    f"\nExecution time: "
    f"{time.perf_counter() - start_time:.2f} seconds"
)

print("\nANALYSIS COMPLETED SUCCESSFULLY.")
print("=" * 75)