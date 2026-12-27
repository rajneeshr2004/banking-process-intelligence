
from pathlib import Path
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
import csv
import time


# ============================================================
# 1. CONFIGURATION
# ============================================================

FILE_PATH = Path("data/raw/bpi_challenge_2017.xes")
REPORT_DIR = Path("reports")

REPORT_DIR.mkdir(parents=True, exist_ok=True)

if not FILE_PATH.exists():
    raise FileNotFoundError(
        f"Dataset not found: {FILE_PATH.resolve()}"
    )

FILE_SIZE = FILE_PATH.stat().st_size


# ============================================================
# 2. INITIALISE METRICS
# ============================================================

trace_count = 0
total_events = 0

# Application-level quality checks
missing_case_ids = 0
duplicate_case_ids = 0
seen_case_ids = set()

# Event-level quality checks
missing_timestamp_events = 0
traces_with_missing_timestamps = 0
invalid_timestamps = 0
missing_activity_events = 0

# Process sequence quality
out_of_order_traces = 0
empty_traces = 0

# Event counts per application
trace_event_counts = []

# Attribute inventories
trace_attributes = Counter()
event_attributes = Counter()

trace_attribute_types = defaultdict(Counter)
event_attribute_types = defaultdict(Counter)

# Business process frequencies
activities = Counter()
event_origins = Counter()
actions = Counter()
lifecycle_transitions = Counter()
resources = Counter()

# Timestamp boundaries
min_timestamp = None
max_timestamp = None

# Runtime measurement
start_time = time.perf_counter()


# ============================================================
# 3. XML HELPERS
# ============================================================

def local_name(tag):
    """
    Extract XML tag name without its namespace.
    """

    return tag.rsplit("}", 1)[-1]


def iter_attributes(parent):
    """
    Recursively extract XES attributes.

    Returns:
        Attribute key
        Attribute type
        Attribute value

    Nested attribute keys are represented using dot notation.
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


def parse_timestamp(value):
    """
    Parse an XES timestamp and normalise it to UTC.

    Returns:
        timezone-aware UTC datetime
    """

    timestamp = datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )

    if timestamp.tzinfo is None:

        timestamp = timestamp.replace(
            tzinfo=timezone.utc
        )

    return timestamp.astimezone(timezone.utc)


# ============================================================
# 4. START DATASET PROFILING
# ============================================================

print("=" * 70)
print("BPI CHALLENGE 2017 - FULL DATASET PROFILING")
print("=" * 70)

print(f"Dataset: {FILE_PATH.resolve()}")

print(
    f"File size: {FILE_SIZE / (1024 ** 2):,.2f} MiB"
)

print("\nStarting streaming XML inspection...\n")


# ============================================================
# 5. STREAM THE COMPLETE XES FILE
# ============================================================

with FILE_PATH.open("rb") as file:

    root = None

    for event_type, element in ET.iterparse(
        file,
        events=("start", "end")
    ):

        # Capture the XML root
        if event_type == "start" and root is None:

            root = element

        if event_type != "end":
            continue

        # Process completed application traces only
        if local_name(element.tag) != "trace":
            continue

        trace_count += 1

        # ----------------------------------------------------
        # 5A. TRACE-LEVEL ATTRIBUTES
        # ----------------------------------------------------

        case_id = None

        for key, attr_type, value in iter_attributes(element):

            trace_attributes[key] += 1

            trace_attribute_types[key][attr_type] += 1

            if key == "concept:name":
                case_id = value

        # Validate application identifier
        if case_id is None or not str(case_id).strip():

            missing_case_ids += 1

        elif case_id in seen_case_ids:

            duplicate_case_ids += 1

        else:

            seen_case_ids.add(case_id)

        # ----------------------------------------------------
        # 5B. EVENT-LEVEL ATTRIBUTES
        # ----------------------------------------------------

        trace_events = 0

        previous_timestamp = None

        trace_out_of_order = False

        trace_missing_timestamp = False

        for event in element:

            if local_name(event.tag) != "event":
                continue

            trace_events += 1
            total_events += 1

            # Track whether required event attributes exist
            event_has_timestamp = False
            event_has_activity = False

            # ------------------------------------------------
            # Inspect individual event attributes
            # ------------------------------------------------

            for key, attr_type, value in iter_attributes(event):

                event_attributes[key] += 1

                event_attribute_types[key][attr_type] += 1

                # --------------------------------------------
                # Activity name
                # --------------------------------------------

                if key == "concept:name":

                    if (
                        value is not None
                        and str(value).strip()
                    ):

                        event_has_activity = True

                        activities[value] += 1

                # --------------------------------------------
                # Event origin
                # --------------------------------------------

                elif key == "EventOrigin":

                    if value:
                        event_origins[value] += 1

                # --------------------------------------------
                # Event action
                # --------------------------------------------

                elif key == "Action":

                    if value:
                        actions[value] += 1

                # --------------------------------------------
                # Lifecycle transition
                # --------------------------------------------

                elif key == "lifecycle:transition":

                    if value:
                        lifecycle_transitions[value] += 1

                # --------------------------------------------
                # Resource
                # --------------------------------------------

                elif key == "org:resource":

                    if value:
                        resources[value] += 1

                # --------------------------------------------
                # Timestamp
                # --------------------------------------------

                elif key == "time:timestamp":

                    if (
                        value is None
                        or not str(value).strip()
                    ):
                        continue

                    event_has_timestamp = True

                    try:

                        current_timestamp = parse_timestamp(value)

                        # Check event ordering within application
                        if previous_timestamp is not None:

                            if current_timestamp < previous_timestamp:

                                trace_out_of_order = True

                        previous_timestamp = current_timestamp

                        # Find dataset-wide minimum timestamp
                        if (
                            min_timestamp is None
                            or current_timestamp < min_timestamp
                        ):

                            min_timestamp = current_timestamp

                        # Find dataset-wide maximum timestamp
                        if (
                            max_timestamp is None
                            or current_timestamp > max_timestamp
                        ):

                            max_timestamp = current_timestamp

                    except (ValueError, TypeError, OverflowError):

                        invalid_timestamps += 1

            # ------------------------------------------------
            # Validate individual event
            # ------------------------------------------------

            if not event_has_timestamp:

                missing_timestamp_events += 1

                trace_missing_timestamp = True

            if not event_has_activity:

                missing_activity_events += 1

        # ----------------------------------------------------
        # 5C. TRACE-LEVEL QUALITY SUMMARY
        # ----------------------------------------------------

        if trace_missing_timestamp:

            traces_with_missing_timestamps += 1

        if trace_out_of_order:

            out_of_order_traces += 1

        if trace_events == 0:

            empty_traces += 1

        trace_event_counts.append(trace_events)

        # ----------------------------------------------------
        # 5D. MEMORY MANAGEMENT
        # ----------------------------------------------------

        # Clear previously processed XML elements.
        # The script retains only compact analytical counters.

        if root is not None:

            root.clear()

        # ----------------------------------------------------
        # 5E. PROGRESS REPORTING
        # ----------------------------------------------------

        if trace_count % 5000 == 0:

            elapsed = time.perf_counter() - start_time

            print(
                f"Processed {trace_count:,} applications | "
                f"{total_events:,} events | "
                f"Elapsed: {elapsed:.1f} seconds"
            )


# ============================================================
# 6. CALCULATE DATASET SUMMARY
# ============================================================

average_events = (
    total_events / trace_count
    if trace_count else 0
)

minimum_events = min(
    trace_event_counts,
    default=0
)

maximum_events = max(
    trace_event_counts,
    default=0
)

valid_timestamp_events = (
    total_events
    - missing_timestamp_events
    - invalid_timestamps
)

timestamp_coverage = (
    (valid_timestamp_events / total_events) * 100
    if total_events else 0
)

activity_coverage = (
    (
        total_events - missing_activity_events
    ) / total_events * 100
    if total_events else 0
)


# ============================================================
# 7. BUILD PROFILE REPORT
# ============================================================

summary = {

    "dataset": "BPI Challenge 2017",

    "file_path": str(FILE_PATH),

    "file_size_bytes": FILE_SIZE,

    # Application statistics
    "total_traces": trace_count,

    "total_events": total_events,

    "unique_case_ids": len(seen_case_ids),

    "missing_case_ids": missing_case_ids,

    "duplicate_case_ids": duplicate_case_ids,

    "empty_traces": empty_traces,

    # Process complexity
    "average_events_per_trace": round(
        average_events, 2
    ),

    "minimum_events_per_trace": minimum_events,

    "maximum_events_per_trace": maximum_events,

    # Timestamp quality
    "missing_timestamp_events": missing_timestamp_events,

    "traces_with_missing_timestamps": (
        traces_with_missing_timestamps
    ),

    "invalid_timestamps": invalid_timestamps,

    "valid_timestamp_events": valid_timestamp_events,

    "timestamp_coverage_percent": round(
        timestamp_coverage, 4
    ),

    # Activity quality
    "missing_activity_events": missing_activity_events,

    "activity_coverage_percent": round(
        activity_coverage, 4
    ),

    # Chronological ordering
    "out_of_order_traces": out_of_order_traces,

    # Timestamp range
    "minimum_timestamp_utc": (
        min_timestamp.isoformat()
        if min_timestamp else None
    ),

    "maximum_timestamp_utc": (
        max_timestamp.isoformat()
        if max_timestamp else None
    ),

    # Process characteristics
    "unique_activities": len(activities),

    "unique_resources": len(resources),

    # Attribute inventories
    "trace_attributes": dict(trace_attributes),

    "event_attributes": dict(event_attributes),

    # Frequencies
    "activity_frequency": dict(activities),

    "event_origin_frequency": dict(event_origins),

    "action_frequency": dict(actions),

    "lifecycle_frequency": dict(lifecycle_transitions),

    "resource_frequency": dict(resources)

}


# ============================================================
# 8. SAVE JSON PROFILE
# ============================================================

report_path = REPORT_DIR / "data_profile.json"

with report_path.open(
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
# 9. SAVE DATA DICTIONARY
# ============================================================

dictionary_path = REPORT_DIR / "data_dictionary.csv"

with dictionary_path.open(
    "w",
    newline="",
    encoding="utf-8-sig"
) as f:

    writer = csv.writer(f)

    writer.writerow([
        "Level",
        "Attribute",
        "Occurrences",
        "Data Types"
    ])

    # Trace-level attributes
    for key, count in trace_attributes.items():

        writer.writerow([
            "Trace",
            key,
            count,
            json.dumps(
                dict(trace_attribute_types[key]),
                ensure_ascii=False
            )
        ])

    # Event-level attributes
    for key, count in event_attributes.items():

        writer.writerow([
            "Event",
            key,
            count,
            json.dumps(
                dict(event_attribute_types[key]),
                ensure_ascii=False
            )
        ])


# ============================================================
# 10. DISPLAY FINAL DATASET PROFILE
# ============================================================

elapsed_time = time.perf_counter() - start_time

print("\n" + "=" * 70)

print("FULL DATASET PROFILE")

print("=" * 70)

print(f"Total applications: {trace_count:,}")

print(f"Total events: {total_events:,}")

print(f"Unique case IDs: {len(seen_case_ids):,}")

print(f"Missing case IDs: {missing_case_ids:,}")

print(f"Duplicate case IDs: {duplicate_case_ids:,}")

print(f"Empty traces: {empty_traces:,}")

print("\nPROCESS COMPLEXITY")

print(
    f"Average events per application: {average_events:.2f}"
)

print(f"Minimum events: {minimum_events:,}")

print(f"Maximum events: {maximum_events:,}")

print("\nPROCESS ATTRIBUTES")

print(f"Unique activities: {len(activities):,}")

print(f"Unique resources: {len(resources):,}")

print("\nTIMESTAMP RANGE")

print(f"Start: {min_timestamp}")

print(f"End: {max_timestamp}")

print("\nDATA QUALITY CHECKS")

print(
    f"Missing timestamp events: "
    f"{missing_timestamp_events:,}"
)

print(
    f"Traces with missing timestamps: "
    f"{traces_with_missing_timestamps:,}"
)

print(f"Invalid timestamps: {invalid_timestamps:,}")

print(
    f"Valid timestamp coverage: "
    f"{timestamp_coverage:.2f}%"
)

print(
    f"Missing activity events: "
    f"{missing_activity_events:,}"
)

print(
    f"Activity coverage: "
    f"{activity_coverage:.2f}%"
)

print(
    f"Out-of-order traces: "
    f"{out_of_order_traces:,}"
)

print("\nTOP 15 ACTIVITIES")

for name, count in activities.most_common(15):

    print(f"{name}: {count:,}")

print("\nEVENT ORIGIN DISTRIBUTION")

for name, count in event_origins.most_common():

    print(f"{name}: {count:,}")

print("\nLIFECYCLE TRANSITIONS")

for name, count in lifecycle_transitions.most_common():

    print(f"{name}: {count:,}")

print("\nREPORT FILES GENERATED")

print(f"1. {report_path.resolve()}")

print(f"2. {dictionary_path.resolve()}")

print(f"\nTotal execution time: {elapsed_time:.2f} seconds")

print("\n" + "=" * 70)

print("FULL DATASET PROFILING COMPLETED SUCCESSFULLY")

print("=" * 70)
