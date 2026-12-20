"""Search 2, as run on 13 October 2026.

PubMed query on AI and Alzheimer's terms, 2021-2025, written to re_pubmedlist.csv.
"""

import requests, xml.etree.ElementTree as ET, pandas as pd, time, sys

EMAIL = ""
OUTFILE = "re_pubmedlist.csv"
YEAR_MIN, YEAR_MAX = 2021, 2025
BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
BATCH_SIZE = 200


AI = (
    '("Artificial Intelligence"[MeSH] OR "Machine Learning"[MeSH] OR '
    '"Deep Learning"[MeSH] OR "Natural Language Processing"[MeSH] OR '
    '"machine learning"[tiab] OR "deep learning"[tiab] OR '
    '"artificial intelligence"[tiab] OR "natural language processing"[tiab] OR '
    '"large language model"[tiab] OR "large language models"[tiab] OR '
    '"LLM"[tiab] OR "LLMs"[tiab])'
)

AD = (
    '("Alzheimer Disease"[MeSH] OR "Alzheimer"[tiab] OR "Alzheimers"[tiab] OR '
    '"Alzheimer\'s"[tiab])'
)


# The drug-development terms below are commented out, so the query as run was
# AI AND AD AND () AND DATE; PubMed ignores the empty group.
DD = (
    "("
    # '"Drug Development"[MeSH] OR "Drug Discovery"[MeSH] OR "Drug Repositioning"[MeSH] OR '
    # '"drug development"[tiab] OR "drug discovery"[tiab] OR "drug repurposing"[tiab] OR '
    # '"drug repositioning"[tiab] OR "drug design"[tiab] OR "drug candidate"[tiab]'
    # A. discovery methods
    # ' OR "Molecular Docking Simulation"[MeSH] OR "molecular docking"[tiab]'
    # ' OR "QSAR"[tiab] OR "ADMET"[tiab] OR "pharmacophore"[tiab]'
    # ' OR "virtual screening"[tiab] OR "high-throughput screening"[tiab]'
    # ' OR "de novo design"[tiab] OR "lead compound"[tiab] OR "lead optimization"[tiab]'
    # ' OR "Structure-Activity Relationship"[MeSH]'
    # B. targets and molecules
    # ' OR "therapeutic target"[tiab] OR "drug target"[tiab] OR "target identification"[tiab]'
    # ' OR "inhibitor"[tiab] OR "inhibitors"[tiab] OR "small molecule"[tiab]'
    # ' OR "Small Molecule Libraries"[MeSH] OR "Ligands"[MeSH]'
    # ' OR "compound"[tiab] OR "compounds"[tiab]'
    # C. biomarkers
    # ' OR "Biomarkers"[MeSH] OR "biomarker"[tiab] OR "biomarkers"[tiab]'
    # D. therapy and treatment
    # ' OR "Drug Therapy"[MeSH] OR "therapeutic"[tiab] OR "therapeutics"[tiab]'
    # ' OR "therapy"[tiab] OR "treatment"[tiab] OR "Therapeutic Uses"[MeSH]'
    # E. trials and pharmacology
    # ' OR "Clinical Trials as Topic"[MeSH] OR "clinical trial"[tiab]'
    # ' OR "Pharmacology"[MeSH] OR "Pharmaceutical Preparations"[MeSH]'
    # ' OR "pharmacological"[tiab] OR "pharmacokinetic"[tiab] OR "efficacy"[tiab]'
    # F. widest general terms
    # ' OR "drug"[tiab] OR "drugs"[tiab] OR "agent"[tiab] OR "agents"[tiab]'
    # ' OR "intervention"[tiab] OR "target"[tiab]'
    ")"
)
DATE = '("2021/01/01"[dp] : "2025/12/31"[dp])'
QUERY = AI + " AND " + AD + " AND " + DD + " AND " + DATE


def log(m):
    print(m, flush=True)


def search(query):
    log("=" * 62)
    log("STAGE 1: searching PubMed")
    log("=" * 62)
    p = {"db": "pubmed", "term": query, "retmax": 0, "usehistory": "y", "email": EMAIL}
    r = requests.get(BASE_URL + "/esearch.fcgi", params=p, timeout=60)
    r.raise_for_status()
    root = ET.fromstring(r.text)
    n = int(root.findtext("Count", "0"))
    log("PubMed returns %d records" % n)
    return n, root.findtext("WebEnv", ""), root.findtext("QueryKey", "")


def parse(article):
    try:
        med = article.find("MedlineCitation")
        art = med.find("Article")
        pmid = med.findtext("PMID", "")
        title = art.findtext("ArticleTitle", "")

        parts = []
        ab = art.find("Abstract")
        if ab is not None:
            for t in ab.findall("AbstractText"):
                lab = t.get("Label", "")
                txt = "".join(t.itertext()).strip()
                parts.append((lab + ": " + txt) if lab else txt)
        abstract = " ".join(parts)

        authors = []
        al = art.find("AuthorList")
        if al is not None:
            for a in al.findall("Author"):
                ln = a.findtext("LastName", "")
                fn = a.findtext("ForeName", "")
                if ln:
                    authors.append(ln + (", " + fn if fn else ""))

        jr = art.find("Journal")
        journal = (
            (jr.findtext("Title", "") or jr.findtext("ISOAbbreviation", ""))
            if jr is not None
            else ""
        )

        yj = ""
        pd_ = art.find(".//PubDate")
        if pd_ is not None:
            yj = pd_.findtext("Year", "") or (pd_.findtext("MedlineDate", "") or "")[:4]
        ye = ""
        ad_ = art.find("ArticleDate")
        if ad_ is not None:
            ye = ad_.findtext("Year", "")

        doi = ""
        for e in art.findall("ELocationID"):
            if e.get("EIdType") == "doi":
                doi = e.text or ""
                break
        if not doi:
            pdta = article.find("PubmedData")
            if pdta is not None:
                for i in pdta.findall(".//ArticleId"):
                    if i.get("IdType") == "doi":
                        doi = i.text or ""
                        break

        mesh = []
        ml = med.find("MeshHeadingList")
        if ml is not None:
            for mh in ml.findall("MeshHeading"):
                d = mh.findtext("DescriptorName", "")
                if d:
                    mesh.append(d)

        pt = [p.text for p in art.findall(".//PublicationType") if p.text]

        return {
            "PMID": pmid,
            "Title": title,
            "Authors": "; ".join(authors),
            "Year": ye or yj,
            "Year_Epub": ye,
            "Year_Journal": yj,
            "Journal": journal,
            "DOI": doi.strip().lower(),
            "Abstract": abstract,
            "MeSH_Terms": "; ".join(mesh),
            "Publication_Types": "; ".join(pt),
        }
    except Exception:
        return None


def fetch(n, webenv, qk):
    log("\n" + "=" * 62)
    log("STAGE 1: fetching details")
    log("=" * 62)
    out = []
    for s in range(0, n, BATCH_SIZE):
        log("  %d-%d of %d" % (s + 1, min(s + BATCH_SIZE, n), n))
        p = {
            "db": "pubmed",
            "query_key": qk,
            "WebEnv": webenv,
            "retstart": s,
            "retmax": BATCH_SIZE,
            "retmode": "xml",
            "email": EMAIL,
        }
        for attempt in range(3):
            try:
                r = requests.get(BASE_URL + "/efetch.fcgi", params=p, timeout=120)
                r.raise_for_status()
                break
            except Exception as e:
                if attempt == 2:
                    raise
                log("    retry after error: %s" % e)
                time.sleep(3)
        for a in ET.fromstring(r.text).findall(".//PubmedArticle"):
            rec = parse(a)
            if rec:
                out.append(rec)
        time.sleep(0.4)
    return out


def main():
    n, we, qk = search(QUERY)
    if not n:
        return
    df = pd.DataFrame(fetch(n, we, qk))
    log("\nparsed %d records" % len(df))

    yr = pd.to_numeric(df["Year"], errors="coerce")
    keep = (yr >= YEAR_MIN) & (yr <= YEAR_MAX)
    if (~keep).sum():
        log("dropping %d outside %d-%d" % ((~keep).sum(), YEAR_MIN, YEAR_MAX))
    df = df[keep].reset_index(drop=True)

    df.to_csv(OUTFILE, index=False)
    log("\n" + "=" * 62)
    log("DONE — %d papers -> %s" % (len(df), OUTFILE))
    log("=" * 62)
    log("\nby year:")
    for y, k in df["Year"].value_counts().sort_index().items():
        log("   %s  %d" % (y, k))
    log(
        "\nwith abstract: %d   without: %d"
        % (
            (df.Abstract.fillna("").str.len() > 0).sum(),
            (df.Abstract.fillna("").str.len() == 0).sum(),
        )
    )
    log("\nNext: python3 pubmed_triage.py")


if __name__ == "__main__":
    main()
