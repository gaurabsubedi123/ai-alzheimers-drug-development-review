"""Download PMC open-access full text (BioC XML) for every paper in re_pubmedlist.csv.

Files go to octoberList/<PMID>.xml with a _manifest.csv; re-running skips finished ones.
"""

import os, csv, json, time, urllib.request, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(HERE, "octoberList")
CSV = os.path.join(HERE, "re_pubmedlist.csv")
MAP = os.path.join(HERE, "pmc_map_v2.json")
MANIFEST = os.path.join(OUTDIR, "_manifest.csv")
PAUSE = 0.40
MINSIZE = 8000

os.makedirs(OUTDIR, exist_ok=True)
df = pd.read_csv(CSV, dtype=str)
link = json.load(open(MAP))

rows, done, miss, fail = [], 0, 0, 0
total = len(df)
t0 = time.time()

for i, r in enumerate(df.itertuples(), 1):
    pmid = str(r.PMID)
    pmcid = link.get(pmid, "")
    path = os.path.join(OUTDIR, pmid + ".xml")

    if os.path.exists(path) and os.path.getsize(path) > MINSIZE:
        rows.append((pmid, pmcid, "already_downloaded", os.path.getsize(path)))
        done += 1
        continue
    if not pmcid:
        rows.append((pmid, "", "no_pmc_record", 0))
        miss += 1
        continue

    url = (
        "https://www.ncbi.nlm.nih.gov/research/bionlp/RESTful/pmcoa.cgi/"
        "BioC_xml/%s/unicode" % pmcid
    )
    status, size = "fail", 0
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as resp:
                data = resp.read()
            if data.startswith(b"[Error]") or len(data) < MINSIZE:
                status = "not_in_oa_subset"
            else:
                open(path, "wb").write(data)
                status, size = "downloaded", len(data)
            break
        except Exception as e:
            if attempt == 2:
                status = "error: " + str(e)[:40]
            else:
                time.sleep(3)
    rows.append((pmid, pmcid, status, size))
    if status == "downloaded":
        done += 1
    elif status == "not_in_oa_subset":
        miss += 1
    else:
        fail += 1

    if i % 100 == 0:
        el = time.time() - t0
        eta = el / i * (total - i) / 60
        print(
            "  %4d/%d  ok=%d  unavailable=%d  error=%d   ETA %.0f min"
            % (i, total, done, miss, fail, eta),
            flush=True,
        )
    time.sleep(PAUSE)

with open(MANIFEST, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["PMID", "PMCID", "status", "bytes"])
    w.writerows(rows)

print("\n" + "=" * 58)
print("DONE  %d downloaded | %d unavailable | %d errors" % (done, miss, fail))
print("files : %s" % OUTDIR)
print("report: %s" % MANIFEST)
print("=" * 58)
