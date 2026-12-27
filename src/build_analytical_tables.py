
from pathlib import Path
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from collections import Counter
import csv
import json
import time


# ============================================================
# 1. CONFIGURATION
# ============================================================

INPUT_FILE = Path("data/raw/bpi_challenge_2017.xes")
OUTPUT_DIR = Path("data/processed")
PROFILE_FILE = Path("reports/data_profile.json")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

EVENT_OUTPUT = OUTPUT_DIR / "events.csv"
APPLICATION_OUTPUT = OUTPUT_DIR / "applications.csv"

EVENT_TEMP = OUTPUT_DIR / "events.tmp"
APPLICATION_TEMP = OUTPUT_DIR / "applications.tmp"

if not INPUT_FILE.exists():
    raise FileNotFoundError(
        f"Dataset not found: {INPUT_FILE.resolve()}"
    )

print("=" * 70)
print("BPI CHALLENGE 2017 - ANALYTICAL DATA ENGINEERING")
print("=" * 70)


# ============================================================
# 2. EXPECTED DATASET COUNTS
# ============================================================

expected_traces = None
expected_events = None

if PROFILE_FILE.exists():

    with PROFILE_FILE.open("r", encoding="utf-8") as f:
        profile = json.load(f)

    expected_traces = profile.get("total_traces")
    expected_events = profile.get("total_events")


# ============================================================
# 3. XML HELPERS
# ============================================================

def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def iter_attributes(parent):
    """
    Recursively extract keyed XES attributes.
    """

    def walk(node, prefix=""):

        for child in node:

            if local_name(child.tag) == "event":
                continue

            key = child.attrib.get("key")
            current_prefix = prefix

            if key:

                current_prefix = (
                    f"{prefix}.{key}" if prefix else key
                )

                yield (
                    current_prefix,
                    local_name(child.tag),
                    child.attrib.get("value")
                )

            yield from walk(child, current_prefix)

    yield from walk(parent)


def extract_attribute_dict(element):

    return {
        key: value
        for key, _, value in iter_attributes(element)
    }


def parse_timestamp(value):

    if value is None or not str(value).strip():
        return None

    timestamp = datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )

    if timestamp.tzinfo is None:

        timestamp = timestamp.replace(
            tzinfo=timezone.utc
        )

    return timestamp.astimezone(timezone.utc)


def timestamp_string(value):

    return value.isoformat() if value else ""


# ============================================================
# 4. COLUMN DEFINITIONS
# ============================================================

EVENT_COLUMNS = [

    "case_id",

    "loan_goal",
    "application_type",
    "requested_amount",

    "activity",
    "timestamp_utc",

    "lifecycle_transition",
    "resource",
    "event_origin",
    "action",
    "event_id",

    "offer_id",
    "first_withdrawal_amount",
    "number_of_terms",
    "accepted",
    "monthly_cost",
    "selected",
    "credit_score",
    "offered_amount",

    "other_event_attributes_json"

]


APPLICATION_COLUMNS = [

    "case_id",

    "loan_goal",
    "application_type",
    "requested_amount",

    "total_events",
    "unique_activities",
    "unique_resources",

    "first_event_timestamp_utc",
    "last_event_timestamp_utc",
    "observed_event_span_hours",

    "final_recorded_activity",
    "final_event_origin",

    "event_origin_counts_json",
    "other_trace_attributes_json"

]


# ============================================================
# 5. ATTRIBUTE MAPPING
# ============================================================

EVENT_MAPPING = {

    "concept:name": "activity",
    "time:timestamp": "timestamp_utc",

    "lifecycle:transition": "lifecycle_transition",
    "org:resource": "resource",
    "EventOrigin": "event_origin",
    "Action": "action",
    "EventID": "event_id",

    "OfferID": "offer_id",
    "FirstWithdrawalAmount": "first_withdrawal_amount",
    "NumberOfTerms": "number_of_terms",
    "Accepted": "accepted",
    "MonthlyCost": "monthly_cost",
    "Selected": "selected",
    "CreditScore": "credit_score",
    "OfferedAmount": "offered_amount"

}


TRACE_MAPPING = {

    "concept:name": "case_id",
    "LoanGoal": "loan_goal",
    "ApplicationType": "application_type",
    "RequestedAmount": "requested_amount"

}


# ============================================================
# 6. INITIALISE COUNTERS
# ============================================================

total_traces = 0
total_events = 0

missing_case_ids = 0
missing_event_timestamps = 0
missing_activity_names = 0

applications = []

start_time = time.perf_counter()


# ============================================================
# 7. OPEN OUTPUT FILES
# ============================================================

try:

    with (
        INPUT_FILE.open("rb") as source,
        EVENT_TEMP.open("w", newline="", encoding="utf-8") as event_file
    ):

        event_writer = csv.DictWriter(
            event_file,
            fieldnames=EVENT_COLUMNS,
            extrasaction="ignore"
        )

        event_writer.writeheader()

        root = None

        # ====================================================
        # 8. STREAM XES FILE
        # ====================================================

        for event_type, element in ET.iterparse(
            source,
            events=("start", "end")
        ):

            if event_type == "start" and root is None:
                root = element

            if event_type != "end":
                continue

            if local_name(element.tag) != "trace":
                continue

            total_traces += 1

            # ------------------------------------------------
            # 8A. Extract application attributes
            # ------------------------------------------------

            trace_attrs = extract_attribute_dict(element)

            case_id = trace_attrs.get("concept:name")

            if not case_id:

                missing_case_ids += 1

                root.clear()
                continue

            loan_goal = trace_attrs.get("LoanGoal", "")

            application_type = trace_attrs.get(
                "ApplicationType", ""
            )

            requested_amount = trace_attrs.get(
                "RequestedAmount", ""
            )

            # ------------------------------------------------
            # 8B. Initialise application summary
            # ------------------------------------------------

            event_count = 0

            unique_activities = set()
            unique_resources = set()

            event_origins = Counter()

            first_timestamp = None
            last_timestamp = None

            final_activity = ""
            final_origin = ""

            # ------------------------------------------------
            # 8C. Process events one at a time
            # ------------------------------------------------

            for event in element:

                if local_name(event.tag) != "event":
                    continue

                total_events += 1
                event_count += 1

                attrs = extract_attribute_dict(event)

                activity = attrs.get("concept:name", "")
                timestamp_raw = attrs.get("time:timestamp", "")

                timestamp = parse_timestamp(timestamp_raw)

                if timestamp is None:
                    missing_event_timestamps += 1

                if not activity:
                    missing_activity_names += 1

                resource = attrs.get("org:resource", "")
                origin = attrs.get("EventOrigin", "")

                # --------------------------------------------
                # Application-level aggregations
                # --------------------------------------------

                if activity:
                    unique_activities.add(activity)

                if resource:
                    unique_resources.add(resource)

                if origin:
                    event_origins[origin] += 1

                if timestamp is not None:

                    if (
                        first_timestamp is None
                        or timestamp < first_timestamp
                    ):
                        first_timestamp = timestamp

                    if (
                        last_timestamp is None
                        or timestamp >= last_timestamp
                    ):
                        last_timestamp = timestamp

                        final_activity = activity
                        final_origin = origin

                # --------------------------------------------
                # Prepare standard event-level columns
                # --------------------------------------------

                row = {

                    "case_id": case_id,

                    "loan_goal": loan_goal,
                    "application_type": application_type,
                    "requested_amount": requested_amount,

                    "activity": activity,
                    "timestamp_utc": timestamp_string(timestamp)

                }

                # Map event attributes
                mapped_source_keys = set(EVENT_MAPPING.keys())

                for source_key, target_key in EVENT_MAPPING.items():

                    if source_key == "concept:name":
                        continue

                    value = attrs.get(source_key, "")

                    if source_key == "time:timestamp":
                        value = timestamp_string(timestamp)

                    row[target_key] = value or ""

                # Preserve any additional unrecognised event attributes
                other_attributes = {

                    key: value

                    for key, value in attrs.items()

                    if key not in mapped_source_keys
                }

                row["other_event_attributes_json"] = json.dumps(
                    other_attributes,
                    ensure_ascii=False
                )

                event_writer.writerow(row)

            # ------------------------------------------------
            # 8D. Build application-level record
            # ------------------------------------------------

            observed_span_hours = ""

            if (
                first_timestamp is not None
                and last_timestamp is not None
            ):

                observed_span_hours = round(
                    (
                        last_timestamp - first_timestamp
                    ).total_seconds() / 3600,
                    4
                )

            mapped_trace_keys = set(TRACE_MAPPING.keys())

            other_trace_attributes = {

                key: value

                for key, value in trace_attrs.items()

                if key not in mapped_trace_keys
            }

            application_row = {

                "case_id": case_id,

                "loan_goal": loan_goal,

                "application_type": application_type,

                "requested_amount": requested_amount,

                "total_events": event_count,

                "unique_activities": len(unique_activities),

                "unique_resources": len(unique_resources),

                "first_event_timestamp_utc": timestamp_string(
                    first_timestamp
                ),

                "last_event_timestamp_utc": timestamp_string(
                    last_timestamp
                ),

                "observed_event_span_hours": observed_span_hours,

                "final_recorded_activity": final_activity,

                "final_event_origin": final_origin,

                "event_origin_counts_json": json.dumps(
                    dict(event_origins)
                ),

                "other_trace_attributes_json": json.dumps(
                    other_trace_attributes,
                    ensure_ascii=False
                )

            }

            applications.append(application_row)

            # ------------------------------------------------
            # 8E. Free completed XML trace
            # ------------------------------------------------

            if root is not None:
                root.clear()

            # ------------------------------------------------
            # 8F. Progress updates
            # ------------------------------------------------

            if total_traces % 5000 == 0:

                elapsed = time.perf_counter() - start_time

                print(
                    f"Processed {total_traces:,} applications | "
                    f"{total_events:,} events | "
                    f"Elapsed: {elapsed:.1f} seconds"
                )

    # ========================================================
    # 9. SAVE APPLICATION TABLE
    # ========================================================

    with APPLICATION_TEMP.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as application_file:

        application_writer = csv.DictWriter(
            application_file,
            fieldnames=APPLICATION_COLUMNS
        )

        application_writer.writeheader()

        application_writer.writerows(applications)

    # ========================================================
    # 10. VERIFY OUTPUT COUNTS
    # ========================================================

    print("\n" + "=" * 70)
    print("DATA ENGINEERING VALIDATION")
    print("=" * 70)

    print(f"Applications processed: {total_traces:,}")
    print(f"Event records processed: {total_events:,}")

    print(f"Missing case IDs: {missing_case_ids:,}")

    print(
        f"Missing event timestamps: "
        f"{missing_event_timestamps:,}"
    )

    print(
        f"Missing activity names: "
        f"{missing_activity_names:,}"
    )

    if expected_traces is not None:

        print(f"Expected applications: {expected_traces:,}")

        assert total_traces == expected_traces, (
            "Application count does not match profile."
        )

    if expected_events is not None:

        print(f"Expected events: {expected_events:,}")

        assert total_events == expected_events, (
            "Event count does not match profile."
        )

    assert missing_case_ids == 0, (
        "Missing application IDs detected."
    )

    assert missing_event_timestamps == 0, (
        "Missing event timestamps detected."
    )

    assert missing_activity_names == 0, (
        "Missing activity names detected."
    )

    # ========================================================
    # 11. PUBLISH COMPLETED OUTPUT FILES
    # ========================================================

    EVENT_TEMP.replace(EVENT_OUTPUT)

    APPLICATION_TEMP.replace(APPLICATION_OUTPUT)

    print("\n" + "=" * 70)

    print("ANALYTICAL TABLES CREATED SUCCESSFULLY")

    print("=" * 70)

    print(f"Events table: {EVENT_OUTPUT.resolve()}")

    print(f"Applications table: {APPLICATION_OUTPUT.resolve()}")

    print(
        f"Events file size: "
        f"{EVENT_OUTPUT.stat().st_size / (1024**2):,.2f} MiB"
    )

    print(
        f"Applications file size: "
        f"{APPLICATION_OUTPUT.stat().st_size / (1024**2):,.2f} MiB"
    )

    print(
        f"\nTotal execution time: "
        f"{time.perf_counter() - start_time:.2f} seconds"
    )

    print("\nSTEP 7 COMPLETED.")

except Exception:

    # Preserve existing final outputs if processing fails.
    # Incomplete temporary outputs are not published.

    raise
