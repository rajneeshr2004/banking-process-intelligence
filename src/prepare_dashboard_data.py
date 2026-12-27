"""Build public, aggregate-only reporting tables from the preserved analytical baseline."""
from pathlib import Path
from datetime import datetime, timezone
import json
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "dashboard_ready"
REPORT = ROOT / "reports"
META = {}

def write(name, frame, source, definition):
    frame.to_csv(OUT / (name + ".csv"), index=False, encoding="utf-8")
    META[name + ".csv"] = {"source": source, "transformation": definition,
        "rows": len(frame), "metric_definition": definition}

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    a = pd.read_csv(ROOT / "data/processed/applications.csv")
    o = pd.read_csv(REPORT / "application_outcomes.csv")
    assert a.case_id.is_unique and o.case_id.is_unique
    a = a.merge(o[["case_id", "outcome_label"]], on="case_id", validate="one_to_one")
    assert len(a) == 31509
    a["creation_month"] = pd.to_datetime(a.first_event_timestamp_utc, utc=True, format="ISO8601").dt.strftime("%Y-%m")
    # Verify the first event is the creation marker before using its month.
    ev = pd.read_csv(ROOT / "data/processed/events.csv",
        usecols=["case_id","activity","timestamp_utc","event_origin"])
    creation = ev[ev.activity.eq("A_Create Application")].groupby("case_id").timestamp_utc
    assert creation.size().eq(1).all() and creation.ngroups == len(a)
    creation_month = pd.to_datetime(creation.first(), utc=True, format="ISO8601").dt.strftime("%Y-%m")
    assert a.set_index("case_id").creation_month.sort_index().equals(creation_month.sort_index().rename("creation_month"))
    cube = a.groupby(["application_type","loan_goal","outcome_label","creation_month"], dropna=False).agg(
        applications=("case_id","size"), requested_amount_median=("requested_amount","median")).reset_index()
    write("application_outcome_cube", cube, "applications.csv; application_outcomes.csv; events.csv",
        "Distinct applications by type, goal, outcome and UTC creation month. Amount median is within each cell and is not additive.")
    for col, name in [("application_type","outcomes_by_application_type"),("loan_goal","outcomes_by_loan_goal")]:
        f = a.groupby([col,"outcome_label"], dropna=False).size().rename("applications").reset_index()
        write(name, f, "applications.csv; application_outcomes.csv", "Distinct applications grouped by " + col + " and outcome.")
    write("application_volume_by_month", a.groupby("creation_month").size().rename("applications").reset_index(),
        "events.csv; applications.csv", "Applications by UTC A_Create Application month.")
    tasks = pd.read_csv(ROOT / "data/processed/workflow_task_instances.csv",
        usecols=["task_instance_id","activity","is_closed","queue_wait_minutes",
                 "schedule_to_terminal_elapsed_minutes","recorded_active_minutes"])
    assert tasks.task_instance_id.is_unique
    closed = tasks[tasks.is_closed.eq(True)]
    started = closed[closed.queue_wait_minutes.notna()]
    overall = pd.DataFrame([{"median_queue_wait_minutes":started.queue_wait_minutes.median(),
        "median_recorded_active_minutes":started.recorded_active_minutes.median(),
        "median_task_elapsed_minutes":started.schedule_to_terminal_elapsed_minutes.median(),
        "closed_started_tasks":len(started)}])
    write("workflow_overall_medians", overall, "workflow_task_instances.csv",
        "Medians across closed tasks with a recorded start; minutes. Not averages of activity medians.")
    dur = pd.read_csv(REPORT / "workflow_duration_by_activity.csv")
    write("workflow_duration_by_activity", dur, "workflow_duration_by_activity.csv",
        "Preserved activity-level task counts and duration statistics in minutes; cohort is encoded in each column name.")
    for src, dest in [("workflow_transition_overall","workflow_transition_overall"),
                      ("workflow_transition_by_activity","workflow_transition_by_activity"),
                      ("contact_followup_repeat_summary","contact_followup_summary")]:
        write(dest, pd.read_csv(REPORT / (src+".csv")), src+".csv", "Preserved source report, at its original grain.")
    models = [("original","adjusted_contact_outcome_model_results"),
              ("strict","adjusted_contact_outcome_completed_task_sensitivity"),
              ("one_second","adjusted_contact_outcome_1sec_tolerance")]
    results = []
    for label, src in models:
        f = pd.read_csv(REPORT / (src+".csv"))
        f = f[f.predictor.eq("repeat_task_2plus")].copy()
        assert len(f) == 4
        f.insert(0,"definition",label)
        results.append(f)
    write("regression_primary_results", results[0], models[0][1]+".csv",
        "Adjusted odds ratios for two or more versus one inferred task; positive outcome is the reference.")
    write("regression_robustness_comparison", pd.concat(results, ignore_index=True),
        "; ".join(s+".csv" for _,s in models), "Repeat-task coefficient under original, strict and one-second definitions.")
    # Stable sort retains source row order for timestamp ties. Collapse adjacent identical
    # activities for the variant view; preserve raw adjacent origin changes for handoffs.
    ev["_order"] = range(len(ev))
    ev["timestamp_utc"] = pd.to_datetime(ev.timestamp_utc, utc=True, format="ISO8601")
    ev = ev.sort_values(["case_id","timestamp_utc","_order"], kind="stable")
    app = ev[ev.event_origin.eq("Application")]
    variants = app.groupby("case_id", sort=False).activity.agg(lambda s: " > ".join(s))
    vf = variants.value_counts().rename_axis("application_event_sequence").reset_index(name="applications")
    write("process_variant_summary", vf.head(20), "events.csv",
        "Top 20 Application-origin activity sequences per case, in timestamp order; ties retain source order. Counts are applications.")
    ev["next_activity"] = ev.groupby("case_id", sort=False).activity.shift(-1)
    ev["next_origin"] = ev.groupby("case_id", sort=False).event_origin.shift(-1)
    edges = ev[ev.next_activity.notna() & ev.activity.ne(ev.next_activity)].groupby(
        ["event_origin","activity","next_origin","next_activity"], dropna=False).size().rename("transitions").reset_index()
    edges = edges.sort_values("transitions", ascending=False)
    write("process_activity_edges", edges, "events.csv",
        "Adjacent distinct activities in timestamp order within a case; event counts, with origin retained. Timestamp ties retain source order.")
    dictionary = pd.DataFrame([
        {"table": n, "grain_or_definition": m["metric_definition"], "source":m["source"]}
        for n,m in META.items()])
    write("data_dictionary_dashboard", dictionary, "generated table metadata", "Table-level reporting definitions and source lineage.")
    profile = json.loads((REPORT/"data_profile.json").read_text(encoding="utf-8-sig"))
    audit = json.loads((REPORT/"workflow_instance_audit.json").read_text(encoding="utf-8-sig"))
    checks = {"applications":len(a)==profile["total_traces"], "events":len(ev)==profile["total_events"],
        "tasks":len(tasks)==audit["unique_workflow_task_instances"],
        "closed":len(closed)==audit["closed_task_instances"],
        "unclosed":len(tasks)-len(closed)==audit["unclosed_task_instances"]}
    assert all(checks.values()), checks
    (OUT/"metadata.json").write_text(json.dumps({"prepared_utc":datetime.now(timezone.utc).isoformat(),
        "tables":META, "validation":checks}, indent=2), encoding="utf-8")
    print(json.dumps(checks))

if __name__ == "__main__":
    main()
