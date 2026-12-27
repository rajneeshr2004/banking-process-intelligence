
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timezone
import csv
import json
import time


# ============================================================
# 1. CONFIGURATION
# ============================================================

INPUT_FILE = Path("data/processed/events.csv")

OUTPUT_DIR = Path("data/processed")
REPORT_DIR = Path("reports")

OUTPUT_FILE = OUTPUT_DIR / "workflow_task_instances.csv"
SEGMENTS_FILE = OUTPUT_DIR / "workflow_active_segments.csv"
MAPPING_FILE = OUTPUT_DIR / "workflow_event_task_mapping.csv"
SUMMARY_FILE = REPORT_DIR / "workflow_instance_audit.json"

# Temporary outputs prevent incomplete files being published.
TEMP_OUTPUT = OUTPUT_DIR / "workflow_task_instances.tmp"
TEMP_SEGMENTS = OUTPUT_DIR / "workflow_active_segments.tmp"
TEMP_MAPPING = OUTPUT_DIR / "workflow_event_task_mapping.tmp"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)

if not INPUT_FILE.exists():
    raise FileNotFoundError(
        f"Event table not found: {INPUT_FILE.resolve()}"
    )


# ============================================================
# 2. LIFECYCLE DEFINITIONS
# ============================================================

LIFECYCLE_STATES = [
    "schedule",
    "start",
    "suspend",
    "resume",
    "complete",
    "ate_abort",
    "abort",
    "withdraw"
]

# A terminal transition closes the current inferred
# activity instance. The next event for that activity
# in the same application starts a new instance.

TERMINAL_STATES = {
    "complete",
    "ate_abort",
    "abort",
    "withdraw"
}


# ============================================================
# 3. OUTPUT SCHEMAS
# ============================================================

TASK_COLUMNS = [

    "task_instance_id",
    "case_id",
    "activity",
    "task_instance_number",

    "event_count",
    "lifecycle_sequence",

    "first_event_timestamp_utc",
    "schedule_timestamp_utc",
    "first_start_timestamp_utc",
    "terminal_timestamp_utc",

    "terminal_transition",
    "is_closed",

    "schedule_count",
    "start_count",
    "suspend_count",
    "resume_count",
    "complete_count",
    "ate_abort_count",
    "abort_count",
    "withdraw_count",

    "queue_wait_minutes",

    "schedule_to_terminal_elapsed_minutes",
    "start_to_terminal_elapsed_minutes",
    "first_event_to_terminal_elapsed_minutes",

    "recorded_active_minutes",
    "completed_interruption_minutes",
    "suspended_until_terminal_minutes",

    "active_segment_count",

    "unique_resources",
    "resources_json",

    "source_event_id_count",

    "unmatched_start_count",
    "suspend_without_active_count",
    "resume_without_suspend_count",
    "repeated_start_count",
    "repeated_resume_count",
    "repeated_suspend_count",

    "open_active_at_end",
    "open_suspension_at_end"

]


SEGMENT_COLUMNS = [

    "task_instance_id",
    "case_id",
    "activity",
    "task_instance_number",

    "segment_number",

    "resource",

    "start_transition",
    "end_transition",

    "segment_start_timestamp_utc",
    "segment_end_timestamp_utc",

    "recorded_active_minutes"

]


MAPPING_COLUMNS = [

    "source_event_id",

    "case_id",
    "activity",

    "task_instance_id",
    "task_instance_number",

    "event_sequence_position",

    "timestamp_utc",

    "lifecycle_transition",

    "resource"

]


# ============================================================
# 4. HELPER FUNCTIONS
# ============================================================

def parse_timestamp(value):

    """
    Convert XES timestamps into timezone-aware UTC datetimes.
    """

    if not value or not value.strip():
        raise ValueError("Missing event timestamp encountered.")

    try:

        timestamp = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if timestamp.tzinfo is None:

            timestamp = timestamp.replace(
                tzinfo=timezone.utc
            )

        return timestamp.astimezone(timezone.utc)

    except (ValueError, TypeError, OverflowError) as exc:

        raise ValueError(
            f"Invalid timestamp encountered: {value}"
        ) from exc


def format_timestamp(value):

    if value is None:
        return ""

    return value.isoformat()


def duration_minutes(start, end):

    """
    Calculate elapsed minutes between two timestamps.

    Negative intervals are rejected.
    """

    if start is None or end is None:
        return None

    seconds = (end - start).total_seconds()

    if seconds < 0:
        return None

    return round(seconds / 60, 4)


def create_task(case_id, activity, instance_number, timestamp):

    """
    Create a new inferred task instance.

    IMPORTANT:
    This identifier is generated internally.
    EventID is NOT used to group lifecycle events.
    """

    task_id = (
        f"{case_id}::{activity}::{instance_number:04d}"
    )

    return {

        "task_instance_id": task_id,

        "case_id": case_id,
        "activity": activity,

        "task_instance_number": instance_number,

        "first_event_timestamp": timestamp,
        "last_event_timestamp": timestamp,

        "schedule_timestamp": None,
        "first_start_timestamp": None,

        "terminal_timestamp": None,
        "terminal_transition": "",

        "event_count": 0,
        "source_event_id_count": 0,

        "transitions": [],
        "transition_counts": Counter(),

        "resources": set(),

        "active_start": None,
        "active_resource": "",
        "active_start_transition": "",

        "suspended_since": None,

        "recorded_active_seconds": 0,
        "completed_interruption_seconds": 0,
        "suspended_until_terminal_seconds": 0,

        "active_segment_count": 0,

        "unmatched_start_count": 0,
        "suspend_without_active_count": 0,
        "resume_without_suspend_count": 0,

        "repeated_start_count": 0,
        "repeated_resume_count": 0,
        "repeated_suspend_count": 0

    }


# ============================================================
# 5. MAIN EXECUTION
# ============================================================

print("=" * 75)
print("BPI CHALLENGE 2017 - CORRECTED WORKFLOW RECONSTRUCTION")
print("=" * 75)

print("\nMethod:")
print("1. Group events by Application ID + Activity.")
print("2. Order events chronologically.")
print("3. Close an instance at complete / ate_abort / abort / withdraw.")
print("4. Assign a new inferred ID to the next instance.")

print("\nReading workflow events...\n")

start_time = time.perf_counter()


# ============================================================
# 6. INITIALISE AUDIT COUNTERS
# ============================================================

workflow_event_rows = 0

missing_event_ids = 0
missing_lifecycle_values = 0
invalid_timestamp_count = 0

out_of_order_events = 0

unrecognised_lifecycle_counts = Counter()

lifecycle_event_counts = Counter()

task_counts_by_activity = Counter()
task_sequences = Counter()

terminal_instance_counts = Counter()

closed_instances = 0
unclosed_instances = 0

unclosed_task_event_rows = 0

tasks_with_missing_schedule = 0
tasks_without_start = 0

tasks_with_open_active_segment = 0
tasks_with_open_suspension = 0

tasks_with_multiple_schedules = 0
tasks_with_multiple_starts = 0
tasks_with_multiple_suspends = 0
tasks_with_multiple_resumes = 0

negative_duration_intervals = 0

active_segments_written = 0

# One current inferred instance per application/activity.
current_instances = {}

# Inferred instance sequence for every application/activity.
instance_numbers = Counter()

# Track case-level timestamp order.
last_timestamp_by_case = {}

# Track generated task IDs and output summaries.
execution_time_by_activity = defaultdict(float)
resources_involved = set()


# ============================================================
# 7. HELPER: CLOSE ACTIVE WORK SEGMENT
# ============================================================

def close_active_segment(
    task,
    end_timestamp,
    end_transition,
    segment_writer
):
    """
    Close an active interval.

    start/resume opens a segment.
    suspend/complete/ate_abort/withdraw closes it.

    The duration is a recorded lifecycle interval,
    not guaranteed productive keyboard/work time.
    """

    global negative_duration_intervals
    global active_segments_written

    active_start = task["active_start"]

    if active_start is None:
        return

    active_resource = task["active_resource"]

    active_seconds = (
        end_timestamp - active_start
    ).total_seconds()

    if active_seconds < 0:

        negative_duration_intervals += 1

        task["active_start"] = None
        task["active_resource"] = ""
        task["active_start_transition"] = ""

        return

    active_minutes = round(
        active_seconds / 60,
        4
    )

    segment_number = (
        task["active_segment_count"] + 1
    )

    segment_writer.writerow({

        "task_instance_id": task["task_instance_id"],

        "case_id": task["case_id"],

        "activity": task["activity"],

        "task_instance_number": task["task_instance_number"],

        "segment_number": segment_number,

        "resource": active_resource,

        "start_transition": task["active_start_transition"],

        "end_transition": end_transition,

        "segment_start_timestamp_utc": format_timestamp(
            active_start
        ),

        "segment_end_timestamp_utc": format_timestamp(
            end_timestamp
        ),

        "recorded_active_minutes": active_minutes

    })

    task["recorded_active_seconds"] += active_seconds

    task["active_segment_count"] += 1

    active_segments_written += 1

    task["active_start"] = None
    task["active_resource"] = ""
    task["active_start_transition"] = ""


# ============================================================
# 8. HELPER: WRITE COMPLETED / UNCLOSED TASK INSTANCE
# ============================================================

def write_task_instance(
    task,
    task_writer,
    is_closed
):
    """
    Write one reconstructed activity instance.

    Unclosed instances are retained and explicitly flagged.
    """

    global closed_instances
    global unclosed_instances
    global unclosed_task_event_rows

    global tasks_with_missing_schedule
    global tasks_without_start

    global tasks_with_open_active_segment
    global tasks_with_open_suspension

    global tasks_with_multiple_schedules
    global tasks_with_multiple_starts
    global tasks_with_multiple_suspends
    global tasks_with_multiple_resumes

    first_event = task["first_event_timestamp"]
    schedule = task["schedule_timestamp"]
    first_start = task["first_start_timestamp"]
    terminal = task["terminal_timestamp"]

    counts = task["transition_counts"]

    # --------------------------------------------------------
    # Duration calculations
    # --------------------------------------------------------

    queue_wait = duration_minutes(
        schedule,
        first_start
    )

    schedule_to_terminal = duration_minutes(
        schedule,
        terminal
    )

    start_to_terminal = duration_minutes(
        first_start,
        terminal
    )

    first_event_to_terminal = duration_minutes(
        first_event,
        terminal
    )

    recorded_active_minutes = round(
        task["recorded_active_seconds"] / 60,
        4
    )

    completed_interruption_minutes = round(
        task["completed_interruption_seconds"] / 60,
        4
    )

    suspended_until_terminal_minutes = round(
        task["suspended_until_terminal_seconds"] / 60,
        4
    )

    # --------------------------------------------------------
    # Quality flags
    # --------------------------------------------------------

    if schedule is None:
        tasks_with_missing_schedule += 1

    if first_start is None:
        tasks_without_start += 1

    if task["active_start"] is not None:
        tasks_with_open_active_segment += 1

    if task["suspended_since"] is not None:
        tasks_with_open_suspension += 1

    if counts["schedule"] > 1:
        tasks_with_multiple_schedules += 1

    if counts["start"] > 1:
        tasks_with_multiple_starts += 1

    if counts["suspend"] > 1:
        tasks_with_multiple_suspends += 1

    if counts["resume"] > 1:
        tasks_with_multiple_resumes += 1

    # --------------------------------------------------------
    # Lifecycle sequence
    # --------------------------------------------------------

    lifecycle_sequence = " > ".join(
        task["transitions"]
    )

    task_sequences[lifecycle_sequence] += 1

    task_counts_by_activity[task["activity"]] += 1

    # --------------------------------------------------------
    # Task output
    # --------------------------------------------------------

    output_row = {

        "task_instance_id": task["task_instance_id"],

        "case_id": task["case_id"],

        "activity": task["activity"],

        "task_instance_number": task["task_instance_number"],

        "event_count": task["event_count"],

        "lifecycle_sequence": lifecycle_sequence,

        "first_event_timestamp_utc": format_timestamp(
            first_event
        ),

        "schedule_timestamp_utc": format_timestamp(
            schedule
        ),

        "first_start_timestamp_utc": format_timestamp(
            first_start
        ),

        "terminal_timestamp_utc": format_timestamp(
            terminal
        ),

        "terminal_transition": task["terminal_transition"],

        "is_closed": is_closed,

        "schedule_count": counts["schedule"],

        "start_count": counts["start"],

        "suspend_count": counts["suspend"],

        "resume_count": counts["resume"],

        "complete_count": counts["complete"],

        "ate_abort_count": counts["ate_abort"],

        "abort_count": counts["abort"],

        "withdraw_count": counts["withdraw"],

        "queue_wait_minutes": (
            queue_wait if queue_wait is not None else ""
        ),

        "schedule_to_terminal_elapsed_minutes": (
            schedule_to_terminal
            if schedule_to_terminal is not None else ""
        ),

        "start_to_terminal_elapsed_minutes": (
            start_to_terminal
            if start_to_terminal is not None else ""
        ),

        "first_event_to_terminal_elapsed_minutes": (
            first_event_to_terminal
            if first_event_to_terminal is not None else ""
        ),

        "recorded_active_minutes": recorded_active_minutes,

        "completed_interruption_minutes": (
            completed_interruption_minutes
        ),

        "suspended_until_terminal_minutes": (
            suspended_until_terminal_minutes
        ),

        "active_segment_count": task["active_segment_count"],

        "unique_resources": len(task["resources"]),

        "resources_json": json.dumps(
            sorted(task["resources"]),
            ensure_ascii=False
        ),

        "source_event_id_count": task["source_event_id_count"],

        "unmatched_start_count": task["unmatched_start_count"],

        "suspend_without_active_count": (
            task["suspend_without_active_count"]
        ),

        "resume_without_suspend_count": (
            task["resume_without_suspend_count"]
        ),

        "repeated_start_count": task["repeated_start_count"],

        "repeated_resume_count": task["repeated_resume_count"],

        "repeated_suspend_count": task["repeated_suspend_count"],

        "open_active_at_end": (
            task["active_start"] is not None
        ),

        "open_suspension_at_end": (
            task["suspended_since"] is not None
        )

    }

    task_writer.writerow(output_row)

    if is_closed:

        closed_instances += 1

        terminal_instance_counts[
            task["terminal_transition"]
        ] += 1

    else:

        unclosed_instances += 1

        unclosed_task_event_rows += task["event_count"]


# ============================================================
# 9. CREATE OUTPUT FILES AND PROCESS EVENTS
# ============================================================

try:

    with INPUT_FILE.open(
        "r",
        newline="",
        encoding="utf-8"
    ) as input_file:

        with TEMP_OUTPUT.open(
            "w",
            newline="",
            encoding="utf-8-sig"
        ) as task_file:

            with TEMP_SEGMENTS.open(
                "w",
                newline="",
                encoding="utf-8-sig"
            ) as segment_file:

                with TEMP_MAPPING.open(
                    "w",
                    newline="",
                    encoding="utf-8-sig"
                ) as mapping_file:

                    reader = csv.DictReader(input_file)

                    if reader.fieldnames is None:

                        raise ValueError(
                            "Event table has no header."
                        )

                    required_columns = {

                        "case_id",
                        "activity",
                        "timestamp_utc",
                        "event_origin",
                        "event_id",
                        "lifecycle_transition",
                        "resource"

                    }

                    missing_columns = (
                        required_columns
                        - set(reader.fieldnames)
                    )

                    if missing_columns:

                        raise ValueError(
                            f"Missing required columns: "
                            f"{sorted(missing_columns)}"
                        )

                    task_writer = csv.DictWriter(
                        task_file,
                        fieldnames=TASK_COLUMNS
                    )

                    segment_writer = csv.DictWriter(
                        segment_file,
                        fieldnames=SEGMENT_COLUMNS
                    )

                    mapping_writer = csv.DictWriter(
                        mapping_file,
                        fieldnames=MAPPING_COLUMNS
                    )

                    task_writer.writeheader()
                    segment_writer.writeheader()
                    mapping_writer.writeheader()

                    # ========================================
                    # 9A. STREAM EVENT RECORDS
                    # ========================================

                    for row_number, row in enumerate(
                        reader,
                        start=1
                    ):

                        if row["event_origin"] != "Workflow":
                            continue

                        workflow_event_rows += 1

                        case_id = row["case_id"].strip()

                        activity = row["activity"].strip()

                        event_id = row["event_id"].strip()

                        lifecycle = (
                            row["lifecycle_transition"]
                            .strip()
                            .lower()
                        )

                        resource = row["resource"].strip()

                        # ------------------------------------
                        # Validate identifiers
                        # ------------------------------------

                        if not case_id or not activity:

                            raise ValueError(
                                f"Missing case/activity at row "
                                f"{row_number}"
                            )

                        if not event_id:
                            missing_event_ids += 1

                        if not lifecycle:
                            missing_lifecycle_values += 1

                        if lifecycle:
                            lifecycle_event_counts[lifecycle] += 1

                        if lifecycle and lifecycle not in LIFECYCLE_STATES:

                            unrecognised_lifecycle_counts[
                                lifecycle
                            ] += 1

                        # ------------------------------------
                        # Parse and validate timestamp
                        # ------------------------------------

                        try:

                            timestamp = parse_timestamp(
                                row["timestamp_utc"]
                            )

                        except ValueError:

                            invalid_timestamp_count += 1
                            raise

                        # ------------------------------------
                        # Chronological order validation
                        # ------------------------------------

                        previous_case_timestamp = (
                            last_timestamp_by_case.get(case_id)
                        )

                        if (
                            previous_case_timestamp is not None
                            and timestamp < previous_case_timestamp
                        ):

                            out_of_order_events += 1

                            raise ValueError(
                                "Events are not chronologically "
                                f"ordered for {case_id}. "
                                "Rebuild/sort the event table first."
                            )

                        last_timestamp_by_case[case_id] = timestamp

                        # ------------------------------------
                        # Find current activity instance
                        # ------------------------------------

                        key = (case_id, activity)

                        if key not in current_instances:

                            instance_numbers[key] += 1

                            current_instances[key] = create_task(

                                case_id,

                                activity,

                                instance_numbers[key],

                                timestamp

                            )

                        task = current_instances[key]

                        # ------------------------------------
                        # Store event-level information
                        # ------------------------------------

                        task["event_count"] += 1

                        task["source_event_id_count"] += (
                            1 if event_id else 0
                        )

                        task["last_event_timestamp"] = timestamp

                        if resource:

                            task["resources"].add(resource)

                            resources_involved.add(resource)

                        task["transitions"].append(lifecycle)

                        if lifecycle:

                            task["transition_counts"][
                                lifecycle
                            ] += 1

                        # ------------------------------------
                        # Create event-to-task mapping
                        # ------------------------------------

                        mapping_writer.writerow({

                            "source_event_id": event_id,

                            "case_id": case_id,

                            "activity": activity,

                            "task_instance_id": task[
                                "task_instance_id"
                            ],

                            "task_instance_number": task[
                                "task_instance_number"
                            ],

                            "event_sequence_position": task[
                                "event_count"
                            ],

                            "timestamp_utc": format_timestamp(
                                timestamp
                            ),

                            "lifecycle_transition": lifecycle,

                            "resource": resource

                        })

                        # ====================================
                        # 9B. PROCESS LIFECYCLE TRANSITIONS
                        # ====================================

                        # SCHEDULE
                        # ------------------------------------

                        if lifecycle == "schedule":

                            if task["schedule_timestamp"] is None:

                                task["schedule_timestamp"] = timestamp

                        # START
                        # ------------------------------------

                        elif lifecycle == "start":

                            if task["first_start_timestamp"] is None:

                                task["first_start_timestamp"] = timestamp

                            # A start while suspended is unusual.
                            # Close the preceding suspension interval
                            # separately and record the anomaly.

                            if task["suspended_since"] is not None:

                                pause_seconds = (
                                    timestamp - task["suspended_since"]
                                ).total_seconds()

                                if pause_seconds >= 0:

                                    task[
                                        "completed_interruption_seconds"
                                    ] += pause_seconds

                                task["suspended_since"] = None

                                task["unmatched_start_count"] += 1

                            if task["active_start"] is None:

                                task["active_start"] = timestamp

                                task["active_resource"] = resource

                                task["active_start_transition"] = "start"

                            else:

                                task["repeated_start_count"] += 1

                        # RESUME
                        # ------------------------------------

                        elif lifecycle == "resume":

                            if task["suspended_since"] is not None:

                                pause_seconds = (
                                    timestamp - task["suspended_since"]
                                ).total_seconds()

                                if pause_seconds >= 0:

                                    task[
                                        "completed_interruption_seconds"
                                    ] += pause_seconds

                                task["suspended_since"] = None

                            else:

                                task[
                                    "resume_without_suspend_count"
                                ] += 1

                            if task["active_start"] is None:

                                task["active_start"] = timestamp

                                task["active_resource"] = resource

                                task["active_start_transition"] = "resume"

                            else:

                                task["repeated_resume_count"] += 1

                        # SUSPEND
                        # ------------------------------------

                        elif lifecycle == "suspend":

                            if task["active_start"] is not None:

                                close_active_segment(

                                    task,

                                    timestamp,

                                    "suspend",

                                    segment_writer

                                )

                            else:

                                task[
                                    "suspend_without_active_count"
                                ] += 1

                            if task["suspended_since"] is None:

                                task["suspended_since"] = timestamp

                            else:

                                task["repeated_suspend_count"] += 1

                        # TERMINAL EVENTS
                        # ------------------------------------

                        if lifecycle in TERMINAL_STATES:

                            # Close a recorded active segment.
                            if task["active_start"] is not None:

                                close_active_segment(

                                    task,

                                    timestamp,

                                    lifecycle,

                                    segment_writer

                                )

                            # A task may terminate while suspended.
                            # Keep this separate from completed
                            # suspend-to-resume interruptions.

                            if task["suspended_since"] is not None:

                                suspended_seconds = (
                                    timestamp
                                    - task["suspended_since"]
                                ).total_seconds()

                                if suspended_seconds >= 0:

                                    task[
                                        "suspended_until_terminal_seconds"
                                    ] += suspended_seconds

                                task["suspended_since"] = None

                            task["terminal_timestamp"] = timestamp

                            task["terminal_transition"] = lifecycle

                            # Write the completed inferred task.
                            write_task_instance(

                                task,

                                task_writer,

                                is_closed=True

                            )

                            # Next event of this application/activity
                            # begins a new inferred instance.

                            del current_instances[key]

                        # ------------------------------------
                        # Progress reporting
                        # ------------------------------------

                        if workflow_event_rows % 200000 == 0:

                            elapsed = (
                                time.perf_counter() - start_time
                            )

                            print(

                                f"Workflow events processed: "
                                f"{workflow_event_rows:,} | "

                                f"Closed tasks: "
                                f"{closed_instances:,} | "

                                f"Currently open tasks: "
                                f"{len(current_instances):,} | "

                                f"Elapsed: {elapsed:.1f} seconds"

                            )

                    # ========================================
                    # 9C. PRESERVE UNCLOSED TASKS
                    # ========================================

                    # These tasks have no recorded terminal
                    # transition within the observation window.
                    # Do not discard or artificially complete them.

                    print(
                        "\nFinalising remaining unclosed tasks..."
                    )

                    for task in current_instances.values():

                        write_task_instance(

                            task,

                            task_writer,

                            is_closed=False

                        )

    # ========================================================
    # 10. VALIDATE WORKFLOW EVENT COUNTS
    # ========================================================

    print("\n" + "=" * 75)

    print("WORKFLOW RECONSTRUCTION VALIDATION")

    print("=" * 75)

    print(
        f"Workflow event rows processed: "
        f"{workflow_event_rows:,}"
    )

    print(
        f"Task instances reconstructed: "
        f"{closed_instances + unclosed_instances:,}"
    )

    print(f"Closed task instances: {closed_instances:,}")

    print(f"Unclosed task instances: {unclosed_instances:,}")

    print(f"Missing EventIDs: {missing_event_ids:,}")

    print(
        f"Missing lifecycle values: "
        f"{missing_lifecycle_values:,}"
    )

    print(
        f"Invalid timestamps: "
        f"{invalid_timestamp_count:,}"
    )

    print(
        f"Out-of-order events: "
        f"{out_of_order_events:,}"
    )

    # Check against previously validated process audit.
    previous_audit_file = (
        REPORT_DIR / "process_semantics_audit.json"
    )

    if previous_audit_file.exists():

        with previous_audit_file.open(
            "r",
            encoding="utf-8"
        ) as f:

            previous_audit = json.load(f)

        expected_lifecycle = previous_audit.get(
            "workflow_lifecycle_event_counts",
            {}
        )

        if expected_lifecycle:

            expected_total = sum(
                expected_lifecycle.values()
            )

            if workflow_event_rows != expected_total:

                raise ValueError(
                    "Workflow event count differs from "
                    "the previously validated process audit."
                )

    if missing_event_ids:
        raise ValueError("Missing source EventIDs detected.")

    if missing_lifecycle_values:
        raise ValueError("Missing lifecycle values detected.")

    if unrecognised_lifecycle_counts:
        raise ValueError(
            "Unrecognised lifecycle transitions detected: "
            f"{dict(unrecognised_lifecycle_counts)}"
        )

    # ========================================================
    # 11. BUILD FINAL AUDIT JSON
    # ========================================================

    total_task_instances = (
        closed_instances + unclosed_instances
    )

    summary = {

        "dataset": "BPI Challenge 2017",

        "reconstruction_method": (
            "Application ID + Activity + chronological "
            "lifecycle grouping until terminal transition"
        ),

        "task_instance_id_is_inferred": True,

        "source_event_id_used_for_grouping": False,

        "workflow_event_rows": workflow_event_rows,

        "unique_workflow_task_instances": total_task_instances,

        "closed_task_instances": closed_instances,

        "unclosed_task_instances": unclosed_instances,

        "unclosed_task_event_rows": unclosed_task_event_rows,

        "terminal_instance_counts": dict(
            terminal_instance_counts
        ),

        "lifecycle_event_counts": dict(
            lifecycle_event_counts
        ),

        "task_instances_by_activity": dict(
            task_counts_by_activity
        ),

        "task_lifecycle_sequence_distribution": {

            sequence: count

            for sequence, count in (
                task_sequences.most_common(30)
            )

        },

        "data_quality": {

            "missing_event_ids": missing_event_ids,

            "missing_lifecycle_values": (
                missing_lifecycle_values
            ),

            "invalid_timestamps": invalid_timestamp_count,

            "out_of_order_events": out_of_order_events,

            "unrecognised_lifecycle_transitions": dict(
                unrecognised_lifecycle_counts
            ),

            "negative_duration_intervals": (
                negative_duration_intervals
            )

        },

        "task_instance_checks": {

            "tasks_missing_schedule": (
                tasks_with_missing_schedule
            ),

            "tasks_without_start": tasks_without_start,

            "tasks_with_open_active_segment": (
                tasks_with_open_active_segment
            ),

            "tasks_with_open_suspension": (
                tasks_with_open_suspension
            ),

            "tasks_with_multiple_schedules": (
                tasks_with_multiple_schedules
            ),

            "tasks_with_multiple_starts": (
                tasks_with_multiple_starts
            ),

            "tasks_with_multiple_suspends": (
                tasks_with_multiple_suspends
            ),

            "tasks_with_multiple_resumes": (
                tasks_with_multiple_resumes
            )

        },

        "task_durations_are_recorded_lifecycle_intervals": True,

        "productive_work_time_is_not_directly_observed": True,

        "unique_resources": len(resources_involved),

        "active_segments_written": active_segments_written

    }


    # ========================================================
    # 12. SAVE SUMMARY REPORT
    # ========================================================

    SUMMARY_TEMP = REPORT_DIR / "workflow_instance_audit.tmp"

    with SUMMARY_TEMP.open(
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            summary,
            f,
            indent=4,
            ensure_ascii=False
        )

    # ========================================================
    # 13. PUBLISH COMPLETED OUTPUTS
    # ========================================================

    TEMP_OUTPUT.replace(OUTPUT_FILE)

    TEMP_SEGMENTS.replace(SEGMENTS_FILE)

    TEMP_MAPPING.replace(MAPPING_FILE)

    SUMMARY_TEMP.replace(SUMMARY_FILE)


    # ========================================================
    # 14. DISPLAY FINAL RESULTS
    # ========================================================

    elapsed = time.perf_counter() - start_time

    print("\n" + "=" * 75)

    print("CORRECTED WORKFLOW RECONSTRUCTION RESULTS")

    print("=" * 75)

    print(f"Workflow event rows: {workflow_event_rows:,}")

    print(f"Unique inferred task instances: {total_task_instances:,}")

    print(f"Closed task instances: {closed_instances:,}")

    print(f"Unclosed task instances: {unclosed_instances:,}")

    print("\nTASK INSTANCES BY ACTIVITY")

    for activity, count in task_counts_by_activity.most_common():

        print(f"{activity}: {count:,}")

    print("\nTERMINAL TRANSITIONS")

    for transition, count in terminal_instance_counts.items():

        print(f"{transition}: {count:,}")

    print("\nTOP 15 LIFECYCLE SEQUENCES")

    for sequence, count in task_sequences.most_common(15):

        print(f"{sequence}: {count:,}")

    print("\nTASK QUALITY CHECKS")

    print(
        "Tasks missing schedule:",
        tasks_with_missing_schedule
    )

    print(
        "Tasks without start:",
        tasks_without_start
    )

    print(
        "Tasks with multiple suspends:",
        tasks_with_multiple_suspends
    )

    print(
        "Tasks with multiple resumes:",
        tasks_with_multiple_resumes
    )

    print(
        "Tasks with open active segments:",
        tasks_with_open_active_segment
    )

    print(
        "Tasks with open suspensions:",
        tasks_with_open_suspension
    )

    print("\nACTIVE SEGMENTS")

    print(f"Total segments: {active_segments_written:,}")

    print("\nDATA QUALITY")

    print(f"Missing EventIDs: {missing_event_ids:,}")

    print(f"Missing lifecycle values: {missing_lifecycle_values:,}")

    print(f"Invalid timestamps: {invalid_timestamp_count:,}")

    print(f"Out-of-order events: {out_of_order_events:,}")

    print("\nGENERATED FILES")

    print(f"1. {OUTPUT_FILE.resolve()}")

    print(f"2. {SEGMENTS_FILE.resolve()}")

    print(f"3. {MAPPING_FILE.resolve()}")

    print(f"4. {SUMMARY_FILE.resolve()}")

    print(f"\nExecution time: {elapsed:.2f} seconds")

    print("\nCORRECTED WORKFLOW RECONSTRUCTION COMPLETED.")

    print("=" * 75)


except Exception:

    print(
        "\nWORKFLOW RECONSTRUCTION FAILED. "
        "Temporary files have not been published as final outputs."
    )

    raise
