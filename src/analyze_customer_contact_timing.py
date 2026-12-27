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

TOLERANCE_SECONDS = 1

start_time = time.perf_counter()

print("=" * 75)
print("CUSTOMER CONTACT ACTIVITY - TEMPORAL COMPARISON")
print("=" * 75)

# ------------------------------------------------------------
# 1. LOAD DATA
# ------------------------------------------------------------

tasks = pd.read_csv(TASK_FILE, low_memory=False)

outcomes = pd.read_csv(OUTCOME_FILE, low_memory=False)

if outcomes["case_id"].duplicated().any():
    raise ValueError("Duplicate application outcomes detected.")

tasks = tasks[
    tasks["activity"].isin(ACTIVITIES)
].copy()

tasks["case_id"] = tasks["case_id"].astype(str)
outcomes["case_id"] = outcomes["case_id"].astype(str)

# ------------------------------------------------------------
# 2. CONVERT TIMESTAMPS
# ------------------------------------------------------------

tasks["terminal_timestamp_utc"] = pd.to_datetime(
    tasks["terminal_timestamp_utc"],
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

# ------------------------------------------------------------
# 3. APPLICATION-LEVEL ANALYSIS
# ------------------------------------------------------------

application_records = []
summary_records = []

for activity in ACTIVITIES:

    print(f"\nAnalysing: {activity}")

    group = tasks[
        tasks["activity"] == activity
    ].copy()

    # Aggregate repeated tasks within each application.
    task_metrics = (
        group.groupby("case_id")
        .agg(
            task_instances=("task_instance_id", "nunique"),

            tasks_with_terminal_timestamp=(
                "terminal_timestamp_utc",
                "count"
            ),

            latest_task_terminal=(
                "terminal_timestamp_utc",
                "max"
            )
        )
        .reset_index()
    )

    application = task_metrics.merge(
        outcomes[
            [
                "case_id",
                "outcome_label",
                "outcome_marker",
                "first_terminal_status_timestamp_utc"
            ]
        ],
        on="case_id",
        how="left",
        validate="one_to_one"
    )

    # Positive means task ended before the application outcome.
    application["gap_seconds"] = (
        application["first_terminal_status_timestamp_utc"]
        - application["latest_task_terminal"]
    ).dt.total_seconds()

    # Use a one-second tolerance to avoid interpreting tiny
    # timestamp-ordering differences as meaningful delays.
    application["timing_class"] = "MISSING_TIMESTAMP"

    valid = application["gap_seconds"].notna()

    application.loc[
        valid & (application["gap_seconds"] > TOLERANCE_SECONDS),
        "timing_class"
    ] = "TASK_ENDED_BEFORE_OUTCOME"

    application.loc[
        valid & (application["gap_seconds"] < -TOLERANCE_SECONDS),
        "timing_class"
    ] = "TASK_ENDED_AFTER_OUTCOME"

    application.loc[
        valid & (application["gap_seconds"].abs() <= TOLERANCE_SECONDS),
        "timing_class"
    ] = "NEAR_SIMULTANEOUS"

    application["activity"] = activity

    application_records.append(application)

    # --------------------------------------------------------
    # 4. SUMMARY BY APPLICATION OUTCOME
    # --------------------------------------------------------

    for outcome_label, outcome_group in application.groupby(
        "outcome_label",
        dropna=False
    ):

        comparable = outcome_group.dropna(
            subset=["gap_seconds"]
        )

        gaps = comparable["gap_seconds"]

        summary_records.append({

            "activity": activity,

            "outcome_label": outcome_label,

            "applications_with_activity": len(outcome_group),

            "comparable_applications": len(comparable),

            "missing_timestamp_applications": (
                len(outcome_group) - len(comparable)
            ),

            "task_ended_before_outcome": int(
                (comparable["timing_class"] ==
                 "TASK_ENDED_BEFORE_OUTCOME").sum()
            ),

            "task_ended_after_outcome": int(
                (comparable["timing_class"] ==
                 "TASK_ENDED_AFTER_OUTCOME").sum()
            ),

            "near_simultaneous": int(
                (comparable["timing_class"] ==
                 "NEAR_SIMULTANEOUS").sum()
            ),

            "median_gap_seconds": (
                round(gaps.median(), 3)
                if len(gaps) else None
            ),

            "p10_gap_seconds": (
                round(gaps.quantile(0.10), 3)
                if len(gaps) else None
            ),

            "p90_gap_seconds": (
                round(gaps.quantile(0.90), 3)
                if len(gaps) else None
            )

        })

    print("Applications with activity:", len(application))
    print("Total task instances:", len(group))
    print(
        "Applications with comparable timestamps:",
        int(valid.sum())
    )

# ------------------------------------------------------------
# 5. COMBINE RESULTS
# ------------------------------------------------------------

application_output = pd.concat(
    application_records,
    ignore_index=True
)

summary_output = pd.DataFrame(summary_records)

# ------------------------------------------------------------
# 6. SAVE REPORTS
# ------------------------------------------------------------

OUTPUT_APPLICATION = (
    OUTPUT_DIR / "customer_contact_timing_application.csv"
)

OUTPUT_SUMMARY = (
    OUTPUT_DIR / "customer_contact_timing_summary.csv"
)

application_output.to_csv(
    OUTPUT_APPLICATION,
    index=False,
    encoding="utf-8-sig"
)

summary_output.to_csv(
    OUTPUT_SUMMARY,
    index=False,
    encoding="utf-8-sig"
)

# ------------------------------------------------------------
# 7. DISPLAY RESULTS
# ------------------------------------------------------------

print("\n" + "=" * 75)
print("CUSTOMER CONTACT TIMING COMPARISON")
print("=" * 75)

print(summary_output.to_string(index=False))

print("\nGENERATED REPORTS")

print(OUTPUT_APPLICATION.resolve())
print(OUTPUT_SUMMARY.resolve())

print(
    f"\nExecution time: "
    f"{time.perf_counter() - start_time:.2f} seconds"
)

print("\nANALYSIS COMPLETED SUCCESSFULLY.")
print("=" * 75)