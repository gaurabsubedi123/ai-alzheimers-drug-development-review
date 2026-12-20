"""Hand checks of the extracted record and of the keyword rules (S4.9 and S4.10).

Each check was scored blind: the rater's sheet was complete before the model's answers or
the rules' answers were opened. The model's answers come from the extraction records.
"""

import math

import pandas as pd

from common import DATA, STAGES, extraction_records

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
    print("first sample:", binary_scores(human, calls))
    print(f"  stage agrees: {sum(stage_ok)} of {len(inc)}; no stage: {(number == 0).sum()}")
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
    before = first.level.astype(int) >= 3
    print(f"  living-system accuracy before correction: {((before) == (ours >= 3)).mean():.2f}")
    within_one = ((human - ours).abs() <= 1).sum()
    print(f"  level exact: {(human == ours).sum()} of 25; within one: {within_one}")
    theirs = s.pmid.map(lambda p: {x.lower() for x in model[p]["stages"]})
    same = sum(stage_set(a) == b for a, b in zip(s.stages, theirs))
    none = s.stages.map(lambda v: NO_STAGE in stage_set(v)).sum()
    print(f"  stages exact: {same} of 25; no stage: {none}")
    types = s.pmid.map(lambda p: model[p]["paper_type"].lower())
    print(f"  paper type agrees: {(s.paper_type.str.strip().str.lower() == types).sum()} of 25")


def level5():
    labels = pd.read_csv(CHECKS / "level5_40_gs.csv", dtype=str).label.value_counts()
    print("level 5, 40 papers:", labels.to_dict())


def cadro():
    verdict = pd.read_csv(CHECKS / "cadro_rule_30.csv", dtype=str).verdict.str.strip().str.upper()
    print(f"CADRO rule correct: {(verdict == 'Y').sum()} of {len(verdict)}")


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


def main():
    model = model_answers()
    sample1(model)
    sample2(model)
    level5()
    cadro()
    cited_examples()
    keyword_rules()


if __name__ == "__main__":
    main()
