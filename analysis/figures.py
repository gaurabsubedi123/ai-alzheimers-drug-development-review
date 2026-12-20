"""Figures 2 and 3 of the paper, drawn from the tables in results/.

Run counts.py and categories.py first. Saves PDF and PNG to results/figures/.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle

from common import RESULTS, YEARS

# under WSL, Arial lives in the Windows font folder
for f in Path("/mnt/c/Windows/Fonts").glob("arial*.ttf"):
    font_manager.fontManager.addfont(str(f))

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "font.size": 7.5,
        "axes.edgecolor": "#666666",
        "axes.linewidth": 0.6,
        "pdf.fonttype": 42,
    }
)
TEXT, GREY, GRID = "#191919", "#5c5c5c", "#e6e6e6"
# grey = stayed on the computer, blue = tested in a living system
LEVEL_COLOR = {1: "#a6a6a6", 2: "#d9d9d9", 3: "#a9cdf5", 4: "#3d8ee6", 5: "#123f7a"}
LEVEL_NAME = {
    1: "1 Computational prediction only",
    2: "2 Database or literature",
    3: "3 In vitro",
    4: "4 Animal",
    5: "5 Human data",
}
HEAT = LinearSegmentedColormap.from_list(
    "heat", ["#ffffff", "#f4e6dc", "#e9b48c", "#d4733a", "#9c3f12"]
)

DATASET_GROUPS = [
    ("Research cohorts", ["ADNI", "OASIS", "NACC", "AIBL", "UK Biobank", "ROSMAP", "A4/LEARN"]),
    ("Molecular resources", ["GEO", "STRING", "KEGG", "PubChem", "ChEMBL", "DrugBank", "AMP-AD"]),
    ("Patients treated in practice or trials", ["Health records/claims", "Completed-trial data"]),
]
STAGE_COLUMNS = [
    ("Biomarker Discovery", "Biomarker\ndiscovery"),
    ("Clinical Trial Design / Optimization", "Clinical\ntrial design"),
    ("Target Identification", "Target\nidentification"),
    ("Drug Repurposing / Repositioning", "Drug\nrepurposing"),
]
# shorter labels for the figures
LABELS = {
    "Neurotransmitter receptors/enzymes": "Neurotransmitter receptors",
    "Inflammation/immune": "Inflammation, immunity",
    "Amyloid-beta": "Amyloid-\u03b2",
    "Synaptic plasticity/neuroprotection": "Synaptic plasticity, neuroprotection",
    "Metabolism/bioenergetics": "Metabolism, bioenergetics",
    "Proteostasis/proteinopathy": "Proteostasis",
    "Growth factors/hormones": "Growth factors, hormones",
    "APOE/lipids": "APOE, lipids, lipoprotein receptors",
    "Gut-brain axis": "Gut\u2013brain axis",
    "A4/LEARN": "A4, LEARN",
    "Health records/claims": "Health records, claims",
}


def save(fig, name):
    out = RESULTS / "figures"
    out.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(out / f"{name}.{ext}", dpi=600, bbox_inches="tight", pad_inches=0.03)


def stacked_levels(ax, years, x):
    bottom = np.zeros(len(YEARS))
    for level in (5, 4, 3, 2, 1):  # tested levels sit on the baseline
        counts = years[str(level)].values
        ax.bar(
            x,
            counts,
            0.62,
            bottom=bottom,
            color=LEVEL_COLOR[level],
            edgecolor="white",
            linewidth=0.5,
            label=LEVEL_NAME[level],
            zorder=2,
        )
        bottom += counts


def papers_by_year(ax):
    years = pd.read_csv(RESULTS / "years.csv", dtype={"year": str}).set_index("year").loc[YEARS]
    x = np.arange(len(YEARS))
    stacked_levels(ax, years, x)
    for i, total in enumerate(years.papers):
        ax.text(x[i], total + 8, str(total), ha="center", va="bottom", fontsize=7)
    ax.set_xticks(x, [f"{y}\n{p}%" for y, p in zip(YEARS, years.living_system_pct)])
    ax.text(
        -0.6,
        -0.083,
        "Tested:",
        transform=ax.get_xaxis_transform(),
        ha="right",
        va="center",
        fontsize=7,
        color=GREY,
    )
    ax.set_ylabel("Original-research papers")
    ax.set_ylim(0, 620)
    ax.grid(axis="y", color=GRID, linewidth=0.6, zorder=0)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(axis="x", length=0, pad=3)
    level_legend(ax)


def level_legend(ax):
    handles, labels = ax.get_legend_handles_labels()
    ax.legend(
        handles[::-1],
        labels[::-1],
        loc="upper left",
        frameon=False,
        fontsize=6.6,
        handlelength=1.0,
        title="Furthest level reached",
        title_fontsize=6.6,
        alignment="left",
    )


def heat_cell(ax, col, y, value):
    color = HEAT(min(value, 60) / 60)
    ax.add_patch(Rectangle((col, y), 1, 1, facecolor=color, edgecolor="white", linewidth=1.2))
    ink = "white" if value >= 35 else TEXT
    ax.text(col + 0.5, y + 0.52, str(value), ha="center", va="center", fontsize=6.8, color=ink)


def stage_labels(ax):
    n = pd.read_csv(RESULTS / "stages.csv").set_index("stage").papers
    for col, (stage, label) in enumerate(STAGE_COLUMNS):
        ax.text(
            col + 0.5,
            -0.15,
            f"{label}\n(n = {n[stage]:,})",
            ha="center",
            va="bottom",
            fontsize=6.6,
            linespacing=1.1,
        )


def datasets_by_stage(ax):
    table = pd.read_csv(RESULTS / "datasets.csv").set_index("category")
    y = 0
    for i, (group, names) in enumerate(DATASET_GROUPS):
        y += 0.25 if i else 0
        ax.text(
            -2.15, y + 0.55, group, ha="left", va="center", fontsize=6.8, color=GREY, style="italic"
        )
        ax.plot([-2.15, 4], [y + 0.78, y + 0.78], color="#bdbdbd", lw=0.5, clip_on=False)
        y += 0.8
        for name in names:
            for col, (stage, _) in enumerate(STAGE_COLUMNS):
                heat_cell(ax, col, y, table.loc[name, stage])
            ax.text(-0.12, y + 0.52, LABELS.get(name, name), ha="right", va="center", fontsize=7)
            y += 1
    stage_labels(ax)
    ax.text(
        2,
        y + 0.35,
        "Percent of papers in each stage naming the source",
        ha="center",
        va="top",
        fontsize=6.6,
        color=GREY,
    )
    ax.set_xlim(0, 4)
    ax.set_ylim(y, -0.05)
    ax.axis("off")


def figure_2():
    fig = plt.figure(figsize=(7.1, 3.7))
    papers_by_year(fig.add_axes([0.075, 0.17, 0.37, 0.72]))
    datasets_by_stage(fig.add_axes([0.665, 0.05, 0.325, 0.84]))
    fig.text(0.005, 0.965, "A", fontsize=10, fontweight="bold", va="top")
    fig.text(0.49, 0.965, "B", fontsize=10, fontweight="bold", va="top")
    return fig


def bar_values(ax, d, h, ai):
    for i, r in d.iterrows():
        ax.text(
            r.ai_papers_pct + 0.3,
            i + h / 2,
            f"{r.ai_papers_pct:.0f}",
            va="center",
            fontsize=7,
            color=ai,
        )
        ax.text(
            r.pipeline_agents_pct + 0.3,
            i - h / 2,
            f"{r.pipeline_agents_pct:.0f}",
            va="center",
            fontsize=7,
            color=GREY,
        )


def figure_3():
    d = pd.read_csv(RESULTS / "targets_cadro.csv")
    d = d.sort_values(["pipeline_agents_pct", "ai_papers_pct"]).reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(6.5, 3.9))
    y = np.arange(len(d))
    h = 0.38
    ai, pipe = "#e8702a", "#9a9a9a"
    ax.barh(y + h / 2, d.ai_papers_pct, h, color=ai, label="AI research papers (% of 362)")
    ax.barh(
        y - h / 2, d.pipeline_agents_pct, h, color=pipe, label="Drugs in 2026 trials (% of 158)"
    )
    bar_values(ax, d, h, ai)
    ax.set_yticks(y, d.cadro_category.map(lambda c: LABELS.get(c, c)), fontsize=8)
    ax.set_xlabel("Percent")
    ax.set_xlim(0, 27)
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.legend(loc="lower right", frameon=False, fontsize=8)
    fig.tight_layout()
    return fig


if __name__ == "__main__":
    save(figure_2(), "figure2_papers_and_datasets")
    save(figure_3(), "figure3_targets_vs_pipeline")
    print("Saved to", RESULTS / "figures")
