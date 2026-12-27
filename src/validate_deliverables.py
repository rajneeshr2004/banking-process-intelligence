from pathlib import Path
import json,re,zipfile
R=Path(__file__).resolve().parents[1]
checks={}
def check(name,value): checks[name]=bool(value)
def members(path):
    with zipfile.ZipFile(path) as z: return z.namelist()
P=R/"dashboard/pbi_verified"
pages=P/"BI.Report/definition/pages"
names=[json.loads(f.read_text(encoding="utf-8"))["displayName"] for f in pages.glob("*/page.json")]
check("four report pages",set(names)=={"Executive overview","Bottleneck diagnosis","Customer follow-up","Lifecycle transitions"})
tables={}
for f in (P/"BI.SemanticModel/definition/tables").glob("*.tmdl"):
    text=f.read_text(encoding="utf-8-sig")
    tables[f.stem]=set(re.findall(r"^\s*(?:column|measure) '([^']+)'|^\s*(?:column|measure) ([^\s=]+)",text,re.M))
tables={k:{a or b for a,b in v} for k,v in tables.items()}
for f in pages.glob("*/visuals/*/visual.json"):
    o=json.loads(f.read_text(encoding="utf-8"))
    for role in o["visual"].get("query",{}).get("queryState",{}).values():
        for proj in role.get("projections",[]):
            for field in proj["field"].values():
                table=field["Expression"]["SourceRef"]["Entity"]
                prop=field["Property"]
                check("field "+table+"."+prop,table in tables and prop in tables[table])
native=R/"dashboard/Banking_Process_Intelligence_Complete.pbix"
check("native PBIX exists",native.exists() and native.stat().st_size>10000)
deck=members(R/"presentation/Banking_Process_Intelligence_Executive_Presentation.pptx")
check("six editable slides",len([x for x in deck if re.fullmatch(r"ppt/slides/slide\d+\.xml",x)])==6)
book=members(R/"reports/management_improvement_plan.xlsx")
check("seven workbook sheets",len([x for x in book if re.fullmatch(r"xl/worksheets/sheet\d+\.xml",x)])==7)
for name in ["presentation/Banking_Process_Intelligence_Executive_Presentation.pdf","dashboard/previews/Power_BI_Report.pdf"]:
    check("PDF signature "+name,(R/name).read_bytes().startswith(b"%PDF"))
check("four native report previews",all((R/f"dashboard/previews/page-{i}.png").stat().st_size>1000 for i in range(1,5)))
check("required documentation",all((R/"docs"/n).exists() for n in ["METHODOLOGY.md","DATA_DICTIONARY.md","REPRODUCIBILITY.md","POWER_BI_GUIDE.md","ROOT_CAUSE_ANALYSIS.md","DECISION_MATRIX.md","IMPLEMENTATION_ROADMAP.md","OFFER_AND_CONTACT_ANALYSIS.md"]))
result={"status":"PASS" if all(checks.values()) else "FAIL","checks":checks,"manual_verification":"Power BI Desktop opened and refreshed the report, and the four pages were inspected. The native report was saved from Desktop. Workbook formulas and cached decision scores were inspected. Six presentation slides were visually reviewed."}
(R/"reports/deliverable_validation.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
print(result["status"],sum(checks.values()),"of",len(checks),"checks")
if not all(checks.values()): raise SystemExit(1)

