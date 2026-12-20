"""Re-screen of the 25 papers the server cut to 32,770 tokens (Supplementary File S4, S4.3).

The papers were screened again in December 2026 with the same model and prompt, at 65,536
tokens and, for five that still exceeded it, at 262,144. Ten papers first screened on their
complete text were re-run as controls. Writes results/rescreen_32k.csv.
"""

import json

import pandas as pd

from common import DATA, RESULTS
from flow import CUT_TOKENS, final_screen, screen_rows

RUNS = DATA / "rescreen_32k"


def read_run(name):
    rows = [json.loads(line) for line in open(RUNS / name) if line.strip()]
    return {str(r["pmid"]): r for r in rows}


def new_decisions():
    """Later runs replace earlier ones for the same paper."""
    decisions = {}
    for name in ["rescreen_65k.jsonl", "rescreen_pdf.jsonl", "rescreen_262k.jsonl"]:
        decisions |= read_run(name)
    return decisions


def compare(pmids, before, after, group):
    rows = []
    for pmid in sorted(pmids):
        old, new = before[pmid], after[pmid]
        rows.append(
            {
                "pmid": pmid,
                "group": group,
                "kept_before": old["keep"],
                "tokens_before": old.get("prompt_eval"),
                "kept_now": new["keep"],
                "tokens_now": new.get("prompt_eval"),
                "stages_now": "; ".join(new.get("stages", [])),
            }
        )
    return rows


def largest_shift(added, denominator=1672):
    """Most any corpus-wide share could move, in percentage points, if all were added."""
    return round(100 * added / (denominator + added), 2)


def main():
    before = final_screen(screen_rows())
    after = new_decisions()
    cut = [p for p, r in before.items() if r.get("prompt_eval") == CUT_TOKENS]
    controls = open(RUNS / "control_pmids.txt").read().split()
    table = pd.DataFrame(
        compare(controls, before, after, "control") + compare(cut, before, after, "cut")
    )
    table.to_csv(RESULTS / "rescreen_32k.csv", index=False)

    ctrl = table[table.group == "control"]
    cuts = table[table.group == "cut"]
    same = (ctrl.kept_before == ctrl.kept_now).sum()
    print(f"controls with the same decision: {same} of {len(ctrl)}")
    print(f"cut papers: {len(cuts)}, now kept: {int(cuts.kept_now.sum())}")
    print(f"still cut by the server: {(cuts.tokens_now == CUT_TOKENS).sum()}")
    print(f"largest shift in a corpus-wide share: {largest_shift(int(cuts.kept_now.sum()))} points")


if __name__ == "__main__":
    main()
