"""Render portfolio charts from the aggregate reporting tables."""
from pathlib import Path
import csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
ROOT=Path(__file__).resolve().parents[1]
D=ROOT/"data/dashboard_ready"
O=ROOT/"reports/visuals"
NAVY="#14283F"; TEAL="#16A6A0"; AMBER="#E8A84A"; BG="#F4F6F8"; TEXT="#25364A"
def read(name):
    with (D/(name+".csv")).open(encoding="utf-8",newline="") as f: return list(csv.DictReader(f))
def save(fig,name):
    for ext in ("png","svg"):
        fig.savefig(O/(name+"."+ext),dpi=180,bbox_inches="tight",facecolor=BG)
    plt.close(fig)
def main():
    O.mkdir(parents=True,exist_ok=True)
    edges=read("process_activity_edges")
    chosen=[r for r in edges if r["event_origin"]!=r["next_origin"]][:6]
    fig,ax=plt.subplots(figsize=(13,7)); fig.patch.set_facecolor(BG); ax.set_facecolor(BG)
    ax.set_xlim(0,13); ax.set_ylim(0,8); ax.axis("off")
    ax.text(.2,7.55,"Observed handoffs across event origins",fontsize=20,weight="bold",color=NAVY)
    ax.text(.2,7.05,"Selected adjacent distinct activities in the event log. Counts are transitions.",fontsize=11,color=TEXT)
    colors={"Application":"#DDE8F2","Offer":"#F8E8C8","Workflow":"#CBEAE6"}
    for i,r in enumerate(chosen):
        y=6.25-i*.96
        for x,origin,act in [(0.2,r["event_origin"],r["activity"]),(8.1,r["next_origin"],r["next_activity"])]:
            ax.add_patch(FancyBboxPatch((x,y-.45),4.6,.72,boxstyle="round,pad=0.04,rounding_size=0.08",
                facecolor=colors[origin],edgecolor="none"))
            ax.text(x+.14,y+.02,origin.upper(),fontsize=8,color=TEXT,weight="bold")
            ax.text(x+.14,y-.27,act,fontsize=11,color=NAVY)
        ax.annotate("",xy=(8.0,y-.10),xytext=(4.95,y-.10),arrowprops=dict(arrowstyle="->",color=TEAL,lw=2))
        ax.text(6.5,y+.02,f'{int(r["transitions"]):,}',ha="center",fontsize=11,color=NAVY,weight="bold")
    ax.text(.2,.18,"Timestamp ties retain source row order. Each row is an observed adjacency, not a complete case path.",fontsize=9,color=TEXT)
    save(fig,"observed_handoffs")
    d=[r for r in read("workflow_duration_by_activity") if r["elapsed_closed_started_median_minutes"]][:5]
    fig,ax=plt.subplots(figsize=(10,5)); fig.patch.set_facecolor(BG); ax.set_facecolor(BG)
    labels=[r["activity"].removeprefix("W_") for r in d]
    y=list(range(len(d)))
    ax.barh([v+.18 for v in y],[float(r["elapsed_closed_started_p90_minutes"]) for r in d],height=.32,color=TEAL,label="P90")
    ax.barh([v-.18 for v in y],[float(r["elapsed_closed_started_median_minutes"]) for r in d],height=.32,color=NAVY,label="Median")
    ax.set_yticks(y,labels); ax.invert_yaxis(); ax.set_xlabel("Minutes per closed, started task")
    ax.set_title("Elapsed time varies sharply by activity",loc="left",color=NAVY,weight="bold",fontsize=16)
    ax.legend(frameon=False); ax.grid(axis="x",alpha=.15); ax.set_axisbelow(True)
    for s in ax.spines.values(): s.set_visible(False)
    fig.tight_layout(); save(fig,"task_elapsed")
    fig,ax=plt.subplots(figsize=(8,4)); fig.patch.set_facecolor(BG); ax.set_facecolor(BG)
    r=next(r for r in d if r["activity"]=="W_Complete application")
    vals=[float(r["queue_closed_started_"+k+"_minutes"]) for k in ("median","mean","p90")]
    ax.bar(["Median","Mean","P90"],vals,color=[NAVY,TEAL,AMBER])
    for i,v in enumerate(vals): ax.text(i,v+45,f"{v:,.1f}",ha="center",color=NAVY,weight="bold")
    ax.set_ylim(0,max(vals)*1.16); ax.set_ylabel("Minutes")
    ax.set_title("Queue wait has a long tail",loc="left",color=NAVY,weight="bold",fontsize=16)
    ax.spines[["top","right"]].set_visible(False); fig.tight_layout(); save(fig,"queue_wait")
if __name__=="__main__": main()
