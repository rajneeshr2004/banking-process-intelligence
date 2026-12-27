"""Set Power BI Project CSV paths for this checkout, or restore portable placeholders."""
from pathlib import Path
import argparse,re
ROOT=Path(__file__).resolve().parents[1]
PLACEHOLDER=r"C:\BankingProcessIntelligence\data\dashboard_ready"
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--portable",action="store_true",help="Restore the portable placeholder path")
args=parser.parse_args()
folder=PLACEHOLDER if args.portable else str(ROOT/"data/dashboard_ready")
for f in (ROOT/"dashboard/pbi_verified/BI.SemanticModel/definition/tables").glob("*.tmdl"):
    text=f.read_text(encoding="utf-8-sig")
    def replace(m):
        name=m.group(1).replace("\\","/").split("/")[-1]
        return 'File.Contents("'+folder+"\\"+name+'")'
    text,n=re.subn(r'File\.Contents\("([^"]+\.csv)"\)',replace,text)
    if n: f.write_text(text,encoding="utf-8")
print("Power BI Project source folder:",folder)
