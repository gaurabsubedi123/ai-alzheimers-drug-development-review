"""Remove duplicate records from the 2,294-paper extraction.

Input:  data/raw/extraction_2294.xlsx, data/raw/duplicate_pairs.csv,
        data/raw/duplicate_pairs_pubmed.json (PubMed records for each pair)
Output: data/corpus_2249.xlsx, data/dedup_decisions.csv

Rules, applied to each pair of records with matching titles:
  1. preprint and published version  -> keep the published version
  2. two preprints of the same work  -> keep the first
  3. same work in two venues         -> keep the journal article
  4. our record holds the other paper's text (checked in PubMed)
                                     -> drop it; it double-counts the first paper
  5. different papers                -> keep both
"""

import json

import pandas as pd

from common import DATA

RAW = DATA / "raw"

# Pairs settled by reading PubMed (rules 3-5)
WRONG_TEXT = {"38839623", "36029998", "39068368"}
KEEP_BOTH = {("37694160", "39823116"), ("37833700", "40228177"), ("37833700", "39606415")}
BOOK_CHAPTER = {("37486477", "37767224"): "37486477"}

# summary sheets made before de-duplication; they would be out of date
SKIP_SHEETS = {
    "Stage_x_AI_Method_Crosstab",
    "Summary_Counts",
    "Q1_Success_By_Stage",
    "Q2_Trend_By_Year",
    "Q3_Method_By_Stage",
    "Q4_Method_By_Year",
    "Type_Mismatches",
    "Stage_Matrix",
    "Papers_Plain_English",
    "Missing_Numbers",
}


def decide(a, b, pubmed):
    def preprint(pmid):
        return "Preprint" in pubmed.get(pmid, {}).get("pubtype", [])

    if b in WRONG_TEXT:
        return b, "4: record holds the text of the other paper"
    if (a, b) in KEEP_BOTH:
        return "", "5: different papers"
    if (a, b) in BOOK_CHAPTER:
        return BOOK_CHAPTER[(a, b)], "3: same work in two venues"
    if preprint(a) and not preprint(b):
        return a, "1: preprint of the published paper"
    if preprint(b) and not preprint(a):
        return b, "1: preprint of the published paper"
    if preprint(a) and preprint(b):
        return b, "2: two preprints of the same work"
    return "", "unresolved"


def main():
    pubmed = json.loads((RAW / "duplicate_pairs_pubmed.json").read_text())["result"]
    pairs = pd.read_csv(RAW / "duplicate_pairs.csv", dtype=str)

    rows = []
    for a, b in zip(pairs.PMID_1.str.strip(), pairs.PMID_2.str.strip()):
        dropped, rule = decide(a, b, pubmed)
        rows.append({"pmid_1": a, "pmid_2": b, "dropped": dropped, "rule": rule})
    decisions = pd.DataFrame(rows)
    decisions.to_csv(DATA / "dedup_decisions.csv", index=False)
    drop = set(decisions.dropped) - {""}

    sheets = pd.read_excel(RAW / "extraction_2294.xlsx", sheet_name=None, dtype=str)
    with pd.ExcelWriter(DATA / "corpus_2249.xlsx") as out:
        for name, df in sheets.items():
            if name in SKIP_SHEETS:
                continue
            if "paper_id" in df.columns:
                df = df[~df.paper_id.fillna("").str.strip().isin(drop)]
            df.to_excel(out, sheet_name=name, index=False)

    n = len(sheets["Master_Comparison"]) - len(drop)
    print(f"{len(decisions)} pairs checked, {len(drop)} records dropped, {n} papers kept")


if __name__ == "__main__":
    main()
