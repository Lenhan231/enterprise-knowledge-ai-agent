"""Figure 6.7: D - S0 on nine collections. Usage: python fig6_7.py <rq2-missing-20261225.json> <out.png>"""
import json, sys, os, glob
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
for f in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "*.ttf")): fm.fontManager.addfont(f)
plt.rcParams["font.family"] = ["Inter", "DejaVu Sans"]
d = json.load(open(sys.argv[1]))
rows = [("Zalo Legal", "zalo"), ("ViRE", "vire"), ("ALQAC 2023", "alqac2023"), ("ALQAC 2024", "alqac2024"), ("ALQAC 2025", "alqac2025"),
        ("EduCoQA", "educoqa"), ("ViHealthQA", "vihealthqa"), ("CSConDa", "csconda"), ("LegalBench", "legalbench")]
s = lambda x: f"{x:+.3f}".replace("-", "\u2212")
fig, ax = plt.subplots(figsize=(8, 4.1), dpi=256)
fig.subplots_adjust(left=.335, right=.715, top=.98, bottom=.17)
ink, mute = "#334155", "#64748b"
for i, (n, k) in enumerate(rows):
    r, q = d["diff"][k]["D - S0"], d["quality"][k]
    m, (lo, hi) = r["mean"], r["ci95_cluster"]
    zero = lo <= 0 <= hi
    c = "#94a3b8" if zero else "#0062b1" if m > 0 else "#f07020"
    ax.plot([lo, hi], [i, i], color=c, lw=2.6, solid_capstyle="butt", zorder=2)
    ax.plot(m, i, "o", ms=8, mfc="white" if zero else c, mec=c, mew=1.8, zorder=3)
    ax.text(-.02, i, f"{n} ({q['S0']['ndcg@10']:.3f} to {q['D']['ndcg@10']:.3f})", transform=ax.get_yaxis_transform(), ha="right", va="center", fontsize=10.5, color=ink)
    ax.text(1.05, i, s(m), transform=ax.get_yaxis_transform(), va="center", fontsize=10.5, color="#1e293b", weight="bold")
    ax.text(1.28, i, f"[{s(lo)}, {s(hi)}]", transform=ax.get_yaxis_transform(), va="center", fontsize=10, color=mute)
    print(n, q["S0"]["ndcg@10"], q["D"]["ndcg@10"], s(m), s(lo), s(hi), "zero" if zero else "")
ax.axvline(0, color="#334155", lw=1.3, zorder=1)
for x in (-.05, .05, .1): ax.axvline(x, color="#e2e8f0", lw=1, zorder=0)
ax.set(xlim=(-.1, .155), ylim=(len(rows) - .45, -.55), yticks=[], xticks=[-.05, 0, .05, .1])
ax.set_xticklabels(["\u22120.05", "0", "+0.05", "+0.10"], fontsize=10, color=ink)
for p in ("top", "left", "right"): ax.spines[p].set_visible(False)
ax.spines["bottom"].set_color("#94a3b8"); ax.tick_params(axis="x", color="#94a3b8")
ax.set_xlabel("nDCG@10, our small pair minus the untuned pair", fontsize=10.5, color=ink, labelpad=7)
fig.savefig(sys.argv[2])
