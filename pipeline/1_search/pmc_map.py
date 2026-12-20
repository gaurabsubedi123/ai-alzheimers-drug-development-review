"""Map each PMID in re_pubmedlist.csv to its PMCID with the NCBI ID Converter.

Writes pmc_map_v2.json and build_pmc_map_report.csv.
"""

import csv, json, os, time, urllib.request, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(HERE, "re_pubmedlist.csv")
OUT = os.path.join(HERE, "pmc_map_v2.json")
REPORT = os.path.join(HERE, "build_pmc_map_report.csv")
API = "https://www.ncbi.nlm.nih.gov/pmc/utils/idconv/v1.0/"
CHUNK = 200
PAUSE = 0.40
EMAIL = ""

pmids = [str(r["PMID"]).strip() for r in csv.DictReader(open(CSV))]
pmids = [p for p in pmids if p]
print("PMIDs to resolve: %d" % len(pmids))

mapping, rows, no_pmc, errors = {}, [], 0, 0

for i in range(0, len(pmids), CHUNK):
    batch = pmids[i : i + CHUNK]
    qs = urllib.parse.urlencode(
        {"ids": ",".join(batch), "format": "json", "tool": "alzai", "email": EMAIL}
    )
    for attempt in range(4):
        try:
            with urllib.request.urlopen(API + "?" + qs, timeout=90) as r:
                data = json.load(r)
            break
        except Exception as e:
            if attempt == 3:
                print("  batch %d FAILED: %s" % (i, e))
                data = {"records": []}
            else:
                time.sleep(2 * (attempt + 1))

    got = set()
    for rec in data.get("records", []):
        pmid = str(rec.get("pmid", "")).strip()
        pmcid = (rec.get("pmcid") or "").strip()
        live = str(rec.get("live", "true")).lower() != "false"
        status = rec.get("status", "")
        if not pmid:
            continue
        got.add(pmid)
        if pmcid and live and status != "error":
            mapping[pmid] = pmcid
            rows.append((pmid, pmcid, "ok"))
        else:
            no_pmc += 1
            rows.append((pmid, "", status or ("not_live" if not live else "no_pmcid")))

    for p in batch:
        if p not in got:
            errors += 1
            rows.append((p, "", "no_record_returned"))
    print(
        "  %d/%d resolved  mapped=%d  no_pmc=%d  silent=%d"
        % (min(i + CHUNK, len(pmids)), len(pmids), len(mapping), no_pmc, errors)
    )
    time.sleep(PAUSE)


rev = {}
for k, v in mapping.items():
    rev.setdefault(v, []).append(k)
dupes = {v: ks for v, ks in rev.items() if len(ks) > 1}

json.dump(mapping, open(OUT, "w"), indent=0)
with open(REPORT, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["PMID", "PMCID", "status"])
    w.writerows(rows)

print("\n" + "=" * 58)
print("mapped to a PMCID : %d" % len(mapping))
print("no PMC copy       : %d" % no_pmc)
print("no record at all  : %d" % errors)
print("PMCIDs claimed by >1 PMID : %d   <-- must be 0" % len(dupes))
for v, ks in list(dupes.items())[:5]:
    print("    %s -> %s" % (v, ks))
print("wrote %s" % OUT)
print("=" * 58)
