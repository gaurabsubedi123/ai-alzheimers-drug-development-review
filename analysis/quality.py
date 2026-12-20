"""Extraction quality (Supplementary File S4, S4.6).

A field counts as answered unless it is empty or "Not stated"; a list or dict is
answered if any element is. Counted over the 2,294 confirmed records.
"""

import statistics

from common import extraction_records

FIELDS = {
    "E1": "validation level",
    "F5": "relevance",
    "C1": "drug-development stage",
    "G3": "numerical evidence",
    "B1": "AI method",
}


def unanswered(value):
    if value is None:
        return True
    if isinstance(value, (list, tuple)):
        return all(unanswered(v) for v in value)
    if isinstance(value, dict):
        return all(unanswered(v) for v in value.values())
    return str(value).strip().lower() in ("", "not stated")


def records():
    for record in extraction_records().values():
        yield {k: v for k, v in record.items() if k != "_meta"}


def main():
    answered, missing = [], dict.fromkeys(FIELDS, 0)
    for record in records():
        answered.append(sum(not unanswered(v) for v in record.values()))
        for field in FIELDS:
            missing[field] += unanswered(record.get(field))
    n = len(answered)
    print(f"records: {n}")
    print(f"mean fields answered: {statistics.mean(answered):.1f} of 50")
    print(f"median: {statistics.median(answered):.0f}")
    print(f"at least 45: {100 * sum(a >= 45 for a in answered) / n:.0f}%")
    print(f"lowest: {min(answered)}")
    for field, label in FIELDS.items():
        print(f"not answered, {label}: {100 * missing[field] / n:.1f}%")


if __name__ == "__main__":
    main()
