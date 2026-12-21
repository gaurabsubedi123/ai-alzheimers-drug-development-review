"""From search to final corpus (Figure 1; Supplementary File S4, S4.1 to S4.4 and S4.6).

Recounts every step from the raw search, screen and extraction files.
Writes results/flow.csv and results/screen_agreement.csv.
"""

import json
import zipfile
from collections import defaultdict

import pandas as pd

from common import DATA, RESULTS, extraction_records, load, papers

RAW = DATA / "raw"
ROUTE_NAMES = {
    "search1": "Search 1 (drug-development terms required)",
    "search2_pmc": "Search 2, PubMed Central full text",
    "search2_by_hand": "Search 2, obtained by hand",
}
EXCLUDED_ROUTE = {
    "A": "search1",
    "B": "search2_pmc",
    "C": "search2_by_hand",
    "D": "search2_by_hand",
}
CUT_TOKENS = 32770


def pmids(path, column):
    return set(pd.read_csv(path, dtype=str)[column].str.strip())


def search1_kept():
    """Search 1 was restricted to papers published from 2023 on."""
    s1 = pd.read_csv(RAW / "search1_records.csv", dtype=str)
    return set(s1.loc[s1.Year.astype(int) >= 2023, "PMID"])


def screen_rows():
    """All screen attempts, grouped by PMID, in the order they were run."""
    rows = defaultdict(list)
    with zipfile.ZipFile(RAW / "screen_results.zip") as z:
        for name in sorted(z.namelist()):
            for line in z.read(name).decode().splitlines():
                if line.strip():
                    row = json.loads(line)
                    rows[str(row["pmid"])].append(row)
    return rows


def final_screen(rows):
    """The last successful attempt decides; a paper with none is unparsed."""
    final = {}
    for pmid, attempts in rows.items():
        ok = [r for r in attempts if r.get("ok")]
        final[pmid] = ok[-1] if ok else attempts[-1] | {"keep": None}
    return final


def extraction_meta():
    """The _meta block of each of the 2,294 confirmed extraction records."""
    return {pmid: r.get("_meta", {}) for pmid, r in extraction_records().items()}


def search_counts():
    s1, s2 = pmids(RAW / "search1_records.csv", "PMID"), pmids(RAW / "search2_records.csv", "PMID")
    kept1 = search1_kept()
    carried = s2 | kept1
    unobtained = pmids(RAW / "unobtainable_126.csv", "pmid")
    return {
        "search 1 records": len(s1),
        "search 2 records": len(s2),
        "records retrieved": len(s1) + len(s2),
        "unique records": len(s1 | s2),
        "retrieved by both": len(s1 & s2),
        "search 1 only, before 2023": len((s1 - s2) - kept1),
        "records carried forward": len(carried),
        "not obtainable": len(unobtained),
        "full texts": len(carried - unobtained),
        "search 1 papers (not screened)": len(kept1),
    }


def screen_counts(final):
    keep = [p for p, r in final.items() if r["keep"]]
    drop = [p for p, r in final.items() if r["keep"] is False]
    cut = [p for p, r in final.items() if r.get("prompt_eval") == CUT_TOKENS]
    truncated = [p for p, r in final.items() if "TRUNCATED" in str(r.get("text_sent"))]
    return (
        {
            "screened": len(final),
            "screen kept": len(keep),
            "screen rejected, no stage": len(drop),
            "screen output unparsed": len(final) - len(keep) - len(drop),
            "screened on a truncated text": len(truncated),
            "cut by the server at 32,770 tokens": len(cut),
            "cut at 32,770 and kept": len(set(cut) & set(keep)),
        },
        set(keep),
        set(truncated),
    )


def extraction_counts(sent, meta):
    excluded = pmids(RAW / "excluded_no_stage_48.csv", "PMID")
    unparseable = set(open(RAW / "unparseable_16.txt").read().split())
    confirmed = set(meta)
    prompts = pd.Series({p: m.get("prompt") for p, m in meta.items()}).value_counts()
    return {
        "sent to extraction": len(sent),
        "extraction output unparseable": len(unparseable),
        "no source document": len(sent - confirmed - excluded - unparseable),
        "extracted": len(confirmed | excluded),
        "no stage in the extracted record": len(excluded),
        "confirmed": len(confirmed),
        "two-call records": int(prompts.get("v3_2 split in two", 0)),
        "unsplit-prompt records": int(prompts.get("Extraction_Prompt_v3_2.txt", 0)),
        "supplemented by second pass": sum("merged_from_redo" in m for m in meta.values()),
        "gap-filled records": sum("gap_filled" in m for m in meta.values()),
        "salvaged from a cut-off reply": sum(
            "SALVAGED" in m.get("json_repair", "") for m in meta.values()
        ),
        "extracted from a truncated text": sum(
            "TRUNCATED" in str(m.get("source_level")) for m in meta.values()
        ),
    }


def agreement_table(meta):
    """Table S4.1: extracted papers by route, and how many the extraction confirmed."""
    route = pd.read_csv(DATA / "search_route.csv", dtype=str).set_index("pmid").route
    named = route[route.index.isin(meta)].value_counts()
    excluded = pd.read_csv(RAW / "excluded_no_stage_48.csv", dtype=str).route.map(EXCLUDED_ROUTE)
    extracted = named.add(excluded.value_counts(), fill_value=0).astype(int)
    table = pd.DataFrame({"named_a_stage": named, "extracted": extracted}).loc[list(ROUTE_NAMES)]
    table.loc["search2_both"] = table.loc[["search2_pmc", "search2_by_hand"]].sum()
    table["agreement_pct"] = (100 * table.named_a_stage / table.extracted).round(1)
    table.loc["search1", "agreement_pct"] = None
    return table.rename(index=ROUTE_NAMES | {"search2_both": "Search 2, both routes"})


ROUND_FILES = {
    "screen_results/results_filter_FINAL_30Oct.jsonl": "search 2, open access in PubMed Central",
    "screen_results/results_filter_622.jsonl": "search 2, obtained by hand, round one",
    "screen_results/results_filter_round2.jsonl": "search 2, obtained by hand, round two",
}


def retrieval_counts():
    """Search 2 full texts by retrieval route (Methods 2.1, Figure 1 option B)."""
    s2 = pmids(RAW / "search2_records.csv", "PMID")
    unobtained = pmids(RAW / "unobtainable_126.csv", "pmid")
    route = {}
    with zipfile.ZipFile(RAW / "screen_results.zip") as z:
        for name, label in ROUND_FILES.items():
            route[label] = {
                str(json.loads(line)["pmid"]) for line in z.read(name).decode().splitlines() if line.strip()
            }
    new = s2 - search1_kept()
    pmc = route["search 2, open access in PubMed Central"]
    r1 = route["search 2, obtained by hand, round one"]
    r2 = route["search 2, obtained by hand, round two"]
    final = set(papers(load(["Master_Comparison"])).pmid)
    return {
        "search 2 records not in search 1": len(new),
        "search 2 open access": len(pmc),
        "search 2 sought by hand": len(new - pmc),
        "obtained by hand, round one": len(r1),
        "sought in round two": len(new - pmc - r1),
        "obtained by hand, round two": len(r2),
        "final corpus found only by search 2": len(final - search1_kept()),
    }


def corpus_counts(truncated_at_screen, meta):
    final = set(papers(load(["Master_Comparison"])).pmid)
    cut_text = {p for p, m in meta.items() if "TRUNCATED" in str(m.get("source_level"))}
    return {
        "final corpus": len(final),
        "screen-truncated papers in final corpus": len(truncated_at_screen & final),
        "of those, also truncated at extraction": len(truncated_at_screen & cut_text & final),
        "extracted from a truncated text, in final corpus": len(cut_text & final),
    }


def main():
    final = final_screen(screen_rows())
    meta = extraction_meta()
    screen, kept, truncated = screen_counts(final)
    counts = search_counts() | screen
    counts |= extraction_counts(kept | search1_kept(), meta)
    counts |= corpus_counts(truncated, meta)
    counts |= retrieval_counts()
    flow = pd.DataFrame(counts.items(), columns=["step", "n"])
    flow.to_csv(RESULTS / "flow.csv", index=False)
    agreement_table(meta).to_csv(RESULTS / "screen_agreement.csv")
    print(flow.to_string(index=False))
    print(agreement_table(meta).to_string())


if __name__ == "__main__":
    main()
