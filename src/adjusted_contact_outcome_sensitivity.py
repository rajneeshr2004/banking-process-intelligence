
from pathlib import Path
import json
import time
import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm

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

RESULT_FILE = (
    OUTPUT_DIR
    / "adjusted_contact_outcome_completed_task_sensitivity.csv"
)

AUDIT_FILE = (
    OUTPUT_DIR
    / "adjusted_contact_outcome_completed_task_sensitivity.json"
)

start_time = time.perf_counter()

print("=" * 75)
print("STRICT COMPLETED-TASK SENSITIVITY ANALYSIS")
print("=" * 75)

# ------------------------------------------------------------
# 1. LOAD DATA
# ------------------------------------------------------------

apps = pd.read_csv(APP_FILE, low_memory=False)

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

outcomes = pd.read_csv(
    OUTCOME_FILE,
    usecols=[
        "case_id",
        "outcome_label",
        "first_terminal_status_timestamp_utc"
    ],
    low_memory=False
)

for name, frame in [
    ("Applications", apps),
    ("Outcomes", outcomes)
]:
    if frame["case_id"].duplicated().any():
        raise ValueError(f"Duplicate case IDs in {name}.")

if tasks["task_instance_id"].duplicated().any():
    raise ValueError("Duplicate task instance IDs.")

for frame in [apps, tasks, outcomes]:
    frame["case_id"] = frame["case_id"].astype(str)

# ------------------------------------------------------------
# 2. PREPARE APPLICATION CHARACTERISTICS
# ------------------------------------------------------------

apps["application_type"] = (
    apps["application_type"]
    .astype(str)
    .str.strip()
    .str.replace(r"\s+", " ", regex=True)
    .replace({"Newcredit": "New credit"})
)

apps["loan_goal"] = (
    apps["loan_goal"].astype(str).str.strip()
)

apps["requested_amount"] = pd.to_numeric(
    apps["requested_amount"],
    errors="coerce"
)

if apps["requested_amount"].isna().any():
    raise ValueError("Missing requested amounts.")

if (apps["requested_amount"] < 0).any():
    raise ValueError("Negative requested amounts found.")

# ------------------------------------------------------------
# 3. PREPARE OUTCOME TIMESTAMPS
# ------------------------------------------------------------

outcomes["outcome_timestamp"] = pd.to_datetime(
    outcomes["first_terminal_status_timestamp_utc"],
    format="ISO8601",
    utc=True,
    errors="coerce"
)

outcomes = outcomes[
    outcomes["outcome_label"].isin(OUTCOMES)
].copy()

if outcomes["outcome_timestamp"].isna().any():
    raise ValueError(
        "Classified outcomes contain missing timestamps."
    )

# ------------------------------------------------------------
# 4. PREPARE WORKFLOW TASK TIMESTAMPS
# ------------------------------------------------------------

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

# Match every task to its application's outcome timestamp.
task_outcomes = tasks.merge(
    outcomes[
        ["case_id", "outcome_timestamp"]
    ],
    on="case_id",
    how="inner",
    validate="many_to_one"
)

# STRICT RULE:
# Count only tasks with an observed terminal timestamp
# on or before the application's recorded outcome timestamp.

completed_before_outcome = task_outcomes[
    task_outcomes["schedule_timestamp"].notna()
    & task_outcomes["terminal_timestamp"].notna()
    & (
        task_outcomes["schedule_timestamp"]
        <= task_outcomes["outcome_timestamp"]
    )
    & (
        task_outcomes["terminal_timestamp"]
        <= task_outcomes["outcome_timestamp"]
    )
].copy()

# ------------------------------------------------------------
# 5. BASE APPLICATION DATA
# ------------------------------------------------------------

base = apps.merge(
    outcomes[
        ["case_id", "outcome_label"]
    ],
    on="case_id",
    how="inner",
    validate="one_to_one"
)

all_results = []
audit_records = []

# ------------------------------------------------------------
# 6. FIT SEPARATE MODELS
# ------------------------------------------------------------

for activity in ACTIVITIES:

    print("\n" + "-" * 75)
    print("ACTIVITY:", activity)
    print("-" * 75)

    activity_tasks = completed_before_outcome[
        completed_before_outcome["activity"] == activity
    ]

    # Count unique task instances completed before outcome.
    counts = (
        activity_tasks.groupby("case_id")[
            "task_instance_id"
        ]
        .nunique()
        .rename("completed_tasks_before_outcome")
        .reset_index()
    )

    # Cohort: applications with at least one qualifying task.
    data = base.merge(
        counts,
        on="case_id",
        how="inner",
        validate="one_to_one"
    )

    if data.empty:
        raise ValueError(
            f"No eligible applications for {activity}."
        )

    data["repeat_task_2plus"] = (
        data["completed_tasks_before_outcome"] >= 2
    ).astype(int)

    # --------------------------------------------------------
    # 6A. POOL RARE LOAN GOALS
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
    # 6B. REQUESTED AMOUNT CONTROLS
    # --------------------------------------------------------

    data["requested_amount_zero"] = (
        data["requested_amount"] == 0
    ).astype(int)

    data["log_requested_amount"] = np.log1p(
        data["requested_amount"]
    )

    mean_amount = data["log_requested_amount"].mean()
    std_amount = data["log_requested_amount"].std()

    if not np.isfinite(std_amount) or std_amount == 0:
        raise ValueError("Invalid requested amount variation.")

    data["log_requested_amount_z"] = (
        data["log_requested_amount"] - mean_amount
    ) / std_amount

    # --------------------------------------------------------
    # 6C. CATEGORICAL PREDICTORS
    # --------------------------------------------------------

    data["application_type"] = (
        data["application_type"].replace(
            {"Newcredit": "New credit"}
        )
    )

    if not set(data["application_type"].dropna()).issubset(
        {"New credit", "Limit raise"}
    ):
        raise ValueError("Unexpected application type.")

    type_categories = ["New credit", "Limit raise"]

    data["application_type_model"] = pd.Categorical(
        data["application_type"],
        categories=type_categories
    )

    goal_categories = sorted(
        data["loan_goal_model"].unique()
    )

    if "Car" in goal_categories:
        goal_categories.remove("Car")
        goal_categories.insert(0, "Car")

    data["loan_goal_model"] = pd.Categorical(
        data["loan_goal_model"],
        categories=goal_categories
    )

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
            "repeat_task_2plus": data[
                "repeat_task_2plus"
            ].astype(float),

            "requested_amount_zero": data[
                "requested_amount_zero"
            ].astype(float),

            "log_requested_amount_z": data[
                "log_requested_amount_z"
            ].astype(float)
        },
        index=data.index
    )

    X = pd.concat(
        [numeric_X, categorical_X],
        axis=1
    )

    X = sm.add_constant(
        X,
        has_constant="add"
    ).astype(float)

    # Remove constant predictors except the intercept.
    for column in list(X.columns):
        if column != "const" and X[column].nunique() <= 1:
            X = X.drop(columns=column)

    # --------------------------------------------------------
    # 6D. OUTCOME ENCODING
    # --------------------------------------------------------

    y = pd.Categorical(
        data["outcome_label"],
        categories=OUTCOMES
    ).codes

    if (y < 0).any():
        raise ValueError("Invalid outcome category.")

    outcome_counts = (
        data["outcome_label"].value_counts().to_dict()
    )

    if any(
        outcome_counts.get(outcome, 0) == 0
        for outcome in OUTCOMES
    ):
        raise ValueError(
            f"Missing outcome category: {outcome_counts}"
        )

    if len(data) <= X.shape[1] * 5:
        raise ValueError("Insufficient observations for model.")

    print("Eligible applications:", f"{len(data):,}")
    print("Outcome distribution:", outcome_counts)
    print(
        "One completed task:",
        int((data["repeat_task_2plus"] == 0).sum())
    )
    print(
        "Two or more completed tasks:",
        int((data["repeat_task_2plus"] == 1).sum())
    )

    # --------------------------------------------------------
    # 6E. MULTINOMIAL LOGISTIC REGRESSION
    # --------------------------------------------------------

    model = sm.MNLogit(y, X)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")

        try:
            fitted = model.fit(
                method="newton",
                maxiter=300,
                disp=False
            )
        except Exception:
            fitted = model.fit(
                method="bfgs",
                maxiter=1500,
                disp=False
            )

    converged = bool(
        fitted.mle_retvals.get("converged", False)
    )

    if not converged:
        print("WARNING: Model convergence not confirmed.")

    # --------------------------------------------------------
    # 6F. EXTRACT ODDS RATIOS
    # --------------------------------------------------------

    for column in fitted.params.columns:

        outcome_index = int(column)
        outcome_name = OUTCOMES[outcome_index + 1]

        for predictor in fitted.params.index:

            beta = float(
                fitted.params.loc[predictor, column]
            )

            se = float(
                fitted.bse.loc[predictor, column]
            )

            p_value = float(
                fitted.pvalues.loc[predictor, column]
            )

            lower = beta - 1.96 * se
            upper = beta + 1.96 * se

            all_results.append(
                {
                    "activity": activity,

                    "outcome_vs_reference": (
                        f"{outcome_name} vs POSITIVE_OUTCOME"
                    ),

                    "predictor": predictor,

                    "coefficient": beta,

                    "odds_ratio": np.exp(
                        np.clip(beta, -30, 30)
                    ),

                    "ci_95_lower": np.exp(
                        np.clip(lower, -30, 30)
                    ),

                    "ci_95_upper": np.exp(
                        np.clip(upper, -30, 30)
                    ),

                    "p_value": p_value,

                    "model_converged": converged,

                    "sample_size": len(data)
                }
            )

    audit_records.append(
        {
            "activity": activity,

            "eligible_applications": int(len(data)),

            "applications_with_one_completed_task": int(
                (data["repeat_task_2plus"] == 0).sum()
            ),

            "applications_with_two_or_more_completed_tasks": int(
                (data["repeat_task_2plus"] == 1).sum()
            ),

            "outcome_counts": {
                str(key): int(value)
                for key, value in outcome_counts.items()
            },

            "rare_loan_goals_pooled": rare_goals,

            "reference_outcome": "POSITIVE_OUTCOME",

            "model_converged": converged,

            "pseudo_r_squared": float(fitted.prsquared),

            "task_definition": (
                "Unique task instances with both schedule and "
                "terminal timestamps on or before application outcome."
            )
        }
    )

# ------------------------------------------------------------
# 7. SAVE RESULTS AND AUDIT
# ------------------------------------------------------------

results = pd.DataFrame(all_results)

results.to_csv(
    RESULT_FILE,
    index=False,
    encoding="utf-8-sig"
)

with AUDIT_FILE.open("w", encoding="utf-8") as f:
    json.dump(
        audit_records,
        f,
        indent=4,
        ensure_ascii=False
    )

# ------------------------------------------------------------
# 8. DISPLAY KEY RESULTS
# ------------------------------------------------------------

print("\n" + "=" * 75)
print("STRICT COMPLETED-TASK SENSITIVITY RESULTS")
print("=" * 75)

key = results[
    results["predictor"] == "repeat_task_2plus"
]

print(
    key[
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

print("\nGENERATED REPORTS")
print(RESULT_FILE.resolve())
print(AUDIT_FILE.resolve())

print(
    f"\nExecution time: "
    f"{time.perf_counter() - start_time:.2f} seconds"
)

print("\nSENSITIVITY ANALYSIS COMPLETED.")
print("=" * 75)
