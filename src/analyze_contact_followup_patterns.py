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
print("CUSTOMER FOLLOW-UP FREQUENCY AND REWORK ANALYSIS")
print("=" * 75)

# ------------------------------------------------------------
# 1. LOAD INPUTS
# ------------------------------------------------------------

required_columns = [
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
    usecols=required_columns,
    low_memory=False
)

outcomes = pd.read_csv(OUTCOME_FILE)

if outcomes["case_id"].duplicated().any():
    raise ValueError("Duplicate application outcomes.")

tasks = tasks[
    tasks["activity"].isin(ACTIVITIES)
].copy()

tasks["case_id"] = tasks["case_id"].astype(str)
outcomes["case_id"] = outcomes["case_id"].astype(str)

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

tasks["started"] = tasks["start_count"] > 0

tasks["closed_started"] = (
    tasks["is_closed"] & tasks["started"]
)

tasks["recorded_suspension_minutes"] = (
    tasks["completed_interruption_minutes"].fillna(0)
    + tasks["suspended_until_terminal_minutes"].fillna(0)
)

# ------------------------------------------------------------
# 3. ANALYSE EACH CONTACT ACTIVITY
# ------------------------------------------------------------

application_results = []

for activity in ACTIVITIES:

    print(f"\nAnalysing: {activity}")

    group = tasks[
        tasks["activity"] == activity
    ].copy()

    # Task count and lifecycle endings per application.
    counts = (
        group.groupby("case_id")
        .agg(
            total_task_instances=(
                "task_instance_id", "nunique"
            ),

            started_task_instances=(
                "started", "sum"
            ),

            closed_task_instances=(
                "is_closed", "sum"
            ),

            ate_abort_task_instances=(
                "terminal_transition",
                lambda x: (x == "ate_abort").sum()
            ),

            complete_task_instances=(
                "terminal_transition",
                lambda x: (x == "complete").sum()
            ),

            withdraw_task_instances=(
                "terminal_transition",
                lambda x: (x == "withdraw").sum()
            )
        )
        .reset_index()
    )

    # Duration calculations use only closed tasks
    # with an observed start.
    eligible = group[
        group["closed_started"]
    ].copy()

    durations = (
        eligible.groupby("case_id")
        .agg(
            cumulative_task_elapsed_minutes=(
                "schedule_to_terminal_elapsed_minutes",
                lambda x: x.sum(min_count=1)
            ),

            median_individual_task_elapsed_minutes=(
                "schedule_to_terminal_elapsed_minutes",
                "median"
            ),

            maximum_individual_task_elapsed_minutes=(
                "schedule_to_terminal_elapsed_minutes",
                "max"
            ),

            cumulative_recorded_active_minutes=(
                "recorded_active_minutes", "sum"
            ),

            cumulative_recorded_suspension_minutes=(
                "recorded_suspension_minutes", "sum"
            )
        )
        .reset_index()
    )

    metrics = counts.merge(
        durations,
        on="case_id",
        how="left",
        validate="one_to_one"
    )

    # Preserve applications with no occurrence of this activity.
    application = outcomes.merge(
        metrics,
        on="case_id",
        how="left",
        validate="one_to_one"
    )

    count_columns = [
        "total_task_instances",
        "started_task_instances",
        "closed_task_instances",
        "ate_abort_task_instances",
        "complete_task_instances",
        "withdraw_task_instances"
    ]

    for column in count_columns:
        application[column] = (
            application[column].fillna(0).astype(int)
        )

    application["activity"] = activity

    application["multiple_task_app"] = (
        application["total_task_instances"] > 1
    )

    def frequency_band(count):
        if count == 0:
            return "No activity"
        elif count == 1:
            return "1 task"
        elif count == 2:
            return "2 tasks"
        else:
            return "3+ tasks"

    application["task_frequency_band"] = (
        application["total_task_instances"]
        .apply(frequency_band)
    )

    application_results.append(application)

    print("Applications:", len(application))
    print("Applications with activity:", len(metrics))

# ------------------------------------------------------------
# 4. COMBINE APPLICATION-LEVEL DATA
# ------------------------------------------------------------

all_applications = pd.concat(
    application_results,
    ignore_index=True
)

# ------------------------------------------------------------
# 5. OUTCOME DISTRIBUTION BY TASK FREQUENCY
# ------------------------------------------------------------

print("\nCalculating outcome distribution by task frequency...")

frequency_summary = (
    all_applications.groupby(
        [
            "activity",
            "task_frequency_band",
            "outcome_label"
        ]
    )
    .agg(
        applications=("case_id", "nunique")
    )
    .reset_index()
)

frequency_totals = (
    all_applications.groupby(
        ["activity", "task_frequency_band"]
    )
    .size()
    .rename("total_applications_in_band")
    .reset_index()
)

frequency_summary = frequency_summary.merge(
    frequency_totals,
    on=["activity", "task_frequency_band"],
    how="left",
    validate="many_to_one"
)

frequency_summary["outcome_share_percent"] = (
    100
    * frequency_summary["applications"]
    / frequency_summary["total_applications_in_band"]
)

frequency_summary["outcome_share_percent"] = (
    frequency_summary["outcome_share_percent"].round(2)
)

# ------------------------------------------------------------
# 6. REPEATED TASK RATE BY OUTCOME
# ------------------------------------------------------------

repeat_summary = (
    all_applications.groupby(
        ["activity", "outcome_label"]
    )
    .agg(
        applications=("case_id", "nunique"),

        applications_with_multiple_tasks=(
            "multiple_task_app", "sum"
        ),

        median_task_instances=(
            "total_task_instances", "median"
        ),

        p90_task_instances=(
            "total_task_instances",
            lambda x: x.quantile(0.90)
        )
    )
    .reset_index()
)

repeat_summary["multiple_task_rate_percent"] = (
    100
    * repeat_summary["applications_with_multiple_tasks"]
    / repeat_summary["applications"]
).round(2)

# ------------------------------------------------------------
# 7. CUMULATIVE TASK-TIME SUMMARY
# ------------------------------------------------------------

duration_summary = (
    all_applications.groupby(
        ["activity", "outcome_label"]
    )
    .agg(
        applications=("case_id", "nunique"),

        median_cumulative_task_elapsed_minutes=(
            "cumulative_task_elapsed_minutes", "median"
        ),

        p90_cumulative_task_elapsed_minutes=(
            "cumulative_task_elapsed_minutes",
            lambda x: x.quantile(0.90)
        ),

        median_cumulative_active_minutes=(
            "cumulative_recorded_active_minutes", "median"
        ),

        median_cumulative_suspension_minutes=(
            "cumulative_recorded_suspension_minutes", "median"
        )
    )
    .reset_index()
)

duration_columns = [
    column for column in duration_summary.columns
    if column.endswith("_minutes")
]

duration_summary[duration_columns] = (
    duration_summary[duration_columns].round(2)
)

# ------------------------------------------------------------
# 8. VALIDATION
# ------------------------------------------------------------

for activity in ACTIVITIES:

    subset = all_applications[
        all_applications["activity"] == activity
    ]

    if len(subset) != len(outcomes):
        raise ValueError(
            f"Application count mismatch for {activity}"
        )

    if subset["case_id"].duplicated().any():
        raise ValueError(
            f"Duplicate applications for {activity}"
        )

# ------------------------------------------------------------
# 9. SAVE REPORTS
# ------------------------------------------------------------

outputs = {
    "application_metrics": (
        OUTPUT_DIR / "contact_followup_application_metrics.csv"
    ),

    "frequency_outcomes": (
        OUTPUT_DIR / "contact_followup_frequency_outcomes.csv"
    ),

    "repeat_outcomes": (
        OUTPUT_DIR / "contact_followup_repeat_summary.csv"
    ),

    "duration_summary": (
        OUTPUT_DIR / "contact_followup_duration_summary.csv"
    )
}

all_applications.to_csv(
    outputs["application_metrics"],
    index=False,
    encoding="utf-8-sig"
)

frequency_summary.to_csv(
    outputs["frequency_outcomes"],
    index=False,
    encoding="utf-8-sig"
)

repeat_summary.to_csv(
    outputs["repeat_outcomes"],
    index=False,
    encoding="utf-8-sig"
)

duration_summary.to_csv(
    outputs["duration_summary"],
    index=False,
    encoding="utf-8-sig"
)

# ------------------------------------------------------------
# 10. DISPLAY RESULTS
# ------------------------------------------------------------

print("\n" + "=" * 75)
print("OUTCOME DISTRIBUTION BY TASK FREQUENCY")
print("=" * 75)

print(frequency_summary.to_string(index=False))

print("\n" + "=" * 75)
print("MULTIPLE TASK RATE BY OUTCOME")
print("=" * 75)

print(repeat_summary.to_string(index=False))

print("\n" + "=" * 75)
print("CUMULATIVE TASK-TIME BY OUTCOME")
print("=" * 75)

print(duration_summary.to_string(index=False))

print("\nGENERATED REPORTS")

for path in outputs.values():
    print(path.resolve())

print(
    f"\nExecution time: "
    f"{time.perf_counter() - start_time:.2f} seconds"
)

print("\nFOLLOW-UP PATTERN ANALYSIS COMPLETED.")
print("=" * 75)