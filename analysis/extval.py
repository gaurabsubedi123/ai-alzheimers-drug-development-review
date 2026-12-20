"""Independent-cohort validation: a broader reading of 'tested' (Supplementary File S4).

Under the paper's rule, a model trained or tested on an existing human dataset is level 1
or 2. This module counts the level 1-2 papers whose validation notes say the model or
prediction was tested on a separate human dataset or cohort, and reports the share of
papers tested under the broader reading (levels 3-5 plus these papers).

The rule reads the extraction's validation justification and assays for the level 1-2
papers with human data, and was fixed before the blind check of 30 papers.
"""

import re

import numpy as np
import pandas as pd

from common import DATA, RESULTS, load, papers, research

NOUN = r"(?:cohorts?|datasets?|data ?sets?|populations?|validation cohorts?|sites?|cent(?:er|re)s?)\b"
RULE = re.compile(
    r"\b(?:independent|external|externally|replication|separate|unseen)\b(?:\s+[\w-]+){0,3}?\s+" + NOUN
)
NOT = re.compile(r"public|computational|database|simulat|synthetic")


def says_independent(text):
    return any(not NOT.search(m.group(0)) for m in RULE.finditer(str(text).lower()))


def table():
    """Level 1-2 papers with their validation notes and the rule's answer."""
    x = load(["Master_Comparison", "Experimental_Validation"])
    m = research(papers(x))
    ev = x["Experimental_Validation"].fillna("").copy()
    ev["pmid"] = ev["paper_id"].str.strip()
    d = m.merge(ev[["pmid", "justification", "validation_assays"]], on="pmid", how="left")
    d["notes"] = d["justification"].fillna("") + " || " + d["validation_assays"].fillna("")
    d["human"] = d["data_origin"].str.contains("Human|Multiple", case=False)
    d["independent"] = (d["level"] <= 2) & d["human"] & d["notes"].map(says_independent)
    return d


def corrected(d, draws=200_000, seed=1):
    """Correct the rule's count with the blind check (15 rule-yes, 15 rule-no papers).

    count = rule-yes papers x share a rater confirmed + rule-no papers x share a rater found
    yes. The 95% interval comes from Jeffreys beta draws for both shares.
    """
    c = pd.read_csv(DATA / "hand_checks" / "extval_30_gs.csv", dtype=str)
    c = c[c.rater.isin(["Y", "N"])]
    ry, rn = c[c.rule == "Y"], c[c.rule == "N"]
    cy, ny, fn, nn = (ry.rater == "Y").sum(), len(ry), (rn.rater == "Y").sum(), len(rn)
    low = d[d.level <= 2]
    yes, no = int(low.independent.sum()), int((~low.independent).sum())
    tested, total = int((d.level >= 3).sum()), len(d)
    rng = np.random.default_rng(seed)
    count = yes * rng.beta(cy + 0.5, ny - cy + 0.5, draws) + no * rng.beta(fn + 0.5, nn - fn + 0.5, draws)
    point = yes * cy / ny + no * fn / nn
    share = 100 * (tested + count) / total
    lo, hi = np.percentile(share, [2.5, 97.5])
    clo, chi = np.percentile(count, [2.5, 97.5])
    return {
        "level_1_2": len(low), "rule_yes": yes, "check_agree": f"{int((c.rule == c.rater).sum())} of {len(c)}",
        "rule_yes_confirmed": f"{cy} of {ny}", "rule_no_found_yes": f"{fn} of {nn}",
        "independent_corrected": round(point), "independent_low": round(clo), "independent_high": round(chi),
        "tested_strict": tested, "original_research": total,
        "broader_share_pct": round(100 * (tested + point) / total, 3),
        "broader_low": round(lo, 3), "broader_high": round(hi, 3),
    }


if __name__ == "__main__":
    d = table()
    out = corrected(d)
    pd.Series(out).to_csv(RESULTS / "extval.csv", header=["value"], index_label="number")
    for k, v in out.items():
        print(f"{k}: {v}")
