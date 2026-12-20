"""Robustness to how the corpus was built (Supplementary File S4, S4.11).

Re-computes the two principal findings within each retrieval route, and again with the
papers whose only stage is biomarker discovery removed. Writes results/robustness.csv.
"""

import pandas as pd

from common import DATA, RESULTS, load, papers, pct, research

GROUPS = {
    "classical": [
        "Classical statistical ML",
        "Tree ensemble / ensemble",
        "SVM",
        "Clustering / similarity",
        "Optimisation / search",
        "NLP (non-LLM)",
    ],
    "deep": [
        "Convolutional network",
        "Recurrent network",
        "Other neural network",
        "Attention / other architecture",
        "Training strategy",
    ],
}
ROUTES = {
    "search1": "Search 1, drug-development terms required",
    "search2_pmc": "Search 2, PubMed Central full text",
    "search2_by_hand": "Search 2, obtained by hand",
}
BIOMARKER = "Biomarker Discovery"


def method_groups(x):
    """The method groups each paper used, from the stage-by-method family field."""
    long = x["Stage_x_AI_Method_Long"]
    family = long.ai_method_family.str.strip()
    rows = []
    for group, names in GROUPS.items():
        rows.append(long.loc[family.isin(names), "paper_id"].str.strip().map(lambda p: (p, group)))
    pairs = pd.concat(rows)
    return pairs.groupby(pairs.str[0]).apply(lambda s: set(s.str[1]))


def summarise(name, all_papers, groups):
    res = research(all_papers)
    used = res.pmid.map(lambda p: groups.get(p, set()))
    return {
        "route": name,
        "papers": len(all_papers),
        "original_research": len(res),
        "comp_only_pct": pct((res.level == 1).sum(), len(res)),
        "living_system_pct": pct((res.level >= 3).sum(), len(res)),
        "classical_pct": pct(used.map(lambda g: "classical" in g).sum(), len(res)),
        "deep_pct": pct(used.map(lambda g: "deep" in g).sum(), len(res)),
    }


def by_route(m, groups):
    route = pd.read_csv(DATA / "search_route.csv", dtype=str).set_index("pmid").route
    m = m.assign(route=m.pmid.map(route))
    rows = [summarise(label, m[m.route == key], groups) for key, label in ROUTES.items()]
    return rows + [summarise("All", m, groups)]


def without_biomarker(m, groups):
    """Drop papers whose only recorded stage is biomarker discovery."""
    res = research(m)
    rest = res[res.stages.map(lambda s: s != [BIOMARKER])]
    stages = rest.stages.explode().value_counts()
    print(f"biomarker papers: {res.stages.map(lambda s: BIOMARKER in s).sum()} of {len(res)}")
    print(f"left after removing biomarker-only papers: {len(rest)}")
    print(stages.drop(BIOMARKER, errors="ignore").head(6).to_string())
    for label, sub in [("without biomarker-only", rest), ("full corpus", res)]:
        n = len(sub)
        print(
            f"{label}: comp only {pct((sub.level == 1).sum(), n, 1)}%, "
            f"levels 1-2 {pct((sub.level <= 2).sum(), n, 1)}%, "
            f"living system {pct((sub.level >= 3).sum(), n, 1)}%"
        )
    return summarise("Without biomarker-only papers", rest, groups)


def main():
    x = load(["Master_Comparison", "Stage_x_AI_Method_Long"])
    m = papers(x)
    groups = method_groups(x)
    rows = by_route(m, groups) + [without_biomarker(m, groups)]
    table = pd.DataFrame(rows)
    table.to_csv(RESULTS / "robustness.csv", index=False)
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
