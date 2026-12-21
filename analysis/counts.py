"""Headline numbers: corpus size, years, how far predictions were tested, methods.

Writes results/numbers.csv (one row per number quoted in the paper),
results/stages.csv (Table 1) and results/years.csv (Figure 2A).
"""

import re
from collections import Counter

import pandas as pd

from common import RESULTS, STAGES, YEARS, DATA, in_stage, load, papers, pct, research
from rules import METHOD_ALIASES

MOLECULE = {"Hit/Lead Discovery / Virtual Screening", "Lead Optimization", "De Novo Drug Design"}


def stage_table(res):
    rows = []
    for stage in STAGES:
        sub = res[in_stage(res, stage)]
        levels = sub.level.value_counts()
        row = {"stage": stage, "papers": len(sub)}
        row.update({f"level_{k}": int(levels.get(k, 0)) for k in range(1, 6)})
        row["living_system_pct"] = pct((sub.level >= 3).sum(), len(sub))
        rows.append(row)
    total = {"stage": "All original research", "papers": len(res)}
    total.update({f"level_{k}": int((res.level == k).sum()) for k in range(1, 6)})
    total["living_system_pct"] = pct((res.level >= 3).sum(), len(res))
    return pd.DataFrame(rows + [total])


def year_table(res):
    res = res[res.year.isin(YEARS)]
    table = pd.crosstab(res.year, res.level.astype(int))
    table["papers"] = table.sum(axis=1)
    table["living_system"] = table[[3, 4, 5]].sum(axis=1)
    table["living_system_pct"] = [pct(a, b) for a, b in zip(table.living_system, table.papers)]
    return table


def method_names(x, res):
    """Each method counted once per paper, after merging aliases."""

    def norm(name):
        name = re.sub(r"\([^)]*\)", "", str(name).lower())
        name = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", name)).strip()
        return name[:-1] if name.endswith("s") else name

    am = x["AI_Methods"].fillna("")
    found = {
        pmid.strip(): {
            METHOD_ALIASES[n] for n in map(norm, str(v).split(";")) if n in METHOD_ALIASES
        }
        for pmid, v in zip(am.paper_id, am.ai_models_algorithms)
    }
    return Counter(name for pmid in res.pmid for name in found.get(pmid, set()))


def method_families(x):
    sm = x["Stage_x_AI_Method_Long"].fillna("")
    sm["pmid"] = sm.paper_id.str.strip()
    sm["family"] = sm.ai_method_family.str.strip()
    return sm


def corpus_numbers(m, res, N):
    n = len(res)
    N["papers"] = len(m)
    for y in YEARS:
        N[f"papers {y}"] = int((m.year == y).sum())
    N["papers outside 2021-2025 (print year)"] = int((~m.year.isin(YEARS)).sum())
    N["original research"] = n
    N["reviews and commentaries"] = len(m) - n


def level_numbers(res, N):
    n = len(res)
    for k in range(1, 6):
        N[f"level {k}"] = int((res.level == k).sum())
    N["living system (levels 3-5)"] = int((res.level >= 3).sum())
    N["living system %"] = pct(N["living system (levels 3-5)"], n)
    N["biomarker discovery %"] = pct(in_stage(res, "Biomarker Discovery").sum(), n)
    N["any therapeutic stage"] = int(res.therapeutic.sum())

    # sensitivity: drop papers whose only stage is biomarker discovery
    raw_stages = res.drug_dev_stage.map(lambda v: {s.strip() for s in str(v).split(";")})
    other = res[raw_stages != {"Biomarker Discovery"}]
    N["papers with a non-biomarker stage"] = len(other)
    N["  of which living system %"] = pct((other.level >= 3).sum(), len(other), 1)

    molecule = res[res.stages.map(lambda s: bool(set(s) & MOLECULE))]
    N["molecule-stage papers"] = len(molecule)
    for k in (3, 4, 5):
        N[f"  molecule-stage level {k}"] = int((molecule.level == k).sum())


def family_trends(fam, res, N):
    """Share of papers using each method family, overall and in the first and last year."""
    n = len(res)
    llm = {"Transformer / LLM", "Generative model", "Pretrained / foundation model"}
    N["transformer/LLM papers"] = int(fam.map(lambda s: "Transformer / LLM" in s).sum())
    N["transformer/LLM %"] = pct(N["transformer/LLM papers"], n)
    for y in ["2021", "2025"]:
        f = fam[res.year == y]
        N[f"transformer/LLM % {y}"] = pct(f.map(lambda s: "Transformer / LLM" in s).sum(), len(f))
        N[f"  with generative/foundation % {y}"] = pct(f.map(lambda s: bool(s & llm)).sum(), len(f))
        N[f"graph neural network % {y}"] = pct(
            f.map(lambda s: "Graph neural network" in s).sum(), len(f)
        )
    classical = [
        pct(
            fam[res.year == y].map(lambda s: "Classical statistical ML" in s).sum(),
            (res.year == y).sum(),
        )
        for y in YEARS
    ]
    N["classical statistical ML % per year (min-max)"] = f"{min(classical)}-{max(classical)}"


def biomarker_methods(sm, res, N):
    """Biomarker papers using each method family (a paper counts once per family)."""
    pairs = sm[sm.pmid.isin(set(res.pmid))]
    bio_ids = set(res[in_stage(res, "Biomarker Discovery")].pmid)
    bio = pairs[(pairs.stage.str.strip() == "Biomarker Discovery") & pairs.pmid.isin(bio_ids)]
    bio = bio.drop_duplicates(["pmid", "family"]).family.value_counts()
    for f in [
        "Classical statistical ML",
        "Tree ensemble / ensemble",
        "Transformer / LLM",
        "Graph neural network",
    ]:
        N[f"biomarker papers using {f}"] = int(bio.get(f, 0))
    gnn_tf = pairs.family.isin({"Graph neural network", "Transformer / LLM"}).sum()
    N["GNN + transformer share of method use %"] = pct(gnn_tf, len(pairs), 1)


def graph_shares(sm, res, N):
    """Share of the papers in each large stage that used a graph or knowledge-graph method."""
    graph = sm[sm.family.isin({"Graph neural network", "Knowledge graph / embedding"})]
    shares = {}
    for stage in STAGES:
        ids = set(res[in_stage(res, stage)].pmid)
        if len(ids) > 100:
            used = graph[(graph.stage.str.strip() == stage) & graph.pmid.isin(ids)].pmid.nunique()
            shares[stage] = pct(used, len(ids))
    for stage in ["Drug Repurposing / Repositioning", "Biomarker Discovery"]:
        N[f"graph/KG % of {stage} papers"] = shares[stage]
    N["stage with the highest graph/KG share (over 100 papers)"] = max(shares, key=shares.get)


def method_numbers(x, res, N):
    names = method_names(x, res)
    for name in ["random forest", "support vector machine", "logistic regression"]:
        N[f"{name} papers"] = names[name]
        N[f"{name} %"] = pct(names[name], len(res))
    sm = method_families(x)
    families = sm.groupby("pmid").family.apply(set)
    family_trends(res.pmid.map(lambda p: families.get(p, set())), res, N)
    biomarker_methods(sm, res, N)
    graph_shares(sm, res, N)


def methods_by_year(x, res):
    """Share of original-research papers using each method group, by year (Figure 2C-D)."""
    from robustness import GROUPS

    groups = {
        "classical machine learning": GROUPS["classical"],
        "deep learning": GROUPS["deep"],
        "graph neural networks": ["Graph neural network"],
        "transformers and large language models": ["Transformer / LLM"],
    }
    fam = method_families(x).groupby("pmid").family.apply(set)
    used = res.pmid.map(lambda p: fam.get(p, set()))
    rows = []
    for y in YEARS:
        sel = used[res.year == y]
        for name, members in groups.items():
            k = int(sel.map(lambda s: bool(s & set(members))).sum())
            rows.append({"year": y, "group": name, "papers": k, "year_papers": len(sel),
                         "pct": round(100 * k / len(sel), 1)})
    return pd.DataFrame(rows)


def route_numbers(res, N):
    """The main finding within each search route."""
    route = pd.read_csv(DATA / "search_route.csv", dtype=str).set_index("pmid").route
    for r in ["search1", "search2_pmc", "search2_by_hand"]:
        sub = res[res.pmid.map(route) == r]
        N[f"{r}: computational only %"] = pct((sub.level == 1).sum(), len(sub))


def main():
    x = load(["Master_Comparison", "AI_Methods", "Stage_x_AI_Method_Long"])
    m = papers(x)
    res = research(m)
    N = {}  # name -> value, in the order the paper uses them
    corpus_numbers(m, res, N)
    level_numbers(res, N)
    method_numbers(x, res, N)
    route_numbers(res, N)

    RESULTS.mkdir(exist_ok=True)
    pd.Series(N, name="value").rename_axis("number").to_csv(RESULTS / "numbers.csv")
    stage_table(res).to_csv(RESULTS / "stages.csv", index=False)
    year_table(res).to_csv(RESULTS / "years.csv")
    methods_by_year(x, res).to_csv(RESULTS / "methods_by_year.csv", index=False)
    for k, v in N.items():
        print(f"{k:45s} {v}")


if __name__ == "__main__":
    main()
