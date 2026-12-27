
from pathlib import Path
import json
import time
import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm


# ============================================================
# 1. CONFIGURATION
# ============================================================

APP_FILE = Path("data/processed/applications.csv")
TASK_FILE = Path("data/processed/workflow_task_instances.csv")
OUTCOME_FILE = Path("reports/application_outcomes.csv")

OUTPUT_DIR = Path("reports")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

ACTIVITIES = [
    "W_Call after offers",
    "W_Call incomplete files"
]

OUTCOMES = [
    "POSITIVE_OUTCOME",
    "CUSTOMER_CANCELLED",
    "BANK_DECLINED"
]

REFERENCE_OUTCOME = "POSITIVE_OUTCOME"

# Allow task termination up to one second after
# the recorded application outcome timestamp.
TOLERANCE_SECONDS = 1

RESULT_FILE = (
    OUTPUT_DIR /
    "adjusted_contact_outcome_1sec_tolerance.csv"
)

AUDIT_FILE = (
    OUTPUT_DIR /
    "adjusted_contact_outcome_1sec_tolerance.json"
)

start_time = time.perf_counter()


# ============================================================
# 2. CHECK INPUT FILES
# ============================================================

print("=" * 75)
print("ONE-SECOND TIMESTAMP TOLERANCE SENSITIVITY ANALYSIS")
print("=" * 75)

for path in [APP_FILE, TASK_FILE, OUTCOME_FILE]:

    if not path.exists():
        raise FileNotFoundError(
            f"Required file missing: {path.resolve()}"
        )

print("\nAll input files found.")


# ============================================================
# 3. LOAD DATA
# ============================================================

print("\nLoading application data...")

apps = pd.read_csv(
    APP_FILE,
    low_memory=False
)

print("Applications loaded:", f"{len(apps):,}")

print("\nLoading workflow task data...")

tasks = pd.read_csv(
    TASK_FILE,
    usecols=[
        "task_instance_id",
        "case_id",
        "activity",
        "schedule_timestamp_utc",
        "terminal_timestamp_utc"
    ],
    low_memory=False
)

print("Workflow task instances loaded:", f"{len(tasks):,}")

print("\nLoading application outcomes...")

outcomes = pd.read_csv(
    OUTCOME_FILE,
    usecols=[
        "case_id",
        "outcome_label",
        "first_terminal_status_timestamp_utc"
    ],
    low_memory=False
)

print("Outcome records loaded:", f"{len(outcomes):,}")


# ============================================================
# 4. VALIDATE IDENTIFIERS
# ============================================================

print("\nValidating application and task identifiers...")

for name, frame in [
    ("Applications", apps),
    ("Workflow tasks", tasks),
    ("Application outcomes", outcomes)
]:
    frame["case_id"] = frame["case_id"].astype(str).str.strip()

    if frame["case_id"].eq("").any():
        raise ValueError(
            f"Empty application IDs found in {name}."
        )

if apps["case_id"].duplicated().any():
    raise ValueError(
        "Duplicate application IDs detected."
    )

if outcomes["case_id"].duplicated().any():
    raise ValueError(
        "Duplicate outcome application IDs detected."
    )

if tasks["task_instance_id"].duplicated().any():
    raise ValueError(
        "Duplicate workflow task instance IDs detected."
    )

if tasks["task_instance_id"].isna().any():
    raise ValueError(
        "Missing task instance IDs detected."
    )

print("Identifier checks passed.")


# ============================================================
# 5. PREPARE APPLICATION CHARACTERISTICS
# ============================================================

print("\nPreparing application characteristics...")

apps["application_type"] = (
    apps["application_type"]
    .astype(str)
    .str.strip()
    .str.replace(r"\s+", " ", regex=True)
    .replace({
        "Newcredit": "New credit"
    })
)

apps["loan_goal"] = (
    apps["loan_goal"]
    .astype(str)
    .str.strip()
)

apps["requested_amount"] = pd.to_numeric(
    apps["requested_amount"],
    errors="coerce"
)

if apps["requested_amount"].isna().any():
    raise ValueError(
        "Missing or invalid requested amounts detected."
    )

if (apps["requested_amount"] < 0).any():
    raise ValueError(
        "Negative requested amounts detected."
    )


# ============================================================
# 6. PREPARE APPLICATION OUTCOME TIMESTAMPS
# ============================================================

print("\nPreparing application outcome timestamps...")

outcomes["outcome_timestamp"] = pd.to_datetime(
    outcomes["first_terminal_status_timestamp_utc"],
    format="ISO8601",
    utc=True,
    errors="coerce"
)

# Retain the three classified business outcomes.
# UNCLASSIFIED applications are excluded from the primary model.
outcomes = outcomes[
    outcomes["outcome_label"].isin(OUTCOMES)
].copy()

if outcomes["outcome_timestamp"].isna().any():
    raise ValueError(
        "Missing timestamps found for classified outcomes."
    )

print(
    "Classified applications:",
    f"{len(outcomes):,}"
)


# ============================================================
# 7. PREPARE WORKFLOW TASK TIMESTAMPS
# ============================================================

print("\nPreparing workflow task timestamps...")

tasks = tasks[
    tasks["activity"].isin(ACTIVITIES)
].copy()

tasks["schedule_timestamp"] = pd.to_datetime(
    tasks["schedule_timestamp_utc"],
    format="ISO8601",
    utc=True,
    errors="coerce"
)

tasks["terminal_timestamp"] = pd.to_datetime(
    tasks["terminal_timestamp_utc"],
    format="ISO8601",
    utc=True,
    errors="coerce"
)

print(
    "Relevant customer-contact task instances:",
    f"{len(tasks):,}"
)


# ============================================================
# 8. JOIN TASKS WITH APPLICATION OUTCOMES
# ============================================================

print("\nJoining tasks with application outcome timestamps...")

task_outcomes = tasks.merge(
    outcomes[
        [
            "case_id",
            "outcome_timestamp"
        ]
    ],
    on="case_id",
    how="inner",
    validate="many_to_one"
)

print(
    "Matched customer-contact task instances:",
    f"{len(task_outcomes):,}"
)


# ============================================================
# 9. APPLY ONE-SECOND TIMESTAMP TOLERANCE
# ============================================================

print("\nApplying one-second timestamp tolerance...")

tolerance = pd.Timedelta(
    seconds=TOLERANCE_SECONDS
)

# A task must:
# 1. Have a valid schedule timestamp.
# 2. Have a valid terminal timestamp.
# 3. Be scheduled on or before the application outcome.
# 4. Be terminalized no later than one second after the outcome.
#
# Terminalization includes complete, ate_abort, abort and withdraw.
# This does NOT mean only successfully completed tasks.

valid_timestamps = (
    task_outcomes["schedule_timestamp"].notna()
    & task_outcomes["terminal_timestamp"].notna()
)

# Validate that task terminal timestamps are not earlier
# than their schedule timestamps.
negative_task_intervals = (
    valid_timestamps
    & (
        task_outcomes["terminal_timestamp"]
        < task_outcomes["schedule_timestamp"]
    )
)

if negative_task_intervals.any():
    raise ValueError(
        "Negative task duration intervals detected."
    )

schedule_eligible = (
    valid_timestamps
    & (
        task_outcomes["schedule_timestamp"]
        <= task_outcomes["outcome_timestamp"]
    )
)

terminal_within_tolerance = (
    task_outcomes["terminal_timestamp"]
    <= (
        task_outcomes["outcome_timestamp"]
        + tolerance
    )
)

eligible_tasks = task_outcomes[
    schedule_eligible
    & terminal_within_tolerance
].copy()

# Identify tasks that terminate after the outcome but
# fall within the one-second tolerance.
eligible_tasks["within_tolerance_after_outcome"] = (
    eligible_tasks["terminal_timestamp"]
    > eligible_tasks["outcome_timestamp"]
)

print(
    "\nTasks satisfying the one-second rule:",
    f"{len(eligible_tasks):,}"
)

print(
    "Tasks terminating within one second after outcome:",
    f"{int(eligible_tasks['within_tolerance_after_outcome'].sum()):,}"
)

print(
    "Unique applications represented:",
    f"{eligible_tasks['case_id'].nunique():,}"
)


# ============================================================
# 10. PREPARE BASE APPLICATION DATA
# ============================================================

print("\nPreparing modelling dataset...")

base = apps.merge(
    outcomes[
        [
            "case_id",
            "outcome_label"
        ]
    ],
    on="case_id",
    how="inner",
    validate="one_to_one"
)

if base["outcome_label"].isna().any():
    raise ValueError(
        "Missing application outcome labels."
    )

all_results = []
audit_records = []


# ============================================================
# 11. FIT SEPARATE MODELS FOR EACH ACTIVITY
# ============================================================

for activity in ACTIVITIES:

    print("\n" + "=" * 75)
    print("MODELLING ACTIVITY:", activity)
    print("=" * 75)

    activity_tasks = eligible_tasks[
        eligible_tasks["activity"] == activity
    ].copy()

    # --------------------------------------------------------
    # 11A. COUNT UNIQUE QUALIFYING TASK INSTANCES
    # --------------------------------------------------------

    qualifying_counts = (
        activity_tasks.groupby("case_id")
        ["task_instance_id"]
        .nunique()
        .rename("qualifying_task_count")
        .reset_index()
    )

    # The modelling cohort includes applications with at least
    # one qualifying task under the one-second rule.
    data = base.merge(
        qualifying_counts,
        on="case_id",
        how="inner",
        validate="one_to_one"
    )

    if data.empty:
        raise ValueError(
            f"No eligible applications found for {activity}."
        )

    data["repeat_task_2plus"] = (
        data["qualifying_task_count"] >= 2
    ).astype(int)

    # --------------------------------------------------------
    # 11B. POOL RARE LOAN-GOAL CATEGORIES
    # --------------------------------------------------------

    goal_counts = data["loan_goal"].value_counts()

    rare_goals = goal_counts[
        goal_counts < 50
    ].index.tolist()

    data["loan_goal_model"] = (
        data["loan_goal"].where(
            ~data["loan_goal"].isin(rare_goals),
            "RARE_LOAN_GOAL"
        )
    )

    # --------------------------------------------------------
    # 11C. REQUESTED AMOUNT CONTROLS
    # --------------------------------------------------------

    data["requested_amount_zero"] = (
        data["requested_amount"] == 0
    ).astype(int)

    data["log_requested_amount"] = np.log1p(
        data["requested_amount"]
    )

    amount_mean = (
        data["log_requested_amount"].mean()
    )

    amount_std = (
        data["log_requested_amount"].std()
    )

    if not np.isfinite(amount_std) or amount_std == 0:
        raise ValueError(
            "Invalid requested amount variation."
        )

    data["log_requested_amount_z"] = (
        data["log_requested_amount"] - amount_mean
    ) / amount_std

    # --------------------------------------------------------
    # 11D. APPLICATION TYPE
    # --------------------------------------------------------

    unexpected_types = (
        set(data["application_type"].dropna())
        - {"New credit", "Limit raise"}
    )

    if unexpected_types:
        raise ValueError(
            f"Unexpected application types: {unexpected_types}"
        )

    data["application_type_model"] = pd.Categorical(
        data["application_type"],
        categories=[
            "New credit",
            "Limit raise"
        ]
    )

    # --------------------------------------------------------
    # 11E. LOAN GOAL REFERENCE CATEGORY
    # --------------------------------------------------------

    goal_levels = sorted(
        data["loan_goal_model"].unique()
    )

    if "Car" in goal_levels:
        goal_levels.remove("Car")
        goal_levels.insert(0, "Car")

    data["loan_goal_model"] = pd.Categorical(
        data["loan_goal_model"],
        categories=goal_levels
    )

    # --------------------------------------------------------
    # 11F. BUILD PREDICTOR MATRIX
    # --------------------------------------------------------

    categorical_X = pd.get_dummies(
        data[
            [
                "application_type_model",
                "loan_goal_model"
            ]
        ],
        drop_first=True,
        dtype=float
    )

    numeric_X = pd.DataFrame(
        {
            "repeat_task_2plus": (
                data["repeat_task_2plus"].astype(float)
            ),

            "requested_amount_zero": (
                data["requested_amount_zero"].astype(float)
            ),

            "log_requested_amount_z": (
                data["log_requested_amount_z"].astype(float)
            )
        },
        index=data.index
    )

    X = pd.concat(
        [
            numeric_X,
            categorical_X
        ],
        axis=1
    )

    X = sm.add_constant(
        X,
        has_constant="add"
    ).astype(float)

    # Remove any constant predictor other than the intercept.
    for column in list(X.columns):

        if column == "const":
            continue

        if X[column].nunique(dropna=False) <= 1:
            X = X.drop(columns=column)

    # --------------------------------------------------------
    # 11G. ENCODE APPLICATION OUTCOMES
    # --------------------------------------------------------

    y = pd.Categorical(
        data["outcome_label"],
        categories=OUTCOMES
    ).codes

    if (y < 0).any():
        raise ValueError(
            "Unexpected outcome category detected."
        )

    outcome_counts = (
        data["outcome_label"]
        .value_counts()
        .to_dict()
    )

    missing_outcomes = [
        category
        for category in OUTCOMES
        if outcome_counts.get(category, 0) == 0
    ]

    if missing_outcomes:
        raise ValueError(
            f"Missing outcome categories: {missing_outcomes}"
        )

    if len(data) <= X.shape[1] * 5:
        raise ValueError(
            "Insufficient observations relative to model parameters."
        )

    # --------------------------------------------------------
    # 11H. DISPLAY COHORT INFORMATION
    # --------------------------------------------------------

    print(
        "Eligible applications:",
        f"{len(data):,}"
    )

    print("Outcome distribution:", outcome_counts)

    print(
        "Applications with one qualifying task:",
        int((data["repeat_task_2plus"] == 0).sum())
    )

    print(
        "Applications with two or more qualifying tasks:",
        int((data["repeat_task_2plus"] == 1).sum())
    )

    print(
        "Predictor count including intercept:",
        X.shape[1]
    )

    # --------------------------------------------------------
    # 11I. FIT MULTINOMIAL LOGISTIC REGRESSION
    # --------------------------------------------------------

    print("\nFitting multinomial logistic regression...")

    model = sm.MNLogit(y, X)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")

        try:
            fitted = model.fit(
                method="newton",
                maxiter=300,
                disp=False
            )

        except Exception as first_error:

            print(
                "Newton optimisation failed; "
                "trying BFGS..."
            )

            try:
                fitted = model.fit(
                    method="bfgs",
                    maxiter=1500,
                    disp=False
                )

            except Exception as second_error:

                raise RuntimeError(
                    f"Model fitting failed for {activity}.\n"
                    f"Newton error: {first_error}\n"
                    f"BFGS error: {second_error}"
                )

    converged = bool(
        fitted.mle_retvals.get("converged", False)
    )

    print(
        "Model convergence:",
        "Yes" if converged else "No"
    )

    if not converged:
        print(
            "WARNING: Estimates should not be treated "
            "as final until convergence is resolved."
        )

    # --------------------------------------------------------
    # 11J. EXTRACT ODDS RATIOS AND CONFIDENCE INTERVALS
    # --------------------------------------------------------

    params = fitted.params
    standard_errors = fitted.bse
    p_values = fitted.pvalues

    for column in params.columns:

        outcome_code = int(column)

        outcome_name = OUTCOMES[
            outcome_code + 1
        ]

        for predictor in params.index:

            beta = float(
                params.loc[predictor, column]
            )

            standard_error = float(
                standard_errors.loc[predictor, column]
            )

            p_value = float(
                p_values.loc[predictor, column]
            )

            lower_beta = (
                beta - 1.96 * standard_error
            )

            upper_beta = (
                beta + 1.96 * standard_error
            )

            odds_ratio = np.exp(
                np.clip(beta, -30, 30)
            )

            lower_ci = np.exp(
                np.clip(lower_beta, -30, 30)
            )

            upper_ci = np.exp(
                np.clip(upper_beta, -30, 30)
            )

            all_results.append(
                {
                    "activity": activity,

                    "outcome_vs_reference": (
                        f"{outcome_name} vs {REFERENCE_OUTCOME}"
                    ),

                    "predictor": predictor,

                    "coefficient": beta,

                    "odds_ratio": odds_ratio,

                    "ci_95_lower": lower_ci,

                    "ci_95_upper": upper_ci,

                    "p_value": p_value,

                    "model_converged": converged,

                    "sample_size": len(data)
                }
            )

    # --------------------------------------------------------
    # 11K. SAVE MODEL AUDIT INFORMATION
    # --------------------------------------------------------

    audit_records.append(
        {
            "activity": activity,

            "eligible_applications": int(len(data)),

            "applications_with_one_qualifying_task": int(
                (data["repeat_task_2plus"] == 0).sum()
            ),

            "applications_with_two_or_more_qualifying_tasks": int(
                (data["repeat_task_2plus"] == 1).sum()
            ),

            "outcome_counts": {
                str(key): int(value)
                for key, value in outcome_counts.items()
            },

            "tasks_within_one_second_after_outcome": int(
                activity_tasks[
                    "within_tolerance_after_outcome"
                ].sum()
            ),

            "rare_loan_goals_pooled": rare_goals,

            "application_type_reference": "New credit",

            "loan_goal_reference": (
                goal_levels[0] if goal_levels else None
            ),

            "outcome_reference": REFERENCE_OUTCOME,

            "requested_amount_zero_count": int(
                data["requested_amount_zero"].sum()
            ),

            "model_predictor_count": int(X.shape[1]),

            "model_converged": converged,

            "pseudo_r_squared": float(
                fitted.prsquared
            ),

            "task_definition": (
                "Unique workflow task instances scheduled on or "
                "before the application outcome and terminalized "
                "no later than one second after that outcome."
            ),

            "tolerance_seconds": TOLERANCE_SECONDS
        }
    )


# ============================================================
# 12. SAVE MODEL RESULTS
# ============================================================

print("\nSaving model results...")

results = pd.DataFrame(all_results)

results = results.sort_values(
    [
        "activity",
        "outcome_vs_reference",
        "predictor"
    ]
)

results.to_csv(
    RESULT_FILE,
    index=False,
    encoding="utf-8-sig"
)


# ============================================================
# 13. SAVE AUDIT JSON
# ============================================================

with AUDIT_FILE.open(
    "w",
    encoding="utf-8"
) as f:

    json.dump(
        audit_records,
        f,
        indent=4,
        ensure_ascii=False
    )


# ============================================================
# 14. DISPLAY KEY REPEATED-TASK RESULTS
# ============================================================

print("\n" + "=" * 75)
print("ONE-SECOND TOLERANCE MODEL RESULTS")
print("=" * 75)

key_results = results[
    results["predictor"] == "repeat_task_2plus"
].copy()

print(
    key_results[
        [
            "activity",
            "outcome_vs_reference",
            "odds_ratio",
            "ci_95_lower",
            "ci_95_upper",
            "p_value",
            "model_converged",
            "sample_size"
        ]
    ].to_string(index=False)
)


# ============================================================
# 15. DISPLAY ALL MODEL DIAGNOSTICS
# ============================================================

print("\n" + "=" * 75)
print("MODEL DIAGNOSTICS")
print("=" * 75)

for record in audit_records:

    print("\nActivity:", record["activity"])

    print(
        "Eligible applications:",
        f"{record['eligible_applications']:,}"
    )

    print(
        "One qualifying task:",
        f"{record['applications_with_one_qualifying_task']:,}"
    )

    print(
        "Two or more qualifying tasks:",
        f"{record['applications_with_two_or_more_qualifying_tasks']:,}"
    )

    print(
        "Model converged:",
        record["model_converged"]
    )

    print(
        "McFadden pseudo-R2:",
        round(record["pseudo_r_squared"], 5)
    )


# ============================================================
# 16. FINAL OUTPUT
# ============================================================

print("\n" + "=" * 75)
print("GENERATED REPORTS")
print("=" * 75)

print(RESULT_FILE.resolve())
print(AUDIT_FILE.resolve())

print(
    f"\nExecution time: "
    f"{time.perf_counter() - start_time:.2f} seconds"
)

print(
    "\nONE-SECOND TOLERANCE ANALYSIS "
    "COMPLETED SUCCESSFULLY."
)

print("=" * 75)
