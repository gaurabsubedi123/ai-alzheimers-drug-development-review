"""Split the Search 2 records by whether a verified full-text XML is on disk.

Writes scorable.csv (screened next) and ../noPMCaccess.csv (obtained by hand).
"""

import csv, json, os, re, glob

HERE = os.path.dirname(os.path.abspath(__file__))
XML = os.path.join(HERE, "octoberList")
LIST = os.path.join(HERE, "re_pubmedlist.csv")
NEW = json.load(open(os.path.join(HERE, "pmc_map_v2.json")))

ondisk = set(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(XML, "*.xml")))


def verified(pmid):
    """True only if the file on disk really is this paper."""
    p = os.path.join(XML, pmid + ".xml")
    if pmid not in ondisk:
        return False, "not_downloaded"
    t = open(p, encoding="utf-8", errors="replace").read()
    m = re.search(r'key="article-id_pmid">(\d+)<', t)
    if m and m.group(1) != pmid:
        return False, "file_is_paper_" + m.group(1)
    if os.path.getsize(p) < 8000:
        return False, "file_too_small"
    return True, "verified"


rows = list(csv.DictReader(open(LIST)))
cols = rows[0].keys()
scorable, noaccess = [], []

for r in rows:
    pmid = str(r["PMID"]).strip()
    ok, why = verified(pmid)
    if ok:
        scorable.append(r)
    else:
        r = dict(r)
        if pmid not in NEW:
            r["no_access_reason"] = "no_PMC_record"
        elif why == "not_downloaded":

            r["no_access_reason"] = "in_PMC_not_retrieved_RETRYABLE"
        else:
            r["no_access_reason"] = why
        r["PMCID_if_any"] = NEW.get(pmid, "")
        noaccess.append(r)

with open(os.path.join(HERE, "scorable.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(cols))
    w.writeheader()
    w.writerows(scorable)
with open(os.path.join(HERE, "..", "noPMCaccess.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(cols) + ["no_access_reason", "PMCID_if_any"])
    w.writeheader()
    w.writerows(noaccess)

print("=" * 62)
print("total papers from the PubMed query : %d" % len(rows))
print("SCORABLE (verified full text)      : %d  -> scorable.csv" % len(scorable))
print("set aside (no usable full text)    : %d  -> noPMCaccess.csv" % len(noaccess))
print()
from collections import Counter

for reason, n in Counter(r["no_access_reason"] for r in noaccess).most_common():
    print("    %-32s %d" % (reason, n))
print()
yr = Counter(str(r.get("Year_Epub") or r.get("Year") or "?")[:4] for r in noaccess)
print("set-aside papers by year:", dict(sorted(yr.items())))
print("=" * 62)
