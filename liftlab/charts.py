"""Static PNG charts for the memo, README and slide deck.

Colors come from a validated categorical palette (first three slots), with text in
neutral inks. Every chart is direct-labeled, since some slots sit under 3:1 contrast.
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK2, GRID, BASE = "#191919", "#666666", "#e6e6e6", "#9c9c9c"
ARM_COLOR = {"mens_email": BLUE, "womens_email": ORANGE}
ARM_NAME = {"mens_email": "Men's email", "womens_email": "Women's email"}

plt.rcParams.update({
    "font.size": 11, "axes.edgecolor": BASE, "axes.labelcolor": INK2, "xtick.color": INK2,
    "ytick.color": INK2, "text.color": INK, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "figure.dpi": 150, "savefig.bbox": "tight", "savefig.facecolor": "white",
})


def _title(ax, title, sub=None):
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold", color=INK, pad=22 if sub else 10)
    if sub:
        ax.text(0, 1.02, sub, transform=ax.transAxes, fontsize=10, color=INK2, va="bottom")


def arm_lift(con, out: Path) -> Path:
    r = con.execute("""SELECT arm, metric, abs_lift AS diff, ci_low, ci_high FROM marts.readout_results
                       WHERE method = 'welch' AND metric IN ('converted', 'spend_2wk')""").df()
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.2))
    for ax, (metric, label, scale, fmt) in zip(axes, [
            ("converted", "Conversion lift (percentage points)", 100, "{:+.2f} pts"),
            ("spend_2wk", "Spend lift per customer (\\$)", 1, "+\\${:.2f}")]):
        d = r[r.metric == metric].set_index("arm").loc[["womens_email", "mens_email"]]
        ys = range(len(d))
        for y, (arm, row) in zip(ys, d.iterrows()):
            ax.plot([row.ci_low * scale, row.ci_high * scale], [y, y], color=ARM_COLOR[arm], lw=2,
                    solid_capstyle="round")
            ax.scatter(row["diff"] * scale, y, s=70, color=ARM_COLOR[arm], edgecolor="white", lw=2, zorder=3)
            ax.annotate(fmt.format(row["diff"] * scale), (row.ci_high * scale, y), xytext=(8, 0),
                        textcoords="offset points", va="center", fontsize=10, color=INK)
        ax.axvline(0, color=BASE, lw=1)
        ax.set_yticks(list(ys), [ARM_NAME[a] for a in d.index])
        ax.set_ylim(-0.6, len(d) - 0.4)
        ax.grid(axis="y", visible=False)
        ax.set_xlim(left=min(0, d.ci_low.min() * scale) * 1.1, right=d.ci_high.max() * scale * 1.35)
        _title(ax, label, "vs no email, 95% confidence interval")
    fig.tight_layout(w_pad=3)
    p = out / "arm_lift.png"
    fig.savefig(p)
    plt.close(fig)
    return p


def segment_lift(con, out: Path) -> Path:
    s = con.execute("""SELECT arm, history_segment, lift, ci_low, ci_high FROM marts.readout_segments
                       WHERE metric = 'converted' ORDER BY history_segment""").df()
    segs = sorted(s.history_segment.unique())
    fig, ax = plt.subplots(figsize=(9, 4.4))
    for k, arm in enumerate(["mens_email", "womens_email"]):
        d = s[s.arm == arm].set_index("history_segment").loc[segs]
        ys = [i + (0.18 if k == 0 else -0.18) for i in range(len(segs))]
        for y, (_, row) in zip(ys, d.iterrows()):
            ax.plot([row.ci_low * 100, row.ci_high * 100], [y, y], color=ARM_COLOR[arm], lw=2)
        ax.scatter(d.lift * 100, ys, s=60, color=ARM_COLOR[arm], edgecolor="white", lw=2, zorder=3,
                   label=ARM_NAME[arm])
        top = len(segs) - 1
        ax.annotate(ARM_NAME[arm], (d.ci_high.iloc[top] * 100, ys[top]), xytext=(6, 0),
                    textcoords="offset points", va="center", fontsize=10, color=INK)
    ax.axvline(0, color=BASE, lw=1)
    ax.set_yticks(range(len(segs)), [x.split(") ", 1)[-1].replace("$", r"\$") for x in segs])
    ax.set_ylabel("Spend in the prior year")
    ax.set_xlabel("Conversion lift vs no email (percentage points)")
    ax.grid(axis="y", visible=False)
    ax.legend(frameon=False, loc="lower right")
    _title(ax, "The men's email lifts conversion in most spend bands", "Lift with 95% confidence interval, by prior-year spend")
    p = out / "segment_lift.png"
    fig.savefig(p)
    plt.close(fig)
    return p


def qini(con, out: Path) -> Path:
    q = con.execute("SELECT * FROM marts.uplift_qini ORDER BY model, users_targeted").df()
    # Fixed colour per model (first-to-last palette order); Random is the grey diagonal.
    colors = {"S-learner": BLUE, "T-learner": ORANGE, "X-learner": AQUA,
              "Treatment-only": YELLOW, "Random": BASE}
    labels = {"S-learner": "S-learner", "T-learner": "T-learner", "X-learner": "X-learner",
              "Treatment-only": "Treatment-only", "Random": "Random targeting"}
    order = ["S-learner", "T-learner", "X-learner", "Treatment-only", "Random"]
    fig, ax = plt.subplots(figsize=(8, 4.6))
    groups = {m.split(" ")[0]: g for m, g in q.groupby("model")}
    # Five near-overlapping curves: a legend reads more cleanly than direct labels.
    for key in [k for k in order if k in groups] + [k for k in groups if k not in order]:
        g = groups[key]
        ls = "--" if key == "Random" else "-"
        ax.plot(g.users_targeted / 1000, g.incremental_visits, color=colors.get(key, INK2),
                lw=2, ls=ls, label=labels.get(key, key))
    ax.legend(frameon=False, loc="lower right", fontsize=9)
    ax.set_xlabel("Users targeted, best-scored first (thousands, held-out sample)")
    ax.set_ylabel("Extra visits caused by the ad")
    _title(ax, "Ranking users by predicted uplift beats random targeting",
           "Qini curves on 800,000 held-out Criteo users")
    p = out / "qini.png"
    fig.savefig(p)
    plt.close(fig)
    return p


def deciles(con, out: Path) -> Path:
    d = con.execute("""SELECT decile, observed_uplift FROM marts.uplift_deciles
                       WHERE model LIKE 'S-learner%' ORDER BY decile""").df()
    fig, ax = plt.subplots(figsize=(8, 3.8))
    ax.bar(d.decile, d.observed_uplift * 100, color=BLUE, width=0.8, edgecolor="white", lw=2)
    for x, v in zip(d.decile, d.observed_uplift * 100):
        if x in (1, 2, 10):
            ax.annotate(f"{v:+.1f}", (x, max(v, 0)), xytext=(0, 4), textcoords="offset points",
                        ha="center", fontsize=10, color=INK)
    ax.axhline(0, color=BASE, lw=1)
    ax.set_xticks(d.decile, [f"{i}" for i in d.decile])
    ax.set_xlabel("Decile of predicted uplift (1 = highest)")
    ax.set_ylabel("Observed visit lift (pts)")
    ax.grid(axis="x", visible=False)
    _title(ax, "Most of the ad's effect sits in the top decile", "Best model (S-learner), 800,000 held-out users")
    p = out / "uplift_deciles.png"
    fig.savefig(p)
    plt.close(fig)
    return p


def peeking(con, out: Path) -> Path:
    d = con.execute("SELECT method, reject_rate FROM marts.peeking_simulation WHERE true_lift = 0").df()
    short = {"Fixed horizon": "Look once at day 28", "Naive daily": "Check daily, stop at p < 0.05",
             "Group sequential": "Sequential boundary"}
    d["label"] = [next(v for k, v in short.items() if m.startswith(k)) for m in d.method]
    d = d.iloc[::-1]
    fig, ax = plt.subplots(figsize=(8, 3))
    ax.barh(d.label, d.reject_rate * 100, color=BLUE, height=0.6, edgecolor="white", lw=2)
    for y, v in enumerate(d.reject_rate * 100):
        ax.annotate(f"{v:.1f}%", (v, y), xytext=(6, 0), textcoords="offset points", va="center",
                    fontsize=10, color=INK)
    ax.axvline(5, color=INK2, lw=1, ls=":")
    ax.text(5.3, -0.48, "5% target", fontsize=9, color=INK2, va="bottom")
    ax.set_xlabel("False positive rate when the change does nothing (%)")
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, d.reject_rate.max() * 100 * 1.2)
    _title(ax, "Peeking every day inflates false wins about 5 times", "10,000 simulated A/A tests over 28 days")
    p = out / "peeking.png"
    fig.savefig(p)
    plt.close(fig)
    return p


def make_all(db_path: Path, out: Path,
             con: duckdb.DuckDBPyConnection | None = None) -> list[Path]:
    """Render every chart whose mart exists. Pass ``con`` to reuse an open
    connection (the pipeline does, to avoid a second read-only connection
    conflicting with its open read-write one); otherwise open read-only here."""
    out.mkdir(parents=True, exist_ok=True)
    owns = con is None
    if owns:
        con = duckdb.connect(str(db_path), read_only=True)
    try:
        have = {r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'marts'").fetchall()}
        needs = {arm_lift: "readout_results", segment_lift: "readout_segments", qini: "uplift_qini",
                 deciles: "uplift_deciles", peeking: "peeking_simulation"}
        return [f(con, out) for f, table in needs.items() if table in have]
    finally:
        if owns:
            con.close()
