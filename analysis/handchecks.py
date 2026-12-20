"""Hand checks of the extracted record and of the keyword rules (S4.9 and S4.10).

Each check was scored blind: the rater's sheet was complete before the model's answers or
the rules' answers were opened. The model's answers come from the extraction records.
"""

import math

import numpy as np
import pandas as pd

from common import DATA, RESULTS, STAGES, extraction_records

CHECKS = DATA / "hand_checks"
NO_STAGE = "none (not drug development)"


def wilson(k, n, z=1.96):
    """95% Wilson interval for k successes out of n."""
    p, d = k / n, 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(float(centre - half), 2), round(float(centre + half), 2)


def model_answers():
    rows = {}
    for pmid, r in extraction_records().items():
        e1 = r.get("E1") or {}
        rows[pmid] = {
            "level": int(str(e1.get("score"))[0]) if str(e1.get("score"))[:1].isdigit() else None,
            "stages": [s for s in r.get("C1") or [] if s in STAGES],
            "paper_type": str(r.get("A5", "")).strip(),
        }
    return rows


def binary_scores(human, model):
    """Precision, recall, F1 and accuracy of the model's living-system call."""
    tp = sum(h and m for h, m in zip(human, model))
    fp = sum(m and not h for h, m in zip(human, model))
    fn = sum(h and not m for h, m in zip(human, model))
    n, agree = len(human), sum(h == m for h, m in zip(human, model))
    precision, recall = tp / (tp + fp), tp / (tp + fn)
    return {
        "agree": f"{agree} of {n}",
        "precision": round(precision, 2),
        "recall": round(recall, 2),
        "f1": round(2 * precision * recall / (precision + recall), 2),
        "accuracy": round(agree / n, 2),
        "ci": wilson(agree, n),
    }


def counts(human, model):
    """Model-yes papers a rater confirmed, and model-no papers a rater found tested."""
    yes = [h for h, m in zip(human, model) if m]
    no = [h for h, m in zip(human, model) if not m]
    return sum(yes), len(yes), sum(no), len(no)


def corrected_share(samples, tested, papers, draws=200_000, seed=1):
    """Share of papers tested in a living system after allowing for the model's errors.

    share = p * (confirmed among model-yes) + (1 - p) * (tested among model-no), where p is
    the recorded share. Both hand-check samples are random within the model's yes and no
    groups, so their rates can be combined. The 95% interval comes from Jeffreys beta draws
    for p and for both rates.
    """
    cy, ny, tn, nn = (sum(s[i] for s in samples) for i in range(4))
    rng = np.random.default_rng(seed)
    p = rng.beta(tested + 0.5, papers - tested + 0.5, draws)
    share = p * rng.beta(cy + 0.5, ny - cy + 0.5, draws) + (1 - p) * rng.beta(
        tn + 0.5, nn - tn + 0.5, draws
    )
    point = tested / papers * cy / ny + (1 - tested / papers) * tn / nn
    lo, hi = np.percentile(share, [2.5, 97.5])
    return f"{cy}/{ny}", f"{tn}/{nn}", round(100 * point, 1), round(100 * lo, 1), round(100 * hi, 1)


def sample1(model):
    """First rater: 20 included papers (Y/N/? and one stage number) and 10 rejected ones."""
    s = pd.read_csv(CHECKS / "sample1_sa.csv", dtype=str)
    inc, exc = s[s.card.str.startswith("A")], s[s.card.str.startswith("B")]
    scored = inc[inc.living_system.isin(["Y", "N"])]
    human = (scored.living_system == "Y").tolist()
    calls = [model[p]["level"] >= 3 for p in scored.pmid]
    number = inc.stage_number.astype(int)
    stage_ok = [
        n > 0 and STAGES_BY_NUMBER[n] in model[p]["stages"] for n, p in zip(number, inc.pmid)
    ]
    correct = (exc.should_include == "N").sum()
    SUMMARY["cards"] = counts(human, calls)
    print("first sample:", binary_scores(human, calls))
    print(f"  stage interval: {wilson(sum(stage_ok), len(inc))}")
    print(f"  stage agrees: {sum(stage_ok)} of {len(inc)}; no stage: {(number == 0).sum()}")
    placed = [(n, p) for n, p in zip(number, inc.pmid) if n > 0]
    none_bio = sum("Biomarker Discovery" in model[p]["stages"] for n, p in zip(number, inc.pmid) if n == 0)
    STAGE_ROWS.append(("cards", f"{sum(stage_ok)} of {len(inc)}", int((number == 0).sum()), none_bio,
                       len(placed), sum(STAGES_BY_NUMBER[n] in model[p]["stages"] for n, p in placed)))
    print(f"  rejections confirmed: {correct} of {len(exc)}, interval {wilson(correct, len(exc))}")


# the stage numbers printed on the first sample's cards
STAGES_BY_NUMBER = {
    1: "Target Identification",
    2: "Target Validation",
    3: "Hit/Lead Discovery / Virtual Screening",
    4: "Lead Optimization",
    5: "De Novo Drug Design",
    6: "ADMET / Toxicity / BBB Prediction",
    7: "Drug Repurposing / Repositioning",
    8: "Biomarker Discovery",
    9: "Clinical Trial Design / Optimization",
    10: "Combination Therapy Design",
    11: "Full Pipeline / Multiple Stages",
}


def stage_set(value):
    return {s.strip().lower() for s in str(value).split(";") if s.strip() and value == value}


def sample2(model):
    """Second rater: 25 papers, level 1-5, stages and paper type; plus the first pass."""
    s = pd.read_csv(CHECKS / "sample2_gs.csv", dtype=str)
    first = pd.read_csv(CHECKS / "sample2_gs_first_pass.csv", dtype=str)
    human, ours = s.level.astype(int), s.pmid.map(lambda p: model[p]["level"])
    print("second sample:", binary_scores((human >= 3).tolist(), (ours >= 3).tolist()))
    SUMMARY["full"] = counts((human >= 3).tolist(), (ours >= 3).tolist())
    before = first.level.astype(int) >= 3
    print(f"  living-system accuracy before correction: {((before) == (ours >= 3)).mean():.2f}")
    within_one = ((human - ours).abs() <= 1).sum()
    print(f"  level exact: {(human == ours).sum()} of 25; within one: {within_one}")
    theirs = s.pmid.map(lambda p: {x.lower() for x in model[p]["stages"]})
    same = sum(stage_set(a) == b for a, b in zip(s.stages, theirs))
    none = s.stages.map(lambda v: NO_STAGE in stage_set(v)).sum()
    print(f"  stages exact: {same} of 25, interval {wilson(same, 25)}; no stage: {none}")
    pairs = [(stage_set(a), b) for a, b in zip(s.stages, theirs)]
    placed = [(a, b) for a, b in pairs if NO_STAGE not in a]
    none_bio = sum("biomarker discovery" in b for a, b in pairs if NO_STAGE in a)
    shared = sum(bool(a & b) for a, b in placed)
    STAGE_ROWS.append(("full reading", f"{same} of 25", int(none), none_bio, len(placed), shared))
    differ = [(a, b) for a, b in placed if a != b]
    print(f"  placed in a stage: {len(placed)}, a stage in common: {shared}; not exact: "
          f"rater listed more {sum(b < a for a, b in differ)}, model listed more "
          f"{sum(a < b for a, b in differ)}, a stage differs {sum(not (a < b or b < a) for a, b in differ)}")
    fixes = pd.read_csv(CHECKS / "sample2_gs_corrections.csv", dtype=str)
    typed = s.set_index("pmid").stages.copy()
    for f in fixes[fixes.field == "stages"].itertuples():
        typed[f.pmid] = f.as_typed
    before = sum(bool(stage_set(typed[p]) & b) for p, b in zip(s.pmid, theirs)
                 if NO_STAGE not in stage_set(typed[p]))
    print(f"  corrected after scoring (spelling only): {len(fixes)}; as typed: a stage in common "
          f"{before} of {len(placed)}")
    types = s.pmid.map(lambda p: model[p]["paper_type"].lower())
    print(f"  paper type agrees: {(s.paper_type.str.strip().str.lower() == types).sum()} of 25")


def kappa(a, b):
    """Cohen's kappa for two lists of labels."""
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in set(a) | set(b))
    return round((po - pe) / (1 - pe), 2) if pe < 1 else float("nan")


def interrater(model):
    """Two raters on the same 25 papers: G.S. (sample2_gs.csv) and S.A. (sample2_sa.csv).

    Both read each paper in full, blind to the model and to each other. Agreement between
    the raters shows how hard each judgment is for people; each rater is also compared with
    the model on the same papers.
    """
    path = CHECKS / "sample2_sa.csv"
    if not path.exists():
        print("inter-rater: waiting for sample2_sa.csv")
        return
    gs = pd.read_csv(CHECKS / "sample2_gs.csv", dtype=str).set_index("pmid")
    sa = pd.read_csv(path, dtype=str).set_index("pmid").loc[gs.index]
    lg, ls = gs.level.astype(int).tolist(), sa.level.astype(int).tolist()
    lm = [model[p]["level"] for p in gs.index]
    yes = lambda v: [x >= 3 for x in v]
    rows = []
    for name, a, b in [
        ("living system: G.S. vs S.A.", yes(lg), yes(ls)),
        ("living system: S.A. vs model", yes(ls), yes(lm)),
        ("living system: G.S. vs model", yes(lg), yes(lm)),
        ("level 1-5: G.S. vs S.A.", lg, ls),
        ("stages exact: G.S. vs S.A.", [frozenset(stage_set(v)) for v in gs.stages],
         [frozenset(stage_set(v)) for v in sa.stages]),
    ]:
        agree = sum(x == y for x, y in zip(a, b))
        rows.append((name, f"{agree} of {len(a)}", wilson(agree, len(a)), kappa(list(a), list(b))))
    out = pd.DataFrame(rows, columns=["comparison", "agree", "interval", "kappa"])
    out.to_csv(RESULTS / "interrater.csv", index=False)
    print(out.to_string(index=False))
    both = [p for p, a, b in zip(gs.index, yes(lg), yes(ls)) if a != b]
    print("  raters disagree on living system:", both)


def level5():
    labels = pd.read_csv(CHECKS / "level5_40_gs.csv", dtype=str).label.value_counts()
    print("level 5, 40 papers:", labels.to_dict())


def cadro():
    verdict = pd.read_csv(CHECKS / "cadro_rule_30.csv", dtype=str).verdict.str.strip().str.upper()
    ok = (verdict == "Y").sum()
    print(f"CADRO rule correct: {ok} of {len(verdict)}, interval {wilson(ok, len(verdict))}")


def cited_examples():
    c = pd.read_csv(CHECKS / "cited_examples_47_sa.csv", dtype=str)
    held = (c.model_level.str[0] == c.reader_level.str[0]).sum()
    novel = c[c.why_listed.str.contains("novel compound", case=False)]
    print(
        f"cited examples: level held {held} of {len(c)}; not supported {(c.confirmed == 'N').sum()}"
    )
    confirmed = (novel.confirmed == "Y").sum()
    print(f"  flagged novel compound in animals: {len(novel)}, confirmed {confirmed}")


def keyword_rules():
    """Precision and recall of the keyword rules against a blind reading (Table S4.4)."""
    k = pd.read_csv(CHECKS / "keyword_rules_30.csv", dtype=str).fillna("0")
    rows = []
    for field, g in k.groupby("field", sort=False):
        rater = g.rater.map(lambda v: set(v.split()) - {"0"})
        rules = g.rules.map(lambda v: set(v.split()) - {"0"})
        tp = sum(len(a & b) for a, b in zip(rater, rules))
        rows.append(
            {
                "field": field,
                "exact": f"{(rater == rules).sum()}/{len(g)}",
                "precision": f"{tp}/{sum(map(len, rules))}",
                "recall": f"{tp}/{sum(map(len, rater))}",
            }
        )
    print(pd.DataFrame(rows).to_string(index=False))


SUMMARY = {}
STAGE_ROWS = []


def corrected():
    """The recorded living-system share corrected for the errors both hand checks found."""
    n = pd.read_csv(RESULTS / "numbers.csv").set_index("number").value
    tested, papers = int(n["living system (levels 3-5)"]), int(n["original research"])
    rows = []
    for name, samples in [
        ("cards", [SUMMARY["cards"]]),
        ("full reading", [SUMMARY["full"]]),
        ("both", [SUMMARY["cards"], SUMMARY["full"]]),
    ]:
        rows.append((name, *corrected_share(samples, tested, papers)))
    out = pd.DataFrame(
        rows,
        columns=["sample", "model_yes_confirmed", "model_no_tested", "share_pct", "low", "high"],
    )
    out.to_csv(RESULTS / "corrected_share.csv", index=False)
    print(out.to_string(index=False))


def main():
    model = model_answers()
    sample1(model)
    sample2(model)
    pd.DataFrame(STAGE_ROWS, columns=["sample", "exact", "no_stage", "no_stage_model_biomarker",
                                      "placed", "placed_agree"]).to_csv(RESULTS / "stage_agreement.csv", index=False)
    interrater(model)
    level5()
    cadro()
    cited_examples()
    keyword_rules()
    corrected()


if __name__ == "__main__":
    main()
