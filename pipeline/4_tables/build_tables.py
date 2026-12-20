"""Turn the per-paper extraction JSON files into one workbook, one sheet per topic.

Usage: python build_tables.py --json-dir <json folder> --out-dir <tables folder>
"""

import argparse, glob, json, os, sys, csv
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "schema"))
sys.path.insert(0, os.path.join(HERE, "..", "3_extract"))
from schema_v3 import normalize_paper, FIELD_ORDER, ENTRY_KEYS, ENUMS
from validate_json import validate

SEP = "; "


def j(v):
    """flatten a list/dict value into one readable cell"""
    if v is None:
        return ""
    if isinstance(v, list):
        return SEP.join(j(x) for x in v)
    if isinstance(v, dict):
        return SEP.join("%s: %s" % (k, j(x)) for k, x in v.items())
    return str(v)


def load_papers(json_dir):
    papers, bad = [], []
    for p in sorted(glob.glob(os.path.join(json_dir, "*.json"))):
        pid = os.path.splitext(os.path.basename(p))[0].replace("_final", "")
        try:
            raw = json.load(open(p, encoding="utf-8"))
        except Exception as e:
            bad.append((pid, "INVALID JSON: %s" % e))
            continue
        meta = raw.get("_meta", {}) if isinstance(raw, dict) else {}
        d = normalize_paper(raw)
        errs = validate(d)
        papers.append((pid, d, meta, errs))
    return papers, bad


def base(pid, d, meta):
    return {
        "paper_id": pid,
        "year": j(d["A3"]),
        "title": j(d["A1"]),
        "paper_type": j(d["A5"]),
        "source_level": meta.get("source_level", ""),
    }


def wide(papers, cols):
    """cols: list of (header, field-code) ; returns rows"""
    rows = []
    for pid, d, meta, _ in papers:
        r = base(pid, d, meta)
        for h, f in cols:
            r[h] = j(d[f])
        rows.append(r)
    return rows


def long_rows(papers, field, extra_first=None):
    keys = ENTRY_KEYS[field]
    rows = []
    for pid, d, meta, _ in papers:
        items = d.get(field) or []
        for e in items:
            if not isinstance(e, dict):
                continue
            r = base(pid, d, meta)
            for k in keys:
                r[k] = j(e.get(k, ""))
            r["source"] = j(e.get("source", ""))
            r["note"] = j(e.get("note", ""))
            rows.append(r)
    return rows


def is_ph(x):
    return isinstance(x, str) and x.strip().lower().startswith(("not stated", "not applicable"))


LEVELS = {
    "1": "Computational prediction only",
    "2": "External database / literature validation",
    "3": "In vitro validation",
    "4": "In vivo (animal) validation",
    "5": "Clinical validation (human data)",
}


def short(v, n=5):
    """list -> first n items + '(+k more)'; ignores placeholders"""
    if not isinstance(v, list):
        return j(v)
    items = [j(x) for x in v if not is_ph(x)] or ([j(v[0])[:60]] if v else [])
    return SEP.join(items[:n]) + (" (+%d more)" % (len(items) - n) if len(items) > n else "")


def top_metrics(d, n=3):
    rows = []
    for f in ("B7", "E3", "G2", "G1"):
        for e in d.get(f) or []:
            if isinstance(e, dict):
                val = e.get("exact_value") or e.get("proposed_value") or ""
                if val and not is_ph(val):
                    nm = (
                        e.get("metric_name")
                        or e.get("outcome_metric")
                        or e.get("metric_outcome")
                        or ""
                    )
                    rows.append(
                        "%s: %s %s"
                        % (
                            nm,
                            val,
                            e.get("unit", "") if e.get("unit") not in (None, "Not stated") else "",
                        )
                    )
        if len(rows) >= n:
            break
    return SEP.join(r.strip() for r in rows[:n])


def master(papers, meta_df=None):
    rows = []
    for pid, d, meta, _ in papers:
        r = {
            "paper_id": pid,
            "year": j(d["A3"]),
            "title": j(d["A1"]),
            "journal": j(d["A4"]),
            "paper_type": j(d["A5"]),
            "source_level": meta.get("source_level", ""),
        }
        if meta_df is not None and pid in meta_df.index:
            for c in ("Category", "Type", "DOI"):
                if c in meta_df.columns:
                    r[c.lower()] = meta_df.loc[pid, c]
        r.update(
            {
                "study_design": j(d["A6"]),
                "drug_dev_stage": j(d["C1"]),
                "disease_scope": j(d["C6"]),
                "ai_methods": short(d["B1"]),
                "ai_task": short(d["B2"], 3),
                "model_inputs": short(d["B3"], 3),
                "target": short(d["C2"], 3),
                "drugs_compounds": short(d["C3"], 5),
                "n_drugs": (
                    sum(1 for x in d["C3"] if not is_ph(x)) if isinstance(d["C3"], list) else ""
                ),
                "docking": d["C7"].get("used", ""),
                "network_pharmacology": d["C8"].get("used", ""),
                "datasets": short(d["D1"], 4),
                "data_types": short(d["D2"], 3),
                "data_origin": j(d["D4"]),
                "validation_level": (
                    d["E1"].get("highest_validation_level")
                    if not is_ph(d["E1"].get("highest_validation_level"))
                    else LEVELS.get(
                        str(d["E1"].get("score")), d["E1"].get("highest_validation_level", "")
                    )
                ),
                "validation_score": d["E1"].get("score", ""),
                "key_numbers": top_metrics(d),
                "compared_with": short(d["B8"], 2),
                "limitations": short(d["F3"], 3),
                "future_work": short(d["F4"], 3),
                "review_section": d["F1"].get("primary_section", ""),
                "relevance_F5": d["F5"].get("score", ""),
                "cite_priority": d["F6"].get("priority", ""),
                "needs_full_text": d["F7"].get("decision", ""),
                "numeric_evidence_G3": d["G3"].get("score", ""),
                "one_line_summary": j(d["F2"]),
            }
        )
        rows.append(r)
    return rows


def build(papers, meta_df=None):
    T = {}
    T["Master_Comparison"] = master(papers, meta_df)

    ov = []
    for pid, d, meta, _ in papers:
        r = base(pid, d, meta)
        r.update(
            {
                "authors": j(d["A2"]),
                "journal": j(d["A4"]),
                "study_design": j(d["A6"]),
                "disease_scope": j(d["C6"]),
                "drug_dev_stage": j(d["C1"]),
                "primary_section": d["F1"].get("primary_section", ""),
                "relevance_score": d["F5"].get("score", ""),
                "cite_priority": d["F6"].get("priority", ""),
                "full_text_needed": d["F7"].get("decision", ""),
                "numeric_richness_G3": d["G3"].get("score", ""),
                "summary": j(d["F2"]),
            }
        )
        ov.append(r)
    T["Overview"] = ov

    T["AI_Methods"] = wide(
        papers,
        [
            ("ai_models_algorithms", "B1"),
            ("purpose", "B2"),
            ("inputs", "B3"),
            ("outputs", "B4"),
            ("ml_validation_strategy", "B6"),
            ("comparison_to_other_methods", "B8"),
            ("software_tools", "B9"),
            ("explainability", "B10"),
        ],
    )
    T["Training_Data_Long"] = long_rows(papers, "B5")

    def family(m):
        """Group a free-text B1 method name into a readable family."""
        t = (m or "").lower()
        K = lambda *ks: any(k in t for k in ks)
        if "no ai method" in t:
            return "No AI at this stage"
        if not t or t in ("not stated", "not applicable"):
            return "Not stated"
        if K("knowledge graph", "network embedding", "node2vec", "deepwalk", "metapath"):
            return "Knowledge graph / embedding"
        if K(
            "large language",
            "llm",
            "gpt",
            "bert",
            "transformer",
            "chatgpt",
            "claude",
            "llama",
            "mistral",
            "qwen",
            "deepseek",
            "gemini",
            "chemcrow",
            "druggen",
            "progen",
            "agentic",
            " o3",
            "o3 ",
            " o1",
            "reasoning-focused",
        ):
            return "Transformer / LLM"
        if K(
            "esm-",
            "esm2",
            "uni-mol",
            "unimol",
            "alphafold",
            "rosettafold",
            "chemberta",
            "molformer",
            "pretrained",
            "pre-trained",
            "foundation model",
            "protein language model",
        ):
            return "Pretrained / foundation model"
        if K(
            "gan",
            "adversarial",
            "variational auto",
            "vae",
            "diffusion",
            "generative",
            "normalizing flow",
        ):
            return "Generative model"
        if K("reinforcement", "q-learning", "policy grad", "actor-critic", "bandit"):
            return "Reinforcement learning"
        if "graph" in t or K(
            "gnn",
            "gcn",
            "gat ",
            "sagpool",
            "message passing",
            "neighbourhood aggregation",
            "neighborhood aggregation",
        ):
            return "Graph neural network"
        if K("lstm", "gru", "recurrent", "seq2seq"):
            return "Recurrent network"
        if K(
            "cnn",
            "convolutional",
            "resnet",
            "u-net",
            "unet",
            "vgg",
            "inception",
            "densenet",
            "efficientnet",
        ):
            return "Convolutional network"
        if K("attention", "pooling", "state-space", "state space", "mamba"):
            return "Attention / other architecture"
        if K(
            "random forest",
            "xgboost",
            "gradient boost",
            "lightgbm",
            "catboost",
            "decision tree",
            "extra tree",
            "extratree",
            "adaboost",
            "ensemble",
            "stacking",
            "voting",
            "bagging",
            "boosting",
        ):
            return "Tree ensemble / ensemble"
        if K("svm", "support vector"):
            return "SVM"
        if K(
            "k-means",
            "clustering",
            "hierarchical clust",
            "pca",
            "t-sne",
            "umap",
            "dimensionality reduction",
            "nmf",
            "matrix factoriz",
            "read-across",
            "similarity-based",
            "euclidean distance",
            "cosine similarit",
        ):
            return "Clustering / similarity"
        if K(
            "naive bayes",
            "gaussiannb",
            "bernoullinb",
            "multinomialnb",
            "bayes",
            "logistic regress",
            "linear regress",
            "k-nearest",
            "knn",
            "lasso",
            "ridge",
            "elastic net",
            "partial least",
            "gaussian process",
            "random walk",
            "regularized least squares",
            "discriminant",
            "glm",
            "cox regress",
            "survival model",
        ):
            return "Classical statistical ML"
        if K("natural language", "nlp", "text mining", "named entity", "word2vec", "topic model"):
            return "NLP (non-LLM)"
        if K(
            "genetic algorithm",
            "evolutionary",
            "particle swarm",
            "simulated annealing",
            "differential evolution",
            "ant colony",
            "bayesian optim",
            "hyperparameter",
            "scikit-optimize",
            "grid search",
            "random search",
            "optuna",
        ):
            return "Optimisation / search"
        if K(
            "multi-task",
            "transfer learning",
            "federated",
            "automl",
            "meta-learning",
            "self-supervised",
            "contrastive",
        ):
            return "Training strategy"
        if K(
            "neural network",
            "deep learning",
            "deep neural",
            "mlp",
            "perceptron",
            "autoencoder",
            "feedforward",
            "-net",
            "net)",
            "deep ",
        ) or t.startswith("deep"):
            return "Other neural network"
        return "Other / named model"

    LEGAL = set(ENUMS["C1b.ai_method_family"])

    def fam_of(r):
        f = (r.get("ai_method_family") or "").strip()
        return f if f in LEGAL else family(r.get("ai_method"))

    c1b_long = long_rows(papers, "C1b")
    for r in c1b_long:
        r["ai_method_family"] = fam_of(r)
    T["Stage_x_AI_Method_Long"] = c1b_long

    pairs = {}
    for pid, d, meta, _ in papers:
        for e in d.get("C1b") or []:
            if isinstance(e, dict) and e.get("stage"):
                pairs.setdefault(e["stage"], {}).setdefault(fam_of(e), set()).add(pid)
    if pairs:
        meths = sorted({m for v in pairs.values() for m in v})

        tot = {m: sum(len(pairs[st].get(m, ())) for st in pairs) for m in meths}
        meths = sorted(meths, key=lambda m: (-tot[m], m))
        xt = []
        for st in sorted(pairs):
            row = {
                "drug_dev_stage": st,
                "papers_at_this_stage": len(set().union(*pairs[st].values())),
            }
            for m in meths:
                row[m] = len(pairs[st].get(m, ()))
            xt.append(row)
        T["Stage_x_AI_Method_Crosstab"] = xt

    T["Targets_Drugs"] = wide(
        papers,
        [
            ("target_disease_focus", "C2"),
            ("drugs_compounds", "C3"),
            ("mechanisms_pathways", "C5"),
            ("structure_based_modeling", "C7"),
            ("network_pharmacology", "C8"),
        ],
    )
    T["Drugs_Long"] = long_rows(papers, "C4")

    T["Data_Resources"] = wide(
        papers, [("data_sources", "D1"), ("data_types", "D2"), ("data_origin", "D4")]
    )
    T["Dataset_Sizes_Long"] = long_rows(papers, "D3")

    val = []
    for pid, d, meta, _ in papers:
        r = base(pid, d, meta)
        r.update(
            {
                "validation_score_E1": d["E1"].get("score", ""),
                "highest_validation_level": d["E1"].get("highest_validation_level", ""),
                "justification": d["E1"].get("justification", ""),
                "validation_assays": j(d["E2"]),
                "animal_models": j(d["E4"]),
                "cell_models": j(d["E5"]),
            }
        )
        val.append(r)
    T["Experimental_Validation"] = val
    T["Validation_Results_Long"] = long_rows(papers, "E3")

    T["AI_Performance_Long"] = long_rows(papers, "B7")
    T["Comparisons_Long"] = long_rows(papers, "G2")
    T["Numerical_Results_Long"] = long_rows(papers, "G1")

    T["Limitations_Future"] = wide(papers, [("limitations", "F3"), ("future_directions", "F4")])

    rev = []
    for pid, d, meta, _ in papers:
        if d["A5"] in ("Review", "Systematic Review", "Meta-Analysis"):
            r = base(pid, d, meta)
            r.update(
                {
                    "review_type": j(d["R1"]),
                    "databases": j(d["R2"]),
                    "search_scope": j(d["R3"]),
                    "counts_summary": j(d["R4"]),
                    "key_findings": j(d["R5"]),
                    "gaps": j(d["R6"]),
                }
            )
            rev.append(r)
    T["Review_Papers"] = rev
    T["Review_Counts_Long"] = [
        dict(base(pid, d, meta), **{k: j(e.get(k, "")) for k in ENTRY_KEYS["R4"]})
        for pid, d, meta, _ in papers
        for e in (d.get("R4") or [])
        if isinstance(e, dict)
    ]

    T["Section_Map"] = [
        dict(
            base(pid, d, meta),
            primary_section=d["F1"].get("primary_section", ""),
            secondary_sections=j(d["F1"].get("secondary_sections", [])),
        )
        for pid, d, meta, _ in papers
    ]

    counts = []

    def cnt(label, values):
        for k, n in Counter(values).most_common():
            counts.append({"table": label, "value": k, "n_papers": n})

    cnt("paper_type", [d["A5"] for _, d, _, _ in papers])
    cnt("study_design", [x for _, d, _, _ in papers for x in (d["A6"] or [])])
    cnt("drug_dev_stage", [x for _, d, _, _ in papers for x in (d["C1"] or [])])
    cnt("disease_scope", [d["C6"] for _, d, _, _ in papers])
    cnt("primary_section", [d["F1"].get("primary_section") for _, d, _, _ in papers])
    cnt("validation_score", [d["E1"].get("score") for _, d, _, _ in papers])
    cnt("cite_priority", [d["F6"].get("priority") for _, d, _, _ in papers])
    cnt("year", [d["A3"] for _, d, _, _ in papers])
    T["Summary_Counts"] = counts

    qc = []
    for pid, d, meta, errs in papers:
        fig = sum(
            1
            for f in ("B5", "B7", "D3", "E3", "G1", "G2", "R4")
            for e in (d.get(f) or [])
            if isinstance(e, dict) and e.get("source")
        )
        qc.append(
            {
                "paper_id": pid,
                "source_level": meta.get("source_level", ""),
                "schema_problems": len(errs),
                "problems": " | ".join(errs[:5]),
                "figure_sourced_entries": fig,
                "G3_score": d["G3"].get("score", ""),
                "F7_decision": d["F7"].get("decision", ""),
            }
        )
    T["QC_Flags"] = qc

    _recs = []
    for _pid, _d, _meta, _errs in papers:
        _r = dict(_d)
        _r["_meta"] = _meta or {}
        if not _r.get("A2"):
            _r["A2"] = _pid
        _recs.append(_r)

    T["Q1_Success_By_Stage"] = q1_success_by_stage(_recs)
    T["Q2_Trend_By_Year"] = q2_trend_by_year(_recs)
    T["Q3_Method_By_Stage"] = q3_method_by_stage(_recs)
    T["Q4_Method_By_Year"] = q4_method_by_year(_recs)
    T["Stage_Matrix"] = stage_matrix(_recs)
    T["Papers_Plain_English"] = papers_plain_english(_recs)
    T["Type_Mismatches"] = type_mismatches(_recs, meta_df)
    T["Missing_Numbers"] = missing_numbers(_recs)

    return T


STAGE_ABBR = {
    "Target Identification": "Target ID",
    "Target Validation": "Target Valid.",
    "Hit/Lead Discovery / Virtual Screening": "Hit/Lead Disc. (VS)",
    "Lead Optimization": "Lead Optim.",
    "De Novo Drug Design": "De Novo Design",
    "Drug Repurposing / Repositioning": "Repurposing",
    "ADMET / Toxicity / BBB Prediction": "ADMET/Tox/BBB",
    "Biomarker Discovery": "Biomarker Disc.",
    "Clinical Trial Design / Optimization": "Clinical Trial Opt.",
    "Combination Therapy Design": "Combination Therapy",
    "Full Pipeline / Multiple Stages": "Full Pipeline",
}
REVIEWISH = {"Review", "Systematic Review", "Meta-Analysis"}
SENTINELS = {"not stated", "none", "n/a", "not applicable"}


def _e1(p):
    """E1 as an int, or None when it is 'Not applicable'."""
    try:
        return int((p.get("E1") or {}).get("score"))
    except (TypeError, ValueError):
        return None


def _year(p):
    try:
        return int(str(p.get("A3"))[:4])
    except (TypeError, ValueError):
        return None


def _stages(p):
    return [STAGE_ABBR[s] for s in (p.get("C1") or []) if s in STAGE_ABBR]


def _is_primary(p):
    """Q1/Q2 count PRIMARY RESEARCH ONLY. One Perspective (39195562) carries a
    numeric E1 across 6 stages; the original tables excluded it and so do we."""
    return p.get("A5") == "Primary Research"


def _families(p):
    """Readable AI-method families for a paper, from C1b (the model's own
    labels). Replaces the lost B1 keyword classifier."""
    fams = []
    for r in p.get("C1b") or []:
        if not isinstance(r, dict):
            continue
        f = (r.get("ai_method_family") or "").strip()
        if f and f.lower() not in SENTINELS and f not in fams:
            fams.append(f)
    return fams


def q1_success_by_stage(papers):
    import statistics, collections

    acc = collections.defaultdict(list)
    for p in papers:
        v = _e1(p)
        if v is None or not _is_primary(p):
            continue
        for s in set(_stages(p)):
            acc[s].append(v)
    rows = []
    for s, vals in acc.items():
        n = len(vals)
        d = collections.Counter(vals)
        wet = d[3] + d[4] + d[5]
        rows.append(
            {
                "stage": s,
                "n_primary_papers": n,
                "mean_validation_E1": round(statistics.mean(vals), 2),
                "computational_only_E1_1": d[1],
                "external_lit_E1_2": d[2],
                "in_vitro_E1_3": d[3],
                "in_vivo_E1_4": d[4],
                "clinical_E1_5": d[5],
                "reached_wet_lab_E1_3plus": wet,
                "pct_reached_wet_lab": round(100 * wet / n),
                "reliable": "yes" if n > 5 else "LOW n - interpret with caution",
            }
        )

    rows.sort(key=lambda r: (-r["pct_reached_wet_lab"], r["n_primary_papers"]))
    return rows


def q2_trend_by_year(papers):
    import statistics, collections

    by = collections.defaultdict(list)
    for p in papers:
        y = _year(p)
        if y:
            by[y].append(p)
    latest = max(by) if by else None
    rows = []
    for y in sorted(by):
        ps = by[y]
        pri = [p for p in ps if _is_primary(p)]
        vals = [v for v in (_e1(p) for p in pri) if v is not None]
        wet = sum(1 for v in vals if v >= 3)

        def pct(full_stage):

            if not pri:
                return 0
            return round(100 * sum(1 for p in pri if full_stage in (p.get("C1") or [])) / len(pri))

        rows.append(
            {
                "year": y,
                "papers_total": len(ps),
                "reviews": sum(1 for p in ps if p.get("A5") in REVIEWISH),
                "primary": len(pri),
                "mean_validation_E1": round(statistics.mean(vals), 2) if vals else "",
                "pct_reached_wet_lab": round(100 * wet / len(vals)) if vals else "",
                "pct_virtual_screening": pct("Hit/Lead Discovery / Virtual Screening"),
                "pct_repurposing": pct("Drug Repurposing / Repositioning"),
                "pct_target_id": pct("Target Identification"),
                "note": "partial year - search cutoff" if y == latest else "",
            }
        )
    return rows


def q3_method_by_stage(papers):
    """Stages down, C1b method families across. Counts PAPERS, not pairs."""
    import collections

    fam_tot = collections.Counter()
    at = collections.Counter()
    cell = collections.Counter()
    for p in papers:
        if not _is_primary(p):
            continue
        fams = _families(p)
        for s in set(_stages(p)):
            at[s] += 1
            for f in fams:
                cell[(s, f)] += 1
                fam_tot[f] += 1
    fams = [f for f, _ in fam_tot.most_common()]
    rows = []
    for s, _ in at.most_common():
        r = {"stage": s, "papers_at_stage": at[s]}
        r.update({f: cell[(s, f)] for f in fams})
        rows.append(r)
    return rows


def q4_method_by_year(papers):
    """Year down, C1b method families across, as a PERCENTAGE of that year's
    primary papers (the original sheet printed percentages, not counts)."""
    import collections

    by = collections.defaultdict(list)
    for p in papers:
        y = _year(p)
        if y and _is_primary(p):
            by[y].append(p)
    fam_tot = collections.Counter()
    for ps in by.values():
        for p in ps:
            for f in _families(p):
                fam_tot[f] += 1
    fams = [f for f, _ in fam_tot.most_common()]
    rows = []
    for y in sorted(by):
        ps = by[y]
        r = {"year": y, "primary_papers": len(ps)}
        for f in fams:
            r[f] = round(100 * sum(1 for p in ps if f in _families(p)) / len(ps))
        rows.append(r)
    return rows


def stage_matrix(papers):
    rows = []
    for p in sorted(papers, key=lambda d: (_year(d) or 0, d.get("A2") or "")):
        st = set(_stages(p))
        r = {
            "paper_id": p.get("A2"),
            "year": p.get("A3"),
            "paper_type": p.get("A5"),
            "title": p.get("A1"),
            "ai_method_families": "; ".join(_families(p)),
            "validation_level_E1": (p.get("E1") or {}).get("score"),
            "relevance_F5": (p.get("F5") or {}).get("score"),
            "cite_priority": (p.get("F6") or {}).get("priority"),
            "n_stages": len(p.get("C1b") or []),
        }
        for full, ab in STAGE_ABBR.items():
            r[ab] = "Yes" if ab in st else ""
        rows.append(r)
    return rows


PLAIN_STAGE = {
    "Target Identification": "Finding new drug targets",
    "Target Validation": "Confirming a drug target matters",
    "Hit/Lead Discovery / Virtual Screening": "Searching for candidate molecules",
    "Lead Optimization": "Improving a candidate molecule",
    "De Novo Drug Design": "Designing new molecules from scratch",
    "Drug Repurposing / Repositioning": "Repurposing existing drugs",
    "ADMET / Toxicity / BBB Prediction": "Predicting safety and absorption",
    "Biomarker Discovery": "Finding biomarkers",
    "Clinical Trial Design / Optimization": "Designing clinical trials",
    "Combination Therapy Design": "Designing drug combinations",
    "Full Pipeline / Multiple Stages": "Several stages at once",
}
PLAIN_E1 = {
    "1": "Computer predictions only",
    "2": "Checked against published studies",
    "3": "Tested in cells (in vitro)",
    "4": "Tested in animals (in vivo)",
    "5": "Tested in people (clinical)",
    "Not applicable": "Review paper - no experiments of its own",
}


def papers_plain_english(papers):
    rows = []
    for p in sorted(papers, key=lambda d: (_year(d) or 0, d.get("A2") or "")):
        st = [PLAIN_STAGE.get(s, s) for s in (p.get("C1") or []) if str(s).lower() not in SENTINELS]
        e1 = str((p.get("E1") or {}).get("score"))
        rows.append(
            {
                "PMID": p.get("A2"),
                "Year": p.get("A3"),
                "Paper type": p.get("A5"),
                "Title": p.get("A1"),
                "What the AI was used for": " | ".join(st) or "Not stated",
                "Kind of AI used": " + ".join(_families(p)) or "Not stated",
                "How far it was tested": PLAIN_E1.get(e1, e1),
                "Worth citing?": (p.get("F6") or {}).get("priority"),
            }
        )
    return rows


def type_mismatches(papers, meta_df):
    """papers.xlsx lists a COARSE type (Primary Study / Review). Commentary and
    Perspective count as Primary Study, not Review."""
    if meta_df is None:
        return []
    tcol = next((c for c in meta_df.columns if c.lower() == "type"), None)
    if tcol is None:
        return []
    rows = []
    for p in papers:
        pid = str(p.get("A2"))
        if pid not in meta_df.index:
            continue
        listed = str(meta_df.loc[pid, tcol]).strip()
        got = str(p.get("A5")).strip()
        if ("Review" if got in REVIEWISH else "Primary Study") != listed:
            rows.append(
                {
                    "pmid": pid,
                    "listed_type": listed,
                    "extracted_A5": got,
                    "source_level": (p.get("_meta") or {}).get("source_level"),
                    "title": p.get("A1"),
                }
            )
    return rows


def missing_numbers(papers):
    """G3's list of numbers the paper should have printed but did not.
    Sentinels ('Not stated') are skipped."""
    rows = []
    for p in papers:
        g3 = p.get("G3") or {}
        for item in g3.get("important_numerical_information_missing") or []:
            if str(item).strip().lower() in SENTINELS:
                continue
            rows.append(
                {
                    "pmid": p.get("A2"),
                    "source_level": (p.get("_meta") or {}).get("source_level"),
                    "G3_score": g3.get("score"),
                    "missing_item": item,
                    "title": p.get("A1"),
                }
            )
    return rows


def write(T, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    wb.remove(wb.active)
    hdr_fill = PatternFill("solid", fgColor="1F3864")
    for name, rows in T.items():
        if not rows:
            rows = [{"info": "no rows"}]
        cols = list(rows[0].keys())
        for r in rows:
            for k in r:
                if k not in cols:
                    cols.append(k)
        ws = wb.create_sheet(name[:31])
        ws.append(cols)
        for r in rows:
            ws.append([("" if r.get(c) is None else r.get(c)) for c in cols])
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = hdr_fill
            c.alignment = Alignment(wrap_text=True, vertical="center")
        for i, c in enumerate(cols, 1):
            mx = max([len(str(c))] + [len(str(r.get(c, ""))) for r in rows[:200]])
            ws.column_dimensions[get_column_letter(i)].width = min(max(10, mx + 2), 60)
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "C2"
        ws.auto_filter.ref = ws.dimensions
        with open(os.path.join(out_dir, name + ".csv"), "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for r in rows:
                w.writerow({c: r.get(c, "") for c in cols})
    path = os.path.join(out_dir, "AI_Drug_Dev_Tables.xlsx")
    wb.save(path)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json-dir", required=True)
    ap.add_argument("--out-dir", default="tables")
    ap.add_argument(
        "--meta", help="optional Excel with PMID + Category/DOI columns to add to the master table"
    )
    a = ap.parse_args()
    papers, bad = load_papers(a.json_dir)
    if not papers:
        sys.exit("no valid JSONs found in %s" % a.json_dir)
    meta_df = None
    if a.meta:
        import pandas as pd

        meta_df = pd.read_excel(a.meta)
        meta_df["PMID"] = meta_df["PMID"].astype(str).str.replace(r"\.0$", "", regex=True)
        meta_df = meta_df.set_index("PMID")
    T = build(papers, meta_df)
    p = write(T, a.out_dir)
    print("papers: %d  (unreadable: %d)" % (len(papers), len(bad)))
    for n, r in T.items():
        print("  %-26s %5d rows" % (n, len(r)))
    for pid, m in bad:
        print("SKIPPED", pid, m)
    print("wrote", p)


if __name__ == "__main__":
    main()
