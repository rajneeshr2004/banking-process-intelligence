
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

OUTPUT_RESULTS = (
    OUTPUT_DIR / "adjusted_contact_outcome_model_results.csv"
)

OUTPUT_AUDIT = (
    OUTPUT_DIR / "adjusted_contact_outcome_model_audit.json"
)

start_time = time.perf_counter()

print("=" * 75)
print("ADJUSTED MULTINOMIAL OUTCOME ANALYSIS")
print("=" * 75)

# ============================================================
# 2. CHECK FILES AND LOAD DATA
# ============================================================

for path in [APP_FILE, TASK_FILE, OUTCOME_FILE]:
    if not path.exists():
        raise FileNotFoundError(
            f"Required file missing: {path.resolve()}"
        )

apps = pd.read_csv(APP_FILE, low_memory=False)

tasks = pd.read_csv(
    TASK_FILE,
    usecols=[
        "task_instance_id",
        "case_id",
        "activity",
        "schedule_timestamp_utc"
    ],
    low_memory=False
)

outcomes = pd.read_csv(
    OUTCOME_FILE,
    usecols=[
        "case_id",
        "outcome_label",
        "first_terminal_status_timestamp_utc"
    ],
    low_memory=False
)

print("Applications loaded:", f"{len(apps):,}")
print("Task instances loaded:", f"{len(tasks):,}")
print("Outcome records loaded:", f"{len(outcomes):,}")

# ============================================================
# 3. DATA VALIDATION
# ============================================================

if apps["case_id"].duplicated().any():
    raise ValueError("Duplicate application records.")

if outcomes["case_id"].duplicated().any():
    raise ValueError("Duplicate application outcome records.")

if tasks["task_instance_id"].duplicated().any():
    raise ValueError("Duplicate workflow task IDs.")

for df in [apps, tasks, outcomes]:
    df["case_id"] = df["case_id"].astype(str)

# ============================================================
# 4. PREPARE APPLICATION CHARACTERISTICS
# ============================================================

apps["application_type"] = (
    apps["application_type"]
    .astype(str)
    .str.strip()
    .str.replace(r"\s+", " ", regex=True)
    .replace({"Newcredit": "New credit"})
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
    raise ValueError("Missing requested amount encountered.")

if (apps["requested_amount"] < 0).any():
    raise ValueError("Negative requested amount encountered.")

# ============================================================
# 5. PREPARE OUTCOME TIMESTAMPS
# ============================================================

outcomes["first_terminal_status_timestamp_utc"] = (
    pd.to_datetime(
        outcomes["first_terminal_status_timestamp_utc"],
        format="ISO8601",
        utc=True,
        errors="coerce"
    )
)

# Use only classified business outcomes.
outcomes = outcomes[
    outcomes["outcome_label"].isin(OUTCOMES)
].copy()

# ============================================================
# 6. PREPARE TASK SCHEDULE TIMESTAMPS
# ============================================================

tasks = tasks[
    tasks["activity"].isin(ACTIVITIES)
].copy()

tasks["schedule_timestamp_utc"] = pd.to_datetime(
    tasks["schedule_timestamp_utc"],
    format="ISO8601",
    utc=True,
    errors="coerce"
)

# Join outcomes to workflow task records.
task_outcomes = tasks.merge(
    outcomes[
        [
            "case_id",
            "first_terminal_status_timestamp_utc"
        ]
    ],
    on="case_id",
    how="inner",
    validate="many_to_one"
)

# Retain tasks scheduled on or before the application outcome.
task_outcomes = task_outcomes[
    task_outcomes["schedule_timestamp_utc"].notna()
    & task_outcomes["first_terminal_status_timestamp_utc"].notna()
    & (
        task_outcomes["schedule_timestamp_utc"]
        <= task_outcomes["first_terminal_status_timestamp_utc"]
    )
].copy()

# ============================================================
# 7. PREPARE APPLICATION BASE DATA
# ============================================================

base = apps.merge(
    outcomes[
        ["case_id", "outcome_label"]
    ],
    on="case_id",
    how="inner",
    validate="one_to_one"
)

if base["outcome_label"].isna().any():
    raise ValueError("Missing outcome label.")

# ============================================================
# 8. MODEL EACH ACTIVITY SEPARATELY
# ============================================================

all_model_results = []
audit_records = []

for activity in ACTIVITIES:

    print("\n" + "-" * 75)
    print("MODELLING ACTIVITY:", activity)
    print("-" * 75)

    activity_tasks = task_outcomes[
        task_outcomes["activity"] == activity
    ].copy()

    # Count unique task instances scheduled before outcome.
    counts = (
        activity_tasks.groupby("case_id")
        ["task_instance_id"]
        .nunique()
        .rename("pre_outcome_task_count")
        .reset_index()
    )

    # The model cohort consists only of applications with
    # at least one task scheduled before their outcome.
    model_data = base.merge(
        counts,
        on="case_id",
        how="inner",
        validate="one_to_one"
    )

    if model_data.empty:
        raise ValueError(
            f"No eligible applications for {activity}"
        )

    model_data["repeat_task_2plus"] = (
        model_data["pre_outcome_task_count"] >= 2
    ).astype(int)

    # --------------------------------------------------------
    # 8A. RARE LOAN-GOAL CATEGORIES
    # --------------------------------------------------------

    goal_counts = model_data["loan_goal"].value_counts()

    rare_goals = goal_counts[
        goal_counts < 50
    ].index.tolist()

    model_data["loan_goal_model"] = (
        model_data["loan_goal"].where(
            ~model_data["loan_goal"].isin(rare_goals),
            "RARE_LOAN_GOAL"
        )
    )

    # --------------------------------------------------------
    # 8B. REQUESTED AMOUNT
    # --------------------------------------------------------

    model_data["requested_amount_zero"] = (
        model_data["requested_amount"] == 0
    ).astype(int)

    model_data["log_requested_amount"] = np.log1p(
        model_data["requested_amount"]
    )

    amount_mean = model_data[
        "log_requested_amount"
    ].mean()

    amount_std = model_data[
        "log_requested_amount"
    ].std()

    if not np.isfinite(amount_std) or amount_std == 0:
        raise ValueError(
            "Requested amount has no usable variation."
        )

    model_data["log_requested_amount_z"] = (
        model_data["log_requested_amount"] - amount_mean
    ) / amount_std

    # --------------------------------------------------------
    # 8C. APPLICATION TYPE REFERENCE
    # --------------------------------------------------------

    model_data["application_type"] = (
        model_data["application_type"].replace(
            {"Newcredit": "New credit"}
        )
    )

    valid_application_types = {
        "New credit",
        "Limit raise"
    }

    unexpected_types = (
        set(model_data["application_type"].dropna())
        - valid_application_types
    )

    if unexpected_types:
        raise ValueError(
            f"Unexpected application types: {unexpected_types}"
        )

    model_data["application_type_model"] = pd.Categorical(
        model_data["application_type"],
        categories=["New credit", "Limit raise"]
    )

    # Car is the reference loan goal when available.
    goal_levels = sorted(
        model_data["loan_goal_model"].unique()
    )

    if "Car" in goal_levels:
        goal_levels.remove("Car")
        goal_levels = ["Car"] + goal_levels

    model_data["loan_goal_model"] = pd.Categorical(
        model_data["loan_goal_model"],
        categories=goal_levels
    )

    # --------------------------------------------------------
    # 8D. CREATE PREDICTOR MATRIX
    # --------------------------------------------------------

    categorical_predictors = pd.get_dummies(
        model_data[
            [
                "application_type_model",
                "loan_goal_model"
            ]
        ],
        drop_first=True,
        dtype=float
    )

    numeric_predictors = pd.DataFrame(
        {
            "repeat_task_2plus": (
                model_data["repeat_task_2plus"].astype(float)
            ),

            "requested_amount_zero": (
                model_data["requested_amount_zero"].astype(float)
            ),

            "log_requested_amount_z": (
                model_data["log_requested_amount_z"].astype(float)
            )
        },
        index=model_data.index
    )

    X = pd.concat(
        [
            numeric_predictors,
            categorical_predictors
        ],
        axis=1
    )

    X = sm.add_constant(
        X,
        has_constant="add"
    ).astype(float)

    # Remove any constant predictor other than intercept.
    for column in list(X.columns):
        if column == "const":
            continue
        if X[column].nunique(dropna=False) <= 1:
            X = X.drop(columns=column)

    # --------------------------------------------------------
    # 8E. ENCODE OUTCOME
    # --------------------------------------------------------

    y = pd.Categorical(
        model_data["outcome_label"],
        categories=OUTCOMES
    ).codes

    if (y < 0).any():
        raise ValueError("Unexpected outcome category.")

    outcome_counts = (
        model_data["outcome_label"]
        .value_counts()
        .to_dict()
    )

    if any(outcome_counts.get(category, 0) == 0 for category in OUTCOMES):
        raise ValueError(
            f"One or more outcome categories are absent: {outcome_counts}"
        )

    if len(model_data) <= X.shape[1] * 5:
        raise ValueError(
            "Insufficient observations relative to model parameters."
        )

    # --------------------------------------------------------
    # 8F. FIT MULTINOMIAL LOGISTIC REGRESSION
    # --------------------------------------------------------

    print("Eligible applications:", f"{len(model_data):,}")
    print("Outcome counts:", outcome_counts)
    print("One-task applications:", int(
        (model_data["repeat_task_2plus"] == 0).sum()
    ))
    print("Two-or-more-task applications:", int(
        (model_data["repeat_task_2plus"] == 1).sum()
    ))
    print("Predictor count:", X.shape[1])

    model = sm.MNLogit(y, X)

    with warnings.catch_warnings(record=True):
        warnings.simplefilter("always")

        try:
            fitted = model.fit(
                method="newton",
                maxiter=200,
                disp=False
            )
        except Exception:
            fitted = model.fit(
                method="bfgs",
                maxiter=1000,
                disp=False
            )

    converged = bool(
        fitted.mle_retvals.get("converged", False)
    )

    if not converged:
        print(
            "WARNING: Model did not report convergence."
            " Interpret estimates cautiously."
        )

    # --------------------------------------------------------
    # 8G. EXTRACT ODDS RATIOS AND CONFIDENCE INTERVALS
    # --------------------------------------------------------

    params = fitted.params
    standard_errors = fitted.bse
    p_values = fitted.pvalues

    for column in params.columns:

        outcome_code = int(column)
        outcome_name = OUTCOMES[outcome_code + 1]

        for predictor in params.index:

            beta = float(params.loc[predictor, column])

            se = float(
                standard_errors.loc[predictor, column]
            )

            p_value = float(
                p_values.loc[predictor, column]
            )

            lower_beta = beta - 1.96 * se
            upper_beta = beta + 1.96 * se

            all_model_results.append(
                {
                    "activity": activity,

                    "outcome_vs_reference": (
                        f"{outcome_name} vs {REFERENCE_OUTCOME}"
                    ),

                    "predictor": predictor,

                    "coefficient": beta,

                    "odds_ratio": np.exp(
                        np.clip(beta, -30, 30)
                    ),

                    "ci_95_lower": np.exp(
                        np.clip(lower_beta, -30, 30)
                    ),

                    "ci_95_upper": np.exp(
                        np.clip(upper_beta, -30, 30)
                    ),

                    "p_value": p_value,

                    "model_converged": converged,

                    "sample_size": len(model_data)
                }
            )

    # --------------------------------------------------------
    # 8H. SAVE MODEL AUDIT INFORMATION
    # --------------------------------------------------------

    audit_records.append(
        {
            "activity": activity,

            "eligible_application_count": int(
                len(model_data)
            ),

            "applications_with_one_task": int(
                (model_data["pre_outcome_task_count"] == 1).sum()
            ),

            "applications_with_two_or_more_tasks": int(
                (model_data["pre_outcome_task_count"] >= 2).sum()
            ),

            "outcome_counts": {
                str(k): int(v)
                for k, v in outcome_counts.items()
            },

            "rare_loan_goals_pooled": rare_goals,

            "application_type_reference": "New credit",

            "loan_goal_reference": (
                goal_levels[0] if goal_levels else None
            ),

            "outcome_reference": REFERENCE_OUTCOME,

            "requested_amount_zero_count": int(
                model_data["requested_amount_zero"].sum()
            ),

            "model_predictor_count": int(X.shape[1]),

            "model_converged": converged,

            "pseudo_r_squared": float(
                fitted.prsquared
            )
        }
    )

# ============================================================
# 9. SAVE RESULTS
# ============================================================

results = pd.DataFrame(all_model_results)

results = results.sort_values(
    ["activity", "outcome_vs_reference", "predictor"]
)

results.to_csv(
    OUTPUT_RESULTS,
    index=False,
    encoding="utf-8-sig"
)

with OUTPUT_AUDIT.open("w", encoding="utf-8") as f:
    json.dump(
        audit_records,
        f,
        indent=4,
        ensure_ascii=False
    )

# ============================================================
# 10. DISPLAY KEY EXPOSURE RESULTS
# ============================================================

print("\n" + "=" * 75)
print("ADJUSTED REPEATED-TASK ASSOCIATIONS")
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

print("\nALL MODEL COEFFICIENTS")
print(results.to_string(index=False))

print("\nGENERATED REPORTS")
print(OUTPUT_RESULTS.resolve())
print(OUTPUT_AUDIT.resolve())

print(
    f"\nExecution time: "
    f"{time.perf_counter() - start_time:.2f} seconds"
)

print("\nADJUSTED OUTCOME MODELLING COMPLETED.")
print("=" * 75)
