"""Validate aggregate release data and, when present, reconcile local source reports."""
from pathlib import Path
import csv, json, math
ROOT=Path(__file__).resolve().parents[1]
D=ROOT/"data/dashboard_ready"
R=ROOT/"reports"

def rows(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def main():
    checks={}
    def check(name, condition):
        checks[name]=bool(condition)
        if not condition: print("FAIL",name)
    meta=json.loads((D/"metadata.json").read_text(encoding="utf-8-sig"))
    for name,info in meta["tables"].items():
        data=rows(D/name)
        check("readable and row count: "+name,len(data)==info["rows"])
    cube=rows(D/"application_outcome_cube.csv")
    totals={}
    keys=set()
    for r in cube:
        key=tuple(r[k] for k in ("application_type","loan_goal","outcome_label","creation_month"))
        check_key=key not in keys
        keys.add(key)
        if not check_key: raise ValueError("Duplicate application cube key")
        totals[r["outcome_label"]]=totals.get(r["outcome_label"],0)+int(r["applications"])
    check("outcome counts",totals=={"POSITIVE_OUTCOME":17228,"CUSTOMER_CANCELLED":10431,"BANK_DECLINED":3752,"UNCLASSIFIED":98})
    check("applications",sum(totals.values())==31509)
    check("monthly total",sum(int(r["applications"]) for r in rows(D/"application_volume_by_month.csv"))==31509)
    w=rows(D/"workflow_duration_by_activity.csv")
    check("unique activity keys",len({r["activity"] for r in w})==len(w))
    for col,n in [("total_inferred_task_instances",149104),("closed_task_instances",148930),("unclosed_task_instances",174)]:
        check(col,sum(int(r[col]) for r in w)==n)
    duration_cols=[k for k in w[0] if "minutes" in k]
    check("nonnegative finite duration statistics",all(math.isfinite(float(r[k])) and float(r[k])>=0 for r in w for k in duration_cols if r[k]!=""))
    t=rows(D/"workflow_transition_overall.csv")
    check("transition total",sum(int(r["transition_count"]) for r in t)==619719)
    m=rows(D/"regression_robustness_comparison.csv")
    check("model rows",len(m)==12)
    check("models converged",all(r["model_converged"].lower()=="true" for r in m))
    expected={("original","W_Call after offers"):31264,("original","W_Call incomplete files"):14958,
      ("strict","W_Call after offers"):22812,("strict","W_Call incomplete files"):11651,
      ("one_second","W_Call after offers"):31251,("one_second","W_Call incomplete files"):14958}
    check("model sample sizes",all(int(r["sample_size"])==expected[(r["definition"],r["activity"])] for r in m))
    if (R/"data_profile.json").exists():
        p=json.loads((R/"data_profile.json").read_text(encoding="utf-8-sig"))
        check("source event count",p["total_events"]==1202267)
        check("source application count",p["total_traces"]==sum(totals.values()))
    if (R/"application_outcomes.csv").exists():
        source=rows(R/"application_outcomes.csv")
        s={}
        for r in source: s[r["outcome_label"]]=s.get(r["outcome_label"],0)+1
        check("source outcome IDs unique",len({r["case_id"] for r in source})==len(source))
        check("source outcome reconciliation",s==totals)
    if (R/"workflow_transition_summary.json").exists():
        s=json.loads((R/"workflow_transition_summary.json").read_text(encoding="utf-8-sig"))
        check("source transition reconciliation",s["consecutive_transitions"]==sum(int(r["transition_count"]) for r in t))
    result={"status":"PASS" if all(checks.values()) else "FAIL","checks":checks}
    (ROOT/"reports/release_validation.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result,indent=2))
    if not all(checks.values()): raise SystemExit(1)
if __name__=="__main__": main()
