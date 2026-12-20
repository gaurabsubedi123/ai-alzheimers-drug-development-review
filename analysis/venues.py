"""Where the 126 papers we could not obtain were published (Supplementary File S4, S4.2.1).

Venues are grouped by words in the journal name, so the groups are rough and can overlap.
Writes results/venues_unobtainable.csv.
"""

import pandas as pd

from common import CORPUS, DATA, RESULTS

GROUPS = {
    "imaging, engineering and computing": (
        r"imag|IEEE|neural|comput|engineer|informat|signal|sensor|learning|intelligen"
    ),
    "chemistry and pharmacology": r"chem|pharm|drug|molec|medicinal|bioorg|macromolec",
    "Alzheimer and neurology": r"alzheimer|neuro|dementia|brain",
}


def share(journals, pattern):
    return round(100 * journals.str.contains(pattern, case=False).mean())


def main():
    missing = pd.read_csv(DATA / "raw" / "unobtainable_126.csv", dtype=str).journal.fillna("")
    corpus = pd.read_excel(CORPUS, sheet_name="Master_Comparison", dtype=str).journal.fillna("")
    rows = [
        {"group": name, "unobtainable_pct": share(missing, rx), "corpus_pct": share(corpus, rx)}
        for name, rx in GROUPS.items()
    ]
    table = pd.DataFrame(rows)
    table.to_csv(RESULTS / "venues_unobtainable.csv", index=False)
    print(f"{len(missing)} unobtainable papers against {len(corpus)} in the corpus")
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
