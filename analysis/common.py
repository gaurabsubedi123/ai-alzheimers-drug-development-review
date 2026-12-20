"""Shared paths and loaders used by the analysis scripts."""

import json
import re
import zipfile
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RESULTS = ROOT / "results"
CORPUS = DATA / "corpus_2249.xlsx"  # written by dedup.py

YEARS = ["2021", "2022", "2023", "2024", "2025"]

STAGES = [
    "Target Identification",
    "Target Validation",
    "Hit/Lead Discovery / Virtual Screening",
    "Lead Optimization",
    "De Novo Drug Design",
    "Drug Repurposing / Repositioning",
    "Combination Therapy Design",
    "ADMET / Toxicity / BBB Prediction",
    "Biomarker Discovery",
    "Clinical Trial Design / Optimization",
    "Full Pipeline / Multiple Stages",
]
# everything except biomarker discovery and trial design
THERAPEUTIC = set(STAGES[:8]) | {"Full Pipeline / Multiple Stages"}

EMPTY = {"", "not stated", "not applicable", "none", "nan", "n/a"}


def split(value):
    """Split a '; '-separated field into a clean list."""
    out = []
    for item in str(value).split(";"):
        item = re.sub(r"\(\+\d+ more\)", "", item).strip()
        if item.lower() not in EMPTY:
            out.append(item)
    return out


def load(sheets=None):
    """Read the de-duplicated corpus. Returns a dict of DataFrames."""
    return pd.read_excel(CORPUS, sheet_name=sheets, dtype=str)


def papers(x):
    """One row per paper, with the columns most analyses need.

    level is the furthest point the authors carried a prediction (1-5);
    reviews and commentaries have no level and are NaN.
    """
    m = x["Master_Comparison"].fillna("Not stated").copy()
    m["pmid"] = m["paper_id"].str.strip()
    m["level"] = pd.to_numeric(m["validation_score"], errors="coerce")
    m["stages"] = m["drug_dev_stage"].map(lambda v: [s for s in split(v) if s in STAGES])
    m["therapeutic"] = m["stages"].map(lambda s: any(t in THERAPEUTIC for t in s))
    return m


def research(m):
    """Original-research papers: the ones with a level from 1 to 5."""
    return m[m["level"].between(1, 5)].copy()


def in_stage(df, stage):
    return df["stages"].map(lambda s: stage in s)


def pct(part, whole, digits=0):
    """Percentage rounded half up (34.5 -> 35), as reported in the paper."""
    if not whole:
        return None
    step = Decimal(1).scaleb(-digits)
    value = Decimal(str(100 * part / whole)).quantize(step, rounding=ROUND_HALF_UP)
    return int(value) if digits == 0 else float(value)


def extraction_records():
    """The 2,294 confirmed extraction records, keyed by PMID (before de-duplication)."""
    records = {}
    with zipfile.ZipFile(DATA / "raw" / "extraction_json.zip") as z:
        for name in z.namelist():
            if name.startswith("extraction_j2294/") and name.endswith(".json"):
                records[name.split("/")[-1][:-5]] = json.loads(z.read(name))
    return records
