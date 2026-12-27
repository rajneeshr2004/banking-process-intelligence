
from pathlib import Path
import xml.etree.ElementTree as ET
import json

# --------------------------------------------------
# Configuration
# --------------------------------------------------

FILE_PATH = Path("data/raw/bpi_challenge_2017.xes")
MAX_TRACES = 5
MAX_EVENTS_PER_TRACE = 3

if not FILE_PATH.exists():
    raise FileNotFoundError(f"Dataset not found: {FILE_PATH.resolve()}")

print("=" * 65)
print("BPI CHALLENGE 2017 - STREAMING XES INSPECTION")
print("=" * 65)

print(f"File: {FILE_PATH.resolve()}")
print(f"Size: {FILE_PATH.stat().st_size / (1024**2):.2f} MiB")

# --------------------------------------------------
# Helper: identify XML tag without namespace
# --------------------------------------------------

def local_name(tag):
    return tag.rsplit("}", 1)[-1]


# --------------------------------------------------
# Helper: extract event/trace attributes
# --------------------------------------------------

def extract_attributes(element):
    attributes = []

    for child in element:
        if local_name(child.tag) == "event":
            continue

        item = {
            "type": local_name(child.tag),
            "key": child.attrib.get("key"),
            "value": child.attrib.get("value")
        }

        # Record nested attribute structure if present
        if len(child):
            item["nested_children"] = [
                {
                    "type": local_name(nested.tag),
                    "key": nested.attrib.get("key"),
                    "value": nested.attrib.get("value")
                }
                for nested in child
            ]

        attributes.append(item)

    return attributes


# --------------------------------------------------
# Streaming XML inspection
# --------------------------------------------------

trace_count = 0
root = None

with FILE_PATH.open("rb") as file:

    for event_type, element in ET.iterparse(
        file,
        events=("start", "end")
    ):

        if event_type == "start" and root is None:
            root = element

        if event_type == "end" and local_name(element.tag) == "trace":

            trace_count += 1

            trace_attributes = extract_attributes(element)

            event_count = sum(
                1 for child in element
                if local_name(child.tag) == "event"
            )

            print("\n" + "-" * 65)
            print(f"TRACE {trace_count}")
            print("-" * 65)

            print("Trace attributes:")
            print(json.dumps(
                trace_attributes,
                indent=2,
                ensure_ascii=False
            ))

            print(f"\nTotal events in trace: {event_count}")

            print("\nFirst few events:")

            displayed = 0

            for child in element:

                if local_name(child.tag) != "event":
                    continue

                print(f"\nEvent {displayed + 1}:")

                print(json.dumps(
                    extract_attributes(child),
                    indent=2,
                    ensure_ascii=False
                ))

                displayed += 1

                if displayed >= MAX_EVENTS_PER_TRACE:
                    break

            # Free completed trace from the XML tree
            if root is not None:
                root.clear()

            if trace_count >= MAX_TRACES:
                break

print("\n" + "=" * 65)
print(f"INSPECTION COMPLETED: {trace_count} traces inspected.")
print("=" * 65)
