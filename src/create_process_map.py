from pathlib import Path
import csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
R=Path(__file__).resolve().parents[1]
with (R/"data/dashboard_ready/process_activity_edges.csv").open(encoding="utf-8",newline="") as f:
    counts={(r["activity"],r["next_activity"]):int(r["transitions"]) for r in csv.DictReader(f)}
groups=[
    ("Intake and preparation",["A_Submitted","W_Handle leads"]),
    ("Validation and return",["W_Validate application","A_Validating","O_Returned","W_Validate application"]),
    ("Offer and completion",["A_Accepted","O_Create Offer","O_Created","O_Sent (mail and online)","W_Complete application","A_Concept"]),
    ("Positive proxy",["O_Accepted","A_Pending"]),
    ("Cancellation follow-up",["A_Cancelled","O_Cancelled","W_Call after offers","A_Cancelled"])
]
fig,ax=plt.subplots(figsize=(16,10));fig.patch.set_facecolor("#F3F6F8");ax.set_xlim(0,16);ax.set_ylim(0,10);ax.axis("off")
ax.text(.35,9.55,"Current-state process evidence",fontsize=24,weight="bold",color="#14283F")
ax.text(.35,9.13,"Selected adjacent activities in timestamp order. Counts represent transitions across the log.",fontsize=13,color="#516477")
colors={"A":"#DCE9F4","O":"#F9E7C9","W":"#D6EEEA"}
for j,(label,nodes) in enumerate(groups):
    y=7.85-j*1.4
    ax.text(.35,y+.83,label,fontsize=13,weight="bold",color="#14283F",va="center")
    x0=.35; span=15.2; gap=.48; width=(span-gap*(len(nodes)-1))/len(nodes)
    for i,node in enumerate(nodes):
        x=x0+i*(width+gap)
        ax.add_patch(FancyBboxPatch((x,y-.17),width,.62,boxstyle="round,pad=0.03,rounding_size=0.08",facecolor=colors[node[0]],edgecolor="#B4C6D1"))
        labeltext=node.replace("_"," ",1)
        if len(labeltext)>20: labeltext=labeltext.replace(" application","\napplication").replace(" (mail","\n(mail")
        ax.text(x+width/2,y+.14,labeltext,ha="center",va="center",fontsize=10,color="#25364A")
        if i<len(nodes)-1:
            count=counts[(node,nodes[i+1])]
            ax.add_patch(FancyArrowPatch((x+width+.04,y+.14),(x+width+gap-.04,y+.14),arrowstyle="-|>",mutation_scale=12,color="#147F7A"))
            ax.text(x+width+gap/2,y+.49,f"{count:,}",ha="center",fontsize=9,color="#147F7A",weight="bold")
ax.text(.35,.3,"A = application   O = offer   W = workflow   |   Rows are selected evidence, and need not form one case path.",fontsize=11,color="#516477")
out=R/"reports/visuals";out.mkdir(parents=True,exist_ok=True)
for ext in ("png","svg"): fig.savefig(out/("current_state_process_map."+ext),dpi=160,bbox_inches="tight",facecolor=fig.get_facecolor())
plt.close(fig)


