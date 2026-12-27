from pathlib import Path
import pandas as pd
import time

# ============================================================
# CONFIGURATION
# ============================================================

TASK_FILE = Path("data/processed/workflow_task_instances.csv")
OUTCOME_FILE = Path("reports/application_outcomes.csv")
OUTPUT_DIR = Path("reports")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_TASK = OUTPUT_DIR / "call_after_offers_task_timing.csv"
OUTPUT_APPLICATION = OUTPUT_DIR / "call_after_offers_application_timing.csv"
OUTPUT_SUMMARY = OUTPUT_DIR / "call_after_offers_timing_summary.csv"

start_time = time.perf_counter()

print("=" * 75)
print("W_CALL AFTER OFFERS - TEMPORAL ALIGNMENT ANALYSIS")
print("=" * 75)

# ============================================================
# 1. LOAD INPUTS
# ============================================================

for path in [TASK_FILE, OUTCOME_FILE]:
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path.resolve()}")

tasks = pd.read_csv(TASK_FILE, low_memory=False)

outcomes = pd.read_csv(OUTCOME_FILE, low_memory=False)

task_columns = [
    "task_instance_id",
    "case_id",
    "activity",
    "terminal_transition",
    "terminal_timestamp_utc",
    "schedule_timestamp_utc",
    "is_closed"
]

outcome_columns = [
    "case_id",
    "outcome_label",
    "outcome_marker",
    "first_terminal_status_timestamp_utc"
]

if not set(task_columns).issubset(tasks.columns):
    raise ValueError("Required workflow task columns are missing.")

if not set(outcome_columns).issubset(outcomes.columns):
    raise ValueError("Required application outcome columns are missing.")

# ============================================================
# 2. FILTER W_CALL AFTER OFFERS
# ============================================================

calls = tasks.loc[
    tasks["activity"] == "W_Call after offers",
    task_columns
].copy()

if calls["task_instance_id"].duplicated().any():
    raise ValueError("Duplicate task instance IDs detected.")

if outcomes["case_id"].duplicated().any():
    raise ValueError("Duplicate application outcome records detected.")

print(f"\nCall task instances: {len(calls):,}")
print(f"Applications with outcomes: {len(outcomes):,}")

# ============================================================
# 3. CONVERT TIMESTAMPS
# ============================================================

calls["terminal_timestamp_utc"] = pd.to_datetime(
    calls["terminal_timestamp_utc"],
    format="ISO8601",
    utc=True,
    errors="coerce"
)

calls["schedule_timestamp_utc"] = pd.to_datetime(
    calls["schedule_timestamp_utc"],
    format="ISO8601",
    utc=True,
    errors="coerce"
)

outcomes["first_terminal_status_timestamp_utc"] = pd.to_datetime(
    outcomes["first_terminal_status_timestamp_utc"],
    format="ISO8601",
    utc=True,
    errors="coerce"
)

# ============================================================
# 4. JOIN TASKS TO APPLICATION OUTCOMES
# ============================================================

print("\nJoining task records to application outcomes...")

task_timing = calls.merge(
    outcomes[outcome_columns],
    on="case_id",
    how="left",
    validate="many_to_one"
)

task_timing["outcome_minus_task_terminal_minutes"] = (
    task_timing["first_terminal_status_timestamp_utc"]
    - task_timing["terminal_timestamp_utc"]
).dt.total_seconds() / 60

# Positive = task ended before the application outcome.
# Negative = task ended after the application outcome.

# ============================================================
# 5. TASK-LEVEL TEMPORAL SUMMARY
# ============================================================

valid_task_timing = task_timing.dropna(
    subset=[
        "terminal_timestamp_utc",
        "first_terminal_status_timestamp_utc"
    ]
).copy()

valid_task_timing["timing_relationship"] = "SAME_TIMESTAMP"

valid_task_timing.loc[
    valid_task_timing["outcome_minus_task_terminal_minutes"] > 0,
    "timing_relationship"
] = "TASK_ENDED_BEFORE_OUTCOME"

valid_task_timing.loc[
    valid_task_timing["outcome_minus_task_terminal_minutes"] < 0,
    "timing_relationship"
] = "TASK_ENDED_AFTER_OUTCOME"

# ============================================================
# 6. APPLICATION-LEVEL LATEST TASK ANALYSIS
# ============================================================

print("Calculating application-level timing...")

valid_calls = task_timing.dropna(
    subset=[
        "terminal_timestamp_utc",
        "first_terminal_status_timestamp_utc"
    ]
).copy()

application_timing = (
    valid_calls.groupby("case_id")
    .agg(
        call_task_instances=("task_instance_id", "nunique"),

        first_call_task_terminal=(
            "terminal_timestamp_utc", "min"
        ),

        latest_call_task_terminal=(
            "terminal_timestamp_utc", "max"
        ),

        outcome_label=("outcome_label", "first"),

        outcome_marker=("outcome_marker", "first"),

        outcome_timestamp=(
            "first_terminal_status_timestamp_utc", "first"
        )
    )
    .reset_index()
)

application_timing["outcome_minus_latest_call_terminal_minutes"] = (
    application_timing["outcome_timestamp"]
    - application_timing["latest_call_task_terminal"]
).dt.total_seconds() / 60

application_timing["timing_relationship"] = "SAME_TIMESTAMP"

application_timing.loc[
    application_timing["outcome_minus_latest_call_terminal_minutes"] > 0,
    "timing_relationship"
] = "LATEST_TASK_ENDED_BEFORE_OUTCOME"

application_timing.loc[
    application_timing["outcome_minus_latest_call_terminal_minutes"] < 0,
    "timing_relationship"
] = "LATEST_TASK_ENDED_AFTER_OUTCOME"

# ============================================================
# 7. SUMMARISE TASK-LEVEL RELATIONSHIPS
# ============================================================

print("Summarising task-level timing relationships...")

task_summary = (
    valid_task_timing.groupby(
        ["outcome_label", "terminal_transition"],
        dropna=False
    )
    .agg(
        task_instances=("task_instance_id", "nunique"),

        unique_applications=("case_id", "nunique"),

        task_before_outcome=(
            "timing_relationship",
            lambda x: (x == "TASK_ENDED_BEFORE_OUTCOME").sum()
        ),

        task_after_outcome=(
            "timing_relationship",
            lambda x: (x == "TASK_ENDED_AFTER_OUTCOME").sum()
        ),

        median_signed_gap_minutes=(
            "outcome_minus_task_terminal_minutes",
            "median"
        ),

        p10_signed_gap_minutes=(
            "outcome_minus_task_terminal_minutes",
            lambda x: x.quantile(0.10)
        ),

        p90_signed_gap_minutes=(
            "outcome_minus_task_terminal_minutes",
            lambda x: x.quantile(0.90)
        )
    )
    .reset_index()
)

for column in [
    "median_signed_gap_minutes",
    "p10_signed_gap_minutes",
    "p90_signed_gap_minutes"
]:
    task_summary[column] = task_summary[column].round(2)

# ============================================================
# 8. SUMMARISE APPLICATION-LEVEL RELATIONSHIPS
# ============================================================

print("Summarising application-level timing relationships...")

application_summary = (
    application_timing.groupby("outcome_label")
    .agg(
        applications=("case_id", "nunique"),

        latest_task_before_outcome=(
            "timing_relationship",
            lambda x: (
                x == "LATEST_TASK_ENDED_BEFORE_OUTCOME"
            ).sum()
        ),

        latest_task_after_outcome=(
            "timing_relationship",
            lambda x: (
                x == "LATEST_TASK_ENDED_AFTER_OUTCOME"
            ).sum()
        ),

        same_timestamp_applications=(
            "timing_relationship",
            lambda x: (x == "SAME_TIMESTAMP").sum()
        ),

        median_latest_task_gap_minutes=(
            "outcome_minus_latest_call_terminal_minutes",
            "median"
        ),

        p10_latest_task_gap_minutes=(
            "outcome_minus_latest_call_terminal_minutes",
            lambda x: x.quantile(0.10)
        ),

        p90_latest_task_gap_minutes=(
            "outcome_minus_latest_call_terminal_minutes",
            lambda x: x.quantile(0.90)
        )
    )
    .reset_index()
)

for column in [
    "median_latest_task_gap_minutes",
    "p10_latest_task_gap_minutes",
    "p90_latest_task_gap_minutes"
]:
    application_summary[column] = application_summary[column].round(2)

# ============================================================
# 9. DATA COVERAGE AUDIT
# ============================================================

total_task_records = len(task_timing)

missing_task_terminal = int(
    task_timing["terminal_timestamp_utc"].isna().sum()
)

missing_outcome_timestamp = int(
    task_timing["first_terminal_status_timestamp_utc"].isna().sum()
)

valid_comparable_task_records = len(valid_task_timing)

print("\nDATA COVERAGE")

print("Total call task records:", f"{total_task_records:,}")
print("Tasks without terminal timestamp:", f"{missing_task_terminal:,}")
print("Tasks without application outcome timestamp:", f"{missing_outcome_timestamp:,}")
print("Tasks with comparable timestamps:", f"{valid_comparable_task_records:,}")

print(
    "Applications with comparable timestamps:",
    f"{application_timing['case_id'].nunique():,}"
)

# ============================================================
# 10. SAVE OUTPUTS
# ============================================================

print("\nSaving reports...")

valid_task_timing.to_csv(
    OUTPUT_TASK,
    index=False,
    encoding="utf-8-sig"
)

application_timing.to_csv(
    OUTPUT_APPLICATION,
    index=False,
    encoding="utf-8-sig"
)

task_summary.to_csv(
    OUTPUT_SUMMARY,
    index=False,
    encoding="utf-8-sig"
)

application_summary.to_csv(
    OUTPUT_DIR / "call_after_offers_application_timing_summary.csv",
    index=False,
    encoding="utf-8-sig"
)

# ============================================================
# 11. FINAL RESULTS
# ============================================================

print("\n" + "=" * 75)
print("TASK-LEVEL TIMING BY APPLICATION OUTCOME")
print("=" * 75)

print(task_summary.to_string(index=False))

print("\n" + "=" * 75)
print("APPLICATION-LEVEL LATEST TASK TIMING")
print("=" * 75)

print(application_summary.to_string(index=False))

print("\nGENERATED REPORTS")

for path in [
    OUTPUT_TASK,
    OUTPUT_APPLICATION,
    OUTPUT_SUMMARY,
    OUTPUT_DIR / "call_after_offers_application_timing_summary.csv"
]:
    print(path.resolve())

print(
    f"\nExecution time: "
    f"{time.perf_counter() - start_time:.2f} seconds"
)

print("\nTEMPORAL ALIGNMENT ANALYSIS COMPLETED SUCCESSFULLY.")
print("=" * 75)