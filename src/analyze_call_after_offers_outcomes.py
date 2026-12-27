from pathlib import Path
import pandas as pd
import json
import time

# ============================================================
# 1. CONFIGURATION
# ============================================================

OUTCOME_FILE = Path("reports/application_outcomes.csv")
TASK_FILE = Path("data/processed/workflow_task_instances.csv")

OUTPUT_DIR = Path("reports")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_APPLICATION = (
    OUTPUT_DIR / "call_after_offers_application_analysis.csv"
)

OUTPUT_OUTCOME = (
    OUTPUT_DIR / "call_after_offers_outcome_summary.csv"
)

OUTPUT_TERMINAL = (
    OUTPUT_DIR / "call_after_offers_terminal_summary.csv"
)

OUTPUT_JSON = (
    OUTPUT_DIR / "call_after_offers_outcome_audit.json"
)

start_time = time.perf_counter()

print("=" * 75)
print("W_CALL AFTER OFFERS - APPLICATION OUTCOME ANALYSIS")
print("=" * 75)

# ============================================================
# 2. CHECK INPUT FILES
# ============================================================

for path in [OUTCOME_FILE, TASK_FILE]:
    if not path.exists():
        raise FileNotFoundError(
            f"Required file missing: {path.resolve()}"
        )

print("\nInput files found.")

# ============================================================
# 3. LOAD APPLICATION OUTCOMES
# ============================================================

print("\nLoading application outcomes...")

outcomes = pd.read_csv(
    OUTCOME_FILE,
    low_memory=False
)

required_outcome = [
    "case_id",
    "outcome_label"
]

if not set(required_outcome).issubset(outcomes.columns):
    raise ValueError("Required outcome columns are missing.")

outcomes["case_id"] = outcomes["case_id"].astype(str)

if outcomes["case_id"].duplicated().any():
    raise ValueError(
        "Duplicate application outcome records detected."
    )

# ============================================================
# 4. LOAD WORKFLOW TASKS
# ============================================================

print("Loading workflow task instances...")

required_task_columns = [
    "task_instance_id",
    "case_id",
    "activity",
    "terminal_transition",
    "is_closed",
    "start_count",
    "recorded_active_minutes",
    "completed_interruption_minutes",
    "suspended_until_terminal_minutes",
    "schedule_to_terminal_elapsed_minutes"
]

tasks = pd.read_csv(
    TASK_FILE,
    usecols=required_task_columns,
    low_memory=False
)

tasks["case_id"] = tasks["case_id"].astype(str)

# Focus only on W_Call after offers.
calls = tasks[
    tasks["activity"] == "W_Call after offers"
].copy()

print(f"All applications: {len(outcomes):,}")
print(f"All workflow task instances: {len(tasks):,}")
print(f"W_Call after offers task instances: {len(calls):,}")

# ============================================================
# 5. CONVERT ANALYTICAL COLUMNS
# ============================================================

numeric_columns = [
    "start_count",
    "recorded_active_minutes",
    "completed_interruption_minutes",
    "suspended_until_terminal_minutes",
    "schedule_to_terminal_elapsed_minutes"
]

for column in numeric_columns:
    calls[column] = pd.to_numeric(
        calls[column],
        errors="coerce"
    )

calls["terminal_transition"] = (
    calls["terminal_transition"]
    .fillna("unclosed")
    .astype(str)
    .str.strip()
    .str.lower()
)

calls["total_recorded_suspension_minutes"] = (
    calls["completed_interruption_minutes"].fillna(0)
    + calls["suspended_until_terminal_minutes"].fillna(0)
)

# ============================================================
# 6. BUILD APPLICATION-LEVEL METRICS
# ============================================================

print("\nAggregating tasks at application level...")

application_metrics = (
    calls.groupby("case_id")
    .agg(
        call_task_instances=(
            "task_instance_id", "nunique"
        ),

        tasks_with_start=(
            "start_count",
            lambda x: (x > 0).sum()
        ),

        complete_task_instances=(
            "terminal_transition",
            lambda x: (x == "complete").sum()
        ),

        ate_abort_task_instances=(
            "terminal_transition",
            lambda x: (x == "ate_abort").sum()
        ),

        withdraw_task_instances=(
            "terminal_transition",
            lambda x: (x == "withdraw").sum()
        ),

        other_terminal_task_instances=(
            "terminal_transition",
            lambda x: x.isin(["abort"]).sum()
        ),

        unclosed_task_instances=(
            "terminal_transition",
            lambda x: (x == "unclosed").sum()
        ),

        total_recorded_active_minutes=(
            "recorded_active_minutes",
            "sum"
        ),

        total_recorded_suspension_minutes=(
            "total_recorded_suspension_minutes",
            "sum"
        ),

        total_closed_task_elapsed_minutes=(
            "schedule_to_terminal_elapsed_minutes",
            lambda x: x.sum(min_count=1)
        ),

        median_task_elapsed_minutes=(
            "schedule_to_terminal_elapsed_minutes",
            "median"
        )
    )
    .reset_index()
)

# ============================================================
# 7. JOIN WITH APPLICATION OUTCOMES
# ============================================================

print("Joining application-level outcomes...")

application = outcomes.merge(
    application_metrics,
    on="case_id",
    how="left",
    validate="one_to_one"
)

# Applications without W_Call after offers.
count_columns = [
    "call_task_instances",
    "tasks_with_start",
    "complete_task_instances",
    "ate_abort_task_instances",
    "withdraw_task_instances",
    "other_terminal_task_instances",
    "unclosed_task_instances",
    "total_recorded_active_minutes",
    "total_recorded_suspension_minutes",
    "total_closed_task_elapsed_minutes"
]

for column in count_columns:
    application[column] = (
        application[column].fillna(0)
    )

application["call_task_instances"] = (
    application["call_task_instances"].astype(int)
)

application["has_call_after_offers"] = (
    application["call_task_instances"] > 0
)

application["has_ate_abort_task"] = (
    application["ate_abort_task_instances"] > 0
)

application["has_multiple_call_tasks"] = (
    application["call_task_instances"] > 1
)

# ============================================================
# 8. CREATE TASK FREQUENCY GROUPS
# ============================================================

def task_frequency_band(count):

    if count == 0:
        return "No activity"

    if count == 1:
        return "1 task"

    if count == 2:
        return "2 tasks"

    return "3+ tasks"


application["task_frequency_band"] = (
    application["call_task_instances"]
    .apply(task_frequency_band)
)

# ============================================================
# 9. OUTCOME BY TASK FREQUENCY
# ============================================================

print("Calculating outcome distribution by task frequency...")

outcome_summary = (
    application.groupby(
        ["task_frequency_band", "outcome_label"],
        dropna=False
    )
    .agg(
        applications=("case_id", "nunique")
    )
    .reset_index()
)

band_totals = (
    application.groupby("task_frequency_band")
    .size()
    .rename("total_applications")
    .reset_index()
)

outcome_summary = outcome_summary.merge(
    band_totals,
    on="task_frequency_band",
    how="left",
    validate="many_to_one"
)

outcome_summary["outcome_share_percent"] = (
    100
    * outcome_summary["applications"]
    / outcome_summary["total_applications"]
)

outcome_summary["outcome_share_percent"] = (
    outcome_summary["outcome_share_percent"].round(2)
)

# ============================================================
# 10. OUTCOME BY WORKFLOW TASK TERMINAL TRANSITION
# ============================================================

print("Calculating workflow terminal-transition distribution...")

task_level = calls.merge(
    outcomes[["case_id", "outcome_label"]],
    on="case_id",
    how="inner",
    validate="many_to_one"
)

terminal_summary = (
    task_level.groupby(
        ["outcome_label", "terminal_transition"],
        dropna=False
    )
    .agg(
        task_instances=("task_instance_id", "nunique"),

        unique_applications=("case_id", "nunique"),

        median_elapsed_minutes=(
            "schedule_to_terminal_elapsed_minutes",
            "median"
        ),

        p90_elapsed_minutes=(
            "schedule_to_terminal_elapsed_minutes",
            lambda x: x.quantile(0.90)
        ),

        median_active_minutes=(
            "recorded_active_minutes",
            "median"
        ),

        median_suspended_minutes=(
            "total_recorded_suspension_minutes",
            "median"
        )
    )
    .reset_index()
)

duration_columns = [
    "median_elapsed_minutes",
    "p90_elapsed_minutes",
    "median_active_minutes",
    "median_suspended_minutes"
]

terminal_summary[duration_columns] = (
    terminal_summary[duration_columns].round(2)
)

# ============================================================
# 11. VALIDATE COVERAGE
# ============================================================

print("\nValidating application-level coverage...")

if len(application) != len(outcomes):
    raise ValueError(
        "Application count changed after joining."
    )

if application["case_id"].duplicated().any():
    raise ValueError(
        "Duplicate application records after aggregation."
    )

matched_applications = int(
    application["has_call_after_offers"].sum()
)

unmatched_applications = (
    len(application) - matched_applications
)

if matched_applications != calls["case_id"].nunique():
    raise ValueError(
        "Application-level activity coverage mismatch."
    )

if len(calls) != calls["task_instance_id"].nunique():
    raise ValueError(
        "Duplicate task instance IDs detected."
    )

# ============================================================
# 12. SAVE REPORTS
# ============================================================

print("Saving analytical reports...")

application.to_csv(
    OUTPUT_APPLICATION,
    index=False,
    encoding="utf-8-sig"
)

outcome_summary.to_csv(
    OUTPUT_OUTCOME,
    index=False,
    encoding="utf-8-sig"
)

terminal_summary.to_csv(
    OUTPUT_TERMINAL,
    index=False,
    encoding="utf-8-sig"
)

# ============================================================
# 13. SAVE JSON AUDIT
# ============================================================

audit = {
    "dataset": "BPI Challenge 2017",

    "total_applications": int(len(application)),

    "applications_with_call_after_offers": (
        matched_applications
    ),

    "applications_without_call_after_offers": (
        unmatched_applications
    ),

    "total_call_after_offers_task_instances": int(
        len(calls)
    ),

    "applications_with_multiple_call_tasks": int(
        application["has_multiple_call_tasks"].sum()
    ),

    "applications_with_ate_abort_task": int(
        application["has_ate_abort_task"].sum()
    ),

    "outcome_counts": {
        str(key): int(value)
        for key, value in
        application["outcome_label"].value_counts().items()
    },

    "methodological_limitations": [
        "The analysis uses application-level outcomes.",
        "Multiple workflow task instances are aggregated by application.",
        "Workflow terminal transitions are not application outcomes.",
        "The analysis identifies association, not causation.",
        "The 147 applications without this activity form a small comparison group.",
        "Positive outcome does not establish loan disbursement.",
        "Recorded lifecycle durations are not productive employee time."
    ]
}

with OUTPUT_JSON.open("w", encoding="utf-8") as f:
    json.dump(audit, f, indent=4)

# ============================================================
# 14. DISPLAY RESULTS
# ============================================================

print("\n" + "=" * 75)
print("APPLICATION OUTCOME ANALYSIS RESULTS")
print("=" * 75)

print(f"Total applications: {len(application):,}")

print(
    "Applications with W_Call after offers:",
    f"{matched_applications:,}"
)

print(
    "Applications without W_Call after offers:",
    f"{unmatched_applications:,}"
)

print(
    "Applications with multiple call tasks:",
    int(application["has_multiple_call_tasks"].sum())
)

print("\nOUTCOME DISTRIBUTION BY TASK FREQUENCY")

print(
    outcome_summary.to_string(index=False)
)

print("\nWORKFLOW TERMINAL TRANSITIONS BY APPLICATION OUTCOME")

print(
    terminal_summary.to_string(index=False)
)

print("\nGENERATED REPORTS")

for path in [
    OUTPUT_APPLICATION,
    OUTPUT_OUTCOME,
    OUTPUT_TERMINAL,
    OUTPUT_JSON
]:
    print(path.resolve())

print(
    f"\nExecution time: "
    f"{time.perf_counter() - start_time:.2f} seconds"
)

print("\nAPPLICATION OUTCOME ANALYSIS COMPLETED.")
print("=" * 75)