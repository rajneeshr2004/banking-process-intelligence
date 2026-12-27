
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timezone
import csv
import json
import time


# ============================================================
# 1. CONFIGURATION
# ============================================================

EVENT_FILE = Path("data/processed/events.csv")
APPLICATION_FILE = Path("data/processed/applications.csv")
PROFILE_FILE = Path("reports/data_profile.json")

REPORT_DIR = Path("reports")
REPORT_DIR.mkdir(parents=True, exist_ok=True)

OUTCOME_FILE = REPORT_DIR / "application_outcomes.csv"
LIFECYCLE_FILE = REPORT_DIR / "workflow_lifecycle_summary.csv"
OFFER_FILE = REPORT_DIR / "application_offer_counts.csv"
AUDIT_FILE = REPORT_DIR / "process_semantics_audit.json"

TERMINAL_ACTIVITIES = {
    "A_Pending",
    "A_Denied",
    "A_Cancelled"
}

OUTCOME_LABELS = {
    "A_Pending": "POSITIVE_OUTCOME",
    "A_Denied": "BANK_DECLINED",
    "A_Cancelled": "CUSTOMER_CANCELLED"
}

for path in [EVENT_FILE, APPLICATION_FILE]:

    if not path.exists():
        raise FileNotFoundError(path.resolve())


start_time = time.perf_counter()


# ============================================================
# 2. LOAD APPLICATION IDENTIFIERS
# ============================================================

application_ids = []

with APPLICATION_FILE.open(
    "r",
    newline="",
    encoding="utf-8"
) as f:

    reader = csv.DictReader(f)

    for row in reader:

        application_ids.append(row["case_id"])


application_id_set = set(application_ids)

if len(application_ids) != len(application_id_set):

    raise ValueError(
        "Duplicate application IDs detected in applications.csv"
    )


# ============================================================
# 3. INITIALISE AUDIT STRUCTURES
# ============================================================

all_event_case_ids = set()

event_count_by_case = Counter()

terminal_event_counts = Counter()

terminal_cases = {
    activity: set()
    for activity in TERMINAL_ACTIVITIES
}

terminal_statuses_by_case = defaultdict(set)

terminal_events_by_case = Counter()

terminal_timestamp_by_case = {}

activity_case_counts = defaultdict(set)

workflow_lifecycle_counts = Counter()

workflow_lifecycle_cases = defaultdict(set)

offer_ids_by_case = defaultdict(set)

offer_cases_by_id = defaultdict(set)

total_event_rows = 0

invalid_terminal_timestamps = 0


# ============================================================
# 4. TIMESTAMP PARSER
# ============================================================

def parse_timestamp(value):

    if not value:
        return None

    try:

        timestamp = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if timestamp.tzinfo is None:

            timestamp = timestamp.replace(
                tzinfo=timezone.utc
            )

        return timestamp.astimezone(timezone.utc)

    except (ValueError, TypeError, OverflowError):

        return None


# ============================================================
# 5. STREAM EVENT DATA
# ============================================================

print("=" * 70)
print("BPI CHALLENGE 2017 - PROCESS SEMANTICS AUDIT")
print("=" * 70)

print("\nReading analytical event table...\n")


with EVENT_FILE.open(
    "r",
    newline="",
    encoding="utf-8"
) as f:

    reader = csv.DictReader(f)

    for row in reader:

        total_event_rows += 1

        case_id = row["case_id"]
        activity = row["activity"]
        timestamp_raw = row["timestamp_utc"]

        all_event_case_ids.add(case_id)

        event_count_by_case[case_id] += 1

        # ----------------------------------------------------
        # 5A. Application outcome markers
        # ----------------------------------------------------

        if activity in TERMINAL_ACTIVITIES:

            terminal_event_counts[activity] += 1

            terminal_cases[activity].add(case_id)

            terminal_statuses_by_case[case_id].add(
                activity
            )

            terminal_events_by_case[case_id] += 1

            timestamp = parse_timestamp(timestamp_raw)

            if timestamp is None:

                invalid_terminal_timestamps += 1

            else:

                previous = terminal_timestamp_by_case.get(
                    case_id
                )

                if previous is None or timestamp < previous:

                    terminal_timestamp_by_case[case_id] = timestamp

        # ----------------------------------------------------
        # 5B. Other important application state activities
        # ----------------------------------------------------

        if activity in ["A_Accepted", "A_Complete"]:

            activity_case_counts[activity].add(case_id)

        # ----------------------------------------------------
        # 5C. Workflow lifecycle analysis
        # ----------------------------------------------------

        if row["event_origin"] == "Workflow":

            lifecycle = row["lifecycle_transition"]

            key = (activity, lifecycle)

            workflow_lifecycle_counts[key] += 1

            workflow_lifecycle_cases[key].add(case_id)

        # ----------------------------------------------------
        # 5D. Offer-to-application relationship
        # ----------------------------------------------------

        offer_id = row["offer_id"].strip()

        if offer_id:

            offer_ids_by_case[case_id].add(offer_id)

            offer_cases_by_id[offer_id].add(case_id)

        # ----------------------------------------------------
        # 5E. Progress reporting
        # ----------------------------------------------------

        if total_event_rows % 200000 == 0:

            print(
                f"Processed {total_event_rows:,} event rows"
            )


# ============================================================
# 6. APPLICATION OUTCOME CLASSIFICATION
# ============================================================

outcome_counts = Counter()

outcome_records = []

multiple_status_cases = []

for case_id in application_ids:

    statuses = terminal_statuses_by_case.get(
        case_id,
        set()
    )

    if len(statuses) == 0:

        outcome_marker = "NO_TERMINAL_STATUS_RECORDED"

        outcome_label = "UNCLASSIFIED"

    elif len(statuses) > 1:

        outcome_marker = "|".join(sorted(statuses))

        outcome_label = "MULTIPLE_TERMINAL_STATUSES"

        multiple_status_cases.append(case_id)

    else:

        outcome_marker = next(iter(statuses))

        outcome_label = OUTCOME_LABELS[outcome_marker]

    outcome_counts[outcome_label] += 1

    timestamp = terminal_timestamp_by_case.get(
        case_id
    )

    outcome_records.append({

        "case_id": case_id,

        "outcome_marker": outcome_marker,

        "outcome_label": outcome_label,

        "terminal_status_event_count": (
            terminal_events_by_case.get(case_id, 0)
        ),

        "first_terminal_status_timestamp_utc": (
            timestamp.isoformat() if timestamp else ""
        )

    })


# ============================================================
# 7. CHECK TERMINAL STATUS OVERLAPS
# ============================================================

status_overlaps = {}

activities_list = list(TERMINAL_ACTIVITIES)

for i, activity_a in enumerate(activities_list):

    for activity_b in activities_list[i + 1:]:

        overlap = (
            terminal_cases[activity_a]
            & terminal_cases[activity_b]
        )

        status_overlaps[
            f"{activity_a} vs {activity_b}"
        ] = len(overlap)


# ============================================================
# 8. APPLICATION-LEVEL OFFER COUNTS
# ============================================================

offer_distribution = Counter()

applications_with_offers = 0

applications_with_multiple_offers = 0

maximum_offers_per_application = 0

offer_records = []

for case_id in application_ids:

    number_of_offers = len(
        offer_ids_by_case.get(case_id, set())
    )

    offer_distribution[number_of_offers] += 1

    if number_of_offers > 0:

        applications_with_offers += 1

    if number_of_offers > 1:

        applications_with_multiple_offers += 1

    maximum_offers_per_application = max(
        maximum_offers_per_application,
        number_of_offers
    )

    offer_records.append({

        "case_id": case_id,

        "unique_offer_count": number_of_offers

    })


# ============================================================
# 9. BUILD WORKFLOW LIFECYCLE SUMMARY
# ============================================================

lifecycle_records = []

for (activity, lifecycle), event_count in sorted(
    workflow_lifecycle_counts.items()
):

    lifecycle_records.append({

        "activity": activity,

        "lifecycle_transition": lifecycle,

        "event_count": event_count,

        "unique_applications": len(
            workflow_lifecycle_cases[(activity, lifecycle)]
        )

    })


# ============================================================
# 10. VALIDATE CASE RECONCILIATION
# ============================================================

missing_from_events = (
    application_id_set - all_event_case_ids
)

extra_in_events = (
    all_event_case_ids - application_id_set
)

case_event_count_mismatches = []

# Cross-check application event totals against actual events.
with APPLICATION_FILE.open(
    "r",
    newline="",
    encoding="utf-8"
) as f:

    reader = csv.DictReader(f)

    for row in reader:

        case_id = row["case_id"]

        expected = int(row["total_events"])

        actual = event_count_by_case.get(case_id, 0)

        if expected != actual:

            case_event_count_mismatches.append({

                "case_id": case_id,

                "expected_events": expected,

                "actual_events": actual

            })


# ============================================================
# 11. BUILD FINAL AUDIT REPORT
# ============================================================

unclassified_count = outcome_counts.get(
    "UNCLASSIFIED", 0
)

summary = {

    "dataset": "BPI Challenge 2017",

    "applications": len(application_ids),

    "event_rows": total_event_rows,

    "unique_applications_in_event_table": len(
        all_event_case_ids
    ),

    "case_reconciliation": {

        "applications_missing_from_events": len(
            missing_from_events
        ),

        "extra_applications_in_events": len(
            extra_in_events
        ),

        "event_count_mismatches": len(
            case_event_count_mismatches
        )

    },

    "application_outcomes": {

        "unique_applications_by_status": {

            activity: len(terminal_cases[activity])

            for activity in TERMINAL_ACTIVITIES

        },

        "terminal_status_event_counts": dict(
            terminal_event_counts
        ),

        "outcome_label_counts": dict(
            outcome_counts
        ),

        "applications_without_terminal_status": (
            unclassified_count
        ),

        "applications_with_multiple_terminal_statuses": len(
            multiple_status_cases
        ),

        "status_overlaps": status_overlaps,

        "invalid_terminal_timestamps": (
            invalid_terminal_timestamps
        )

    },

    "other_application_activity_counts": {

        activity: len(case_ids)

        for activity, case_ids in activity_case_counts.items()

    },

    "workflow_lifecycle_event_counts": {

        lifecycle: sum(

            count

            for (activity, transition), count
            in workflow_lifecycle_counts.items()

            if transition == lifecycle

        )

        for lifecycle in sorted({

            transition

            for _, transition in workflow_lifecycle_counts

        })

    },

    "workflow_activity_lifecycle_pairs": {

        f"{activity}|{lifecycle}": {

            "event_count": count,

            "unique_applications": len(
                workflow_lifecycle_cases[(activity, lifecycle)]
            )

        }

        for (activity, lifecycle), count
        in workflow_lifecycle_counts.items()

    },

    "offer_relationships": {

        "unique_offer_ids": len(offer_cases_by_id),

        "applications_with_offers": applications_with_offers,

        "applications_with_multiple_offers": (
            applications_with_multiple_offers
        ),

        "maximum_offers_per_application": (
            maximum_offers_per_application
        ),

        "offer_ids_linked_to_multiple_applications": sum(

            1 for cases in offer_cases_by_id.values()

            if len(cases) > 1

        ),

        "offer_count_distribution": {

            str(k): v

            for k, v in sorted(offer_distribution.items())

        }

    }

}


# ============================================================
# 12. SAVE APPLICATION OUTCOME FILE
# ============================================================

with OUTCOME_FILE.open(
    "w",
    newline="",
    encoding="utf-8-sig"
) as f:

    writer = csv.DictWriter(

        f,

        fieldnames=[

            "case_id",

            "outcome_marker",

            "outcome_label",

            "terminal_status_event_count",

            "first_terminal_status_timestamp_utc"

        ]

    )

    writer.writeheader()

    writer.writerows(outcome_records)


# ============================================================
# 13. SAVE WORKFLOW LIFECYCLE FILE
# ============================================================

with LIFECYCLE_FILE.open(
    "w",
    newline="",
    encoding="utf-8-sig"
) as f:

    writer = csv.DictWriter(

        f,

        fieldnames=[

            "activity",

            "lifecycle_transition",

            "event_count",

            "unique_applications"

        ]

    )

    writer.writeheader()

    writer.writerows(lifecycle_records)


# ============================================================
# 14. SAVE APPLICATION OFFER COUNTS
# ============================================================

with OFFER_FILE.open(
    "w",
    newline="",
    encoding="utf-8-sig"
) as f:

    writer = csv.DictWriter(

        f,

        fieldnames=[

            "case_id",

            "unique_offer_count"

        ]

    )

    writer.writeheader()

    writer.writerows(offer_records)


# ============================================================
# 15. SAVE JSON AUDIT
# ============================================================

with AUDIT_FILE.open(
    "w",
    encoding="utf-8"
) as f:

    json.dump(
        summary,
        f,
        indent=4,
        ensure_ascii=False
    )


# ============================================================
# 16. DISPLAY RESULTS
# ============================================================

print("\n" + "=" * 70)

print("PROCESS SEMANTICS AUDIT RESULTS")

print("=" * 70)

print(f"Applications: {len(application_ids):,}")

print(f"Events: {total_event_rows:,}")

print("\nAPPLICATION OUTCOMES")

for label, count in outcome_counts.most_common():

    percentage = (
        count / len(application_ids) * 100
        if application_ids else 0
    )

    print(
        f"{label}: {count:,} ({percentage:.2f}%)"
    )

print("\nTERMINAL STATUS EVENT COUNTS")

for status, count in terminal_event_counts.items():

    print(f"{status}: {count:,}")

print("\nSTATUS OVERLAPS")

for pair, count in status_overlaps.items():

    print(f"{pair}: {count:,}")

print("\nOTHER APPLICATION STATES")

for activity, cases in activity_case_counts.items():

    print(f"{activity}: {len(cases):,} applications")

print("\nWORKFLOW LIFECYCLE FREQUENCIES")

for lifecycle, count in summary[
    "workflow_lifecycle_event_counts"
].items():

    print(f"{lifecycle}: {count:,}")

print("\nOFFER ANALYSIS")

print(
    "Unique offer IDs:",
    summary["offer_relationships"]["unique_offer_ids"]
)

print(
    "Applications with offers:",
    applications_with_offers
)

print(
    "Applications with multiple offers:",
    applications_with_multiple_offers
)

print(
    "Maximum offers per application:",
    maximum_offers_per_application
)

print("\nRECONCILIATION")

print("Missing applications in event table:", len(
    missing_from_events
))

print("Extra applications in event table:", len(
    extra_in_events
))

print("Event count mismatches:", len(
    case_event_count_mismatches
))

# Hard validation
if missing_from_events or extra_in_events:
    raise ValueError("Application/event case reconciliation failed.")

if case_event_count_mismatches:
    raise ValueError("Application event counts do not reconcile.")

if total_event_rows == 0:
    raise ValueError("No event records were processed.")

print("\nREPORTS GENERATED")

print(OUTCOME_FILE)
print(LIFECYCLE_FILE)
print(OFFER_FILE)
print(AUDIT_FILE)

print(
    f"\nExecution time: "
    f"{time.perf_counter() - start_time:.2f} seconds"
)

print("\nPROCESS SEMANTICS AUDIT COMPLETED.")

print("=" * 70)
