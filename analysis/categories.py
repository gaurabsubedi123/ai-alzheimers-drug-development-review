"""Targets, drugs, datasets, biomarker modalities, stated limitations and trial tasks.

Writes one CSV per table to results/ and adds its numbers to results/numbers.csv
(run counts.py first).
"""

import re
from collections import Counter, defaultdict

import pandas as pd

from common import DATA, RESULTS, YEARS, in_stage, load, papers, pct, research, split
import rules

SHEETS = ["Master_Comparison", "Targets_Drugs", "Drugs_Long", "Data_Resources"]
BIOMARKER = "Biomarker Discovery"
REPURPOSING = "Drug Repurposing / Repositioning"
TRIALS = "Clinical Trial Design / Optimization"


def study_ids():
    """Pairs of records kept as two papers still count once in target and drug tallies."""
    pairs = pd.read_csv(DATA / "raw" / "duplicate_pairs.csv", dtype=str)
    return dict(zip(pairs.PMID_2.str.strip(), pairs.PMID_1.str.strip()))


def cadro_shares(ther):
    """CADRO categories; a paper in several categories is split equally among them."""
    cadro = rules.compile_rules(rules.CADRO)
    ther["cadro"] = ther.targets.map(lambda t: sorted(set(rules.match(" ; ".join(t), cadro))))
    mapped = ther[ther.cadro.map(len) > 0]
    share = Counter()
    for cats in mapped.cadro:
        for c in cats:
            share[c] += 1 / len(cats)
    pipeline = (
        pd.read_csv(DATA / "pipeline_2026_cadro.csv").set_index("cadro_category").pct_of_158_agents
    )
    table = pd.DataFrame(
        {
            "cadro_category": [c for c, _ in rules.CADRO],
            "ai_papers_pct": [round(100 * share[c] / len(mapped), 1) for c, _ in rules.CADRO],
            "pipeline_agents_pct": [pipeline[c] for c, _ in rules.CADRO],
        }
    )
    return table, len(mapped)


def harmonizer():
    aliases = [(re.compile(a, re.I), name) for a, name in rules.TARGET_ALIASES]

    def harmonize(t):
        t = t.strip().strip(".")
        return next((name for rx, name in aliases if rx.match(t)), t)

    return harmonize


def top_targets(ther, same_study):
    """Individual targets after harmonizing names, counted once per study."""
    harmonize = harmonizer()
    generic = re.compile(rules.NOT_A_TARGET, re.I)
    studies, levels = defaultdict(set), defaultdict(list)
    for _, r in ther.iterrows():
        for t in {harmonize(t) for t in r.targets if not generic.search(t)}:
            studies[t].add(same_study.get(r.pmid, r.pmid))
            levels[t].append(r.level)
    top = pd.DataFrame(
        {
            "target": list(studies),
            "papers": [len(s) for s in studies.values()],
            "tested_in_living_system": [sum(v >= 3 for v in levels[t]) for t in studies],
        }
    )
    return top.sort_values("papers", ascending=False, kind="stable").head(16)


def targets(x, res, same_study):
    td = x["Targets_Drugs"].fillna("")
    by_pmid = dict(zip(td.paper_id.str.strip(), td.target_disease_focus))
    ther = res[res.therapeutic].copy()
    ther["targets"] = ther.pmid.map(lambda p: split(by_pmid.get(p, "")))
    ther = ther[ther.targets.map(len) > 0]
    cadro_table, n_mapped = cadro_shares(ther)
    return cadro_table, top_targets(ther, same_study), n_mapped


def drug_mentions(x):
    dl = x["Drugs_Long"].fillna("")
    status = dl.status.str.split(";").str[0].str.strip().str.lower()
    dl = dl.assign(pmid=dl.paper_id.str.strip(), status=status)
    dl["drug"] = (
        dl.drug_compound.str.replace(r"\s*\(.*?\)\s*", " ", regex=True).str.strip().str.lower()
    )
    return dl


def convergence_table(dl, res, same_study):
    """Approved drugs named by at least three independent repurposing papers."""
    stages = dict(zip(res.pmid, res.stages))
    level = dict(zip(res.pmid, res.level))
    rep = dl[(dl.status == "approved") & dl.pmid.map(lambda p: REPURPOSING in stages[p])]
    rows = []
    for drug, g in rep.groupby("drug"):
        n_studies = len({same_study.get(p, p) for p in g.pmid})
        if n_studies >= 3 and drug not in rules.AD_DRUGS and len(drug) > 2:
            lv = [level[p] for p in set(g.pmid)]
            rows.append(
                {
                    "drug": drug,
                    "papers": n_studies,
                    "tested_in_living_system": sum(v >= 3 for v in lv),
                }
            )
    return pd.DataFrame(rows).sort_values(["papers", "tested_in_living_system"], ascending=False)


def novel_compounds(dl, res):
    therapeutic = set(res.pmid[res.therapeutic])
    novel_ids = set(dl[(dl.status == "novel") & dl.pmid.isin(therapeutic)].pmid)
    novel = res[res.pmid.isin(novel_ids)]
    return {
        "papers naming a novel compound (therapeutic)": len(novel),
        "  novel compound tested in cells": int((novel.level == 3).sum()),
        "  novel compound tested in an animal": int((novel.level == 4).sum()),
        "  novel compound tested in people": int((novel.level == 5).sum()),
    }


def drugs(x, res, same_study):
    dl = drug_mentions(x)
    ratio = round(
        dl.status.isin(["approved", "clinical trial"]).sum() / (dl.status == "novel").sum(), 1
    )
    numbers = {"compound mentions": len(dl), "approved or in trials : novel": ratio}
    dl = dl[dl.pmid.isin(set(res.pmid))]
    numbers.update(novel_compounds(dl, res))
    convergence = convergence_table(dl, res, same_study)
    numbers.update(drug_classes(convergence))
    return convergence, numbers


def drug_classes(convergence):
    """Therapeutic class of each convergent drug, from the hand-assigned list in data/."""
    classes = pd.read_csv(DATA / "repurposing_drug_classes.csv").set_index("drug")["class"]
    counts = convergence.drug.map(classes).value_counts()
    return {
        "convergent drugs (3+ papers)": len(convergence),
        "  acting on the nervous system": int(counts.get("nervous system", 0)),
        "  vascular, metabolic or anti-inflammatory": int(
            sum(counts.get(c, 0) for c in ("vascular", "metabolic", "anti-inflammatory"))
        ),
    }


def keyword_table(res, text, compiled, by_stage=()):
    """Share of papers whose text matches each rule, overall and within stages."""
    hits = text.map(lambda t: set(rules.match(t, compiled)))
    rows = []
    for name, _ in compiled:
        has = hits.map(lambda h: name in h)
        row = {"category": name, "papers": int(has.sum()), "pct": pct(has.sum(), len(res))}
        for stage in by_stage:
            inside = in_stage(res, stage)
            row[stage] = pct((has & inside).sum(), inside.sum())
        rows.append(row)
    return pd.DataFrame(rows), hits


def datasets_table(x, res, N):
    sources = dict(
        zip(x["Data_Resources"].paper_id.str.strip(), x["Data_Resources"].data_sources.fillna(""))
    )
    stages4 = [BIOMARKER, TRIALS, "Target Identification", REPURPOSING]
    text = res.pmid.map(lambda p: sources.get(p, ""))
    datasets, hits = keyword_table(res, text, rules.compile_rules(rules.DATASETS), stages4)
    adni = hits.map(lambda h: "ADNI" in h)
    for y in ["2021", "2025"]:
        N[f"ADNI % of papers {y}"] = pct((adni & (res.year == y)).sum(), (res.year == y).sum())
    human_bio = in_stage(res, BIOMARKER) & (res.level == 5)
    N["biomarker papers with human evidence"] = int(human_bio.sum())
    N["  of which used ADNI"] = int((human_bio & adni).sum())
    return datasets


def modalities_table(res):
    """Biomarker modalities, overall, by year and the share tested in a living system."""
    bio = res[in_stage(res, BIOMARKER)]
    modalities, hits = keyword_table(bio, bio.data_types, rules.compile_rules(rules.MODALITIES))
    for y in ["2021", "2025"]:
        in_year = bio.year == y
        modalities[f"pct_{y}"] = [
            pct((hits[in_year].map(lambda h: n in h)).sum(), in_year.sum())
            for n in modalities.category
        ]
    has = {n: hits.map(lambda h: n in h) for n in modalities.category}
    modalities["living_system_pct"] = [
        pct((bio.level[has[n]] >= 3).sum(), has[n].sum()) for n in modalities.category
    ]
    return modalities


def limitations_table(res):
    stages = [
        "Hit/Lead Discovery / Virtual Screening",
        REPURPOSING,
        "Target Identification",
        TRIALS,
    ]
    table, _ = keyword_table(res, res.limitations, rules.compile_rules(rules.LIMITATIONS), stages)
    return table


def trial_tasks_table(res):
    trial = res[in_stage(res, TRIALS)]
    tasks, _ = keyword_table(trial, trial.one_line_summary, rules.compile_rules(rules.TRIAL_TASKS))
    return tasks


def save_numbers(N):
    """Add these numbers to results/numbers.csv, replacing older values of the same name."""
    numbers = pd.read_csv(RESULTS / "numbers.csv", index_col=0).value
    numbers = numbers[~numbers.index.isin(N)]
    pd.concat([numbers, pd.Series(N, name="value")]).rename_axis("number").to_csv(
        RESULTS / "numbers.csv"
    )
    print()
    for k, v in N.items():
        print(f"{k:45s} {v}")


def main():
    x = load(SHEETS)
    res = research(papers(x))
    same_study = study_ids()
    N = {}

    target_stage = in_stage(res, "Target Identification") | in_stage(res, "Target Validation")
    N["target papers"] = int(target_stage.sum())
    N["target papers tested in a living system"] = int((res[target_stage].level >= 3).sum())
    N["  of which in an animal"] = int((res[target_stage].level == 4).sum())
    cadro_table, top, N["therapeutic papers with a CADRO category"] = targets(x, res, same_study)
    convergence, drug_numbers = drugs(x, res, same_study)
    N.update(drug_numbers)

    tables = {
        "targets_cadro": cadro_table,
        "targets_top": top,
        "repurposing_convergence": convergence,
        "datasets": datasets_table(x, res, N),
        "biomarker_modalities": modalities_table(res),
        "limitations": limitations_table(res),
        "trial_tasks": trial_tasks_table(res),
    }
    for name, table in tables.items():
        table.to_csv(RESULTS / f"{name}.csv", index=False)
        print(f"\n{name}\n{table.to_string(index=False)}")
    save_numbers(N)


if __name__ == "__main__":
    main()
