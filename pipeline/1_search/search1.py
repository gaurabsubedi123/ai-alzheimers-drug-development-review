"""Search 1, as run on 17 June 2026.

PubMed query requiring AI, Alzheimer's disease and drug-development terms. Writes
pubmed_results_all.csv and compares the results with a Zotero export (Papers.csv).
"""

import requests
import xml.etree.ElementTree as ET
import pandas as pd
import time
import os
import sys

EMAIL = ""
ZOTERO_CSV = "Papers.csv"


QUERY = (
    # --- AI/ML side ---
    "("
    '"Artificial Intelligence"[MeSH] OR '
    # '"Machine Learning"[MeSH] OR '
    # '"Deep Learning"[MeSH] OR '
    # '"Natural Language Processing"[MeSH] OR '
    # '"machine learning"[tiab] OR '
    # '"deep learning"[tiab] OR '
    '"artificial intelligence"[tiab] OR '
    # '"natural language processing"[tiab] OR '
    '"large language model"[tiab] OR '
    '"large language models"[tiab] OR '
    '"LLM"[tiab] OR '
    '"LLMs"[tiab]'
    ")"
    " AND "
    # --- Alzheimer's side ---
    "("
    '"Alzheimer Disease"[MeSH] OR '
    '"Alzheimer"[tiab] OR '
    '"Alzheimers"[tiab] OR '
    '"Alzheimer\'s"[tiab]'
    ")"
    " AND "
    # --- Drug development side ---
    "("
    '"Drug Development"[MeSH] OR '
    '"Drug Discovery"[MeSH] OR '
    '"Drug Repositioning"[MeSH] OR '
    '"drug development"[tiab] OR '
    '"drug discovery"[tiab] OR '
    '"drug repurposing"[tiab] OR '
    '"drug repositioning"[tiab] OR '
    '"drug design"[tiab] OR '
    '"drug candidate"[tiab]'
    ")"
)

BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
BATCH_SIZE = 200


def log(msg):
    print(msg, flush=True)


def search_pubmed(query, email):
    log("\n" + "=" * 60)
    log("STEP 1: Searching PubMed...")
    log("=" * 60)
    log("Query (first 200 chars):")
    log(query[:200] + "...")

    params = {
        "db": "pubmed",
        "term": query,
        "retmax": 0,
        "usehistory": "y",
        "email": email,
    }
    r = requests.get(BASE_URL + "/esearch.fcgi", params=params)
    r.raise_for_status()
    root = ET.fromstring(r.text)

    count = int(root.findtext("Count", "0"))
    webenv = root.findtext("WebEnv", "")
    query_key = root.findtext("QueryKey", "")

    log("Found: %d papers on PubMed" % count)

    if count == 0:
        log("No results — check your query or try broader terms.")
        return [], "", ""

    return count, webenv, query_key


def fetch_details(count, webenv, query_key, email):
    log("\n" + "=" * 60)
    log("STEP 2: Fetching paper details in batches of %d..." % BATCH_SIZE)
    log("=" * 60)

    all_papers = []
    for start in range(0, count, BATCH_SIZE):
        end = min(start + BATCH_SIZE, count)
        log("  Fetching %d–%d of %d..." % (start + 1, end, count))

        params = {
            "db": "pubmed",
            "query_key": query_key,
            "WebEnv": webenv,
            "retstart": start,
            "retmax": BATCH_SIZE,
            "retmode": "xml",
            "email": email,
        }
        r = requests.get(BASE_URL + "/efetch.fcgi", params=params)
        r.raise_for_status()
        root = ET.fromstring(r.text)

        for article in root.findall(".//PubmedArticle"):
            paper = parse_article(article)
            if paper:
                all_papers.append(paper)

        time.sleep(0.4)

    log("Parsed %d papers total." % len(all_papers))
    return all_papers


def parse_article(article):
    """Extract key fields from a PubmedArticle XML element."""
    try:
        medline = article.find("MedlineCitation")
        art = medline.find("Article")

        pmid = medline.findtext("PMID", "")

        title = art.findtext("ArticleTitle", "")

        abstract_parts = []
        abstract_el = art.find("Abstract")
        if abstract_el is not None:
            for atext in abstract_el.findall("AbstractText"):
                label = atext.get("Label", "")
                text = "".join(atext.itertext()).strip()
                if label:
                    abstract_parts.append(label + ": " + text)
                else:
                    abstract_parts.append(text)
        abstract = " ".join(abstract_parts)

        authors = []
        author_list = art.find("AuthorList")
        if author_list is not None:
            for au in author_list.findall("Author"):
                last = au.findtext("LastName", "")
                fore = au.findtext("ForeName", "")
                if last:
                    authors.append(last + (", " + fore if fore else ""))
        author_str = "; ".join(authors)

        journal_el = art.find("Journal")
        journal = ""
        if journal_el is not None:
            journal = journal_el.findtext("Title", "")
            if not journal:
                journal = journal_el.findtext("ISOAbbreviation", "")

        year = ""
        pub_date = art.find(".//PubDate")
        if pub_date is not None:
            year = pub_date.findtext("Year", "")
            if not year:
                medline_date = pub_date.findtext("MedlineDate", "")
                if medline_date:
                    year = medline_date[:4]

        doi = ""
        for eid in art.findall("ELocationID"):
            if eid.get("EIdType") == "doi":
                doi = eid.text or ""
                break
        if not doi:

            pubmed_data = article.find("PubmedData")
            if pubmed_data is not None:
                for aid in pubmed_data.findall(".//ArticleId"):
                    if aid.get("IdType") == "doi":
                        doi = aid.text or ""
                        break

        mesh_list = medline.find("MeshHeadingList")
        mesh_terms = []
        if mesh_list is not None:
            for mh in mesh_list.findall("MeshHeading"):
                desc = mh.findtext("DescriptorName", "")
                if desc:
                    mesh_terms.append(desc)

        return {
            "PMID": pmid,
            "Title": title,
            "Authors": author_str,
            "Year": year,
            "Journal": journal,
            "DOI": doi.strip().lower(),
            "Abstract": abstract,
            "MeSH_Terms": "; ".join(mesh_terms),
        }
    except Exception as e:
        return None


def cross_reference(pubmed_df, zotero_path):
    log("\n" + "=" * 60)
    log("STEP 3: Cross-referencing with Zotero library...")
    log("=" * 60)

    zotero = pd.read_csv(zotero_path, dtype=str)
    log("Zotero papers loaded: %d" % len(zotero))

    zotero["doi_clean"] = zotero["DOI"].fillna("").str.strip().str.lower()
    zotero["doi_clean"] = zotero["doi_clean"].str.replace("https://doi.org/", "", regex=False)
    zotero["doi_clean"] = zotero["doi_clean"].str.replace("http://doi.org/", "", regex=False)

    pubmed_df["doi_clean"] = pubmed_df["DOI"].fillna("").str.strip().str.lower()
    pubmed_df["doi_clean"] = pubmed_df["doi_clean"].str.replace("https://doi.org/", "", regex=False)
    pubmed_df["doi_clean"] = pubmed_df["doi_clean"].str.replace("http://doi.org/", "", regex=False)

    pubmed_has_doi = pubmed_df[pubmed_df["doi_clean"] != ""]
    zotero_has_doi = zotero[zotero["doi_clean"] != ""]

    pubmed_dois = set(pubmed_has_doi["doi_clean"])
    zotero_dois = set(zotero_has_doi["doi_clean"])

    overlap_dois = pubmed_dois & zotero_dois
    pubmed_only = pubmed_dois - zotero_dois
    zotero_only = zotero_dois - pubmed_dois

    log("\nResults:")
    log("  PubMed papers with DOI:  %d" % len(pubmed_has_doi))
    log("  Zotero papers with DOI:  %d" % len(zotero_has_doi))
    log("  ─────────────────────────────────")
    log("  In BOTH (overlap):       %d  ← your filtered shortlist" % len(overlap_dois))
    log("  In PubMed only:          %d  ← new papers to consider adding" % len(pubmed_only))
    log("  In Zotero only:          %d  ← your papers not in this PubMed search" % len(zotero_only))

    in_zotero = pubmed_df[pubmed_df["doi_clean"].isin(overlap_dois)].copy()
    not_in_zotero = pubmed_df[pubmed_df["doi_clean"].isin(pubmed_only)].copy()
    zotero_unmatched = zotero[zotero["doi_clean"].isin(zotero_only)].copy()

    no_doi = pubmed_df[pubmed_df["doi_clean"] == ""]
    log("  PubMed papers with no DOI (need manual check): %d" % len(no_doi))

    return in_zotero, not_in_zotero, zotero_unmatched, no_doi


def save_outputs(pubmed_df, in_zotero, not_in_zotero, zotero_unmatched, no_doi):
    log("\n" + "=" * 60)
    log("STEP 4: Saving outputs...")
    log("=" * 60)

    out_cols = ["PMID", "Title", "Authors", "Year", "Journal", "DOI", "Abstract", "MeSH_Terms"]

    pubmed_df[out_cols].to_csv("pubmed_results_all.csv", index=False)
    log("  pubmed_results_all.csv         (%d papers)" % len(pubmed_df))

    in_zotero[out_cols].to_csv("pubmed_in_zotero.csv", index=False)
    log("  pubmed_in_zotero.csv           (%d papers) ← YOUR SHORTLIST" % len(in_zotero))

    not_in_zotero[out_cols].to_csv("pubmed_not_in_zotero.csv", index=False)
    log("  pubmed_not_in_zotero.csv       (%d papers)" % len(not_in_zotero))

    with pd.ExcelWriter("filtering_summary.xlsx", engine="openpyxl") as writer:

        summary = pd.DataFrame(
            {
                "Metric": [
                    "PubMed search results",
                    "Matched in your Zotero (YOUR SHORTLIST)",
                    "In PubMed but not your Zotero (new finds)",
                    "In your Zotero but not this PubMed search",
                    "PubMed results with no DOI (manual check needed)",
                ],
                "Count": [
                    len(pubmed_df),
                    len(in_zotero),
                    len(not_in_zotero),
                    len(zotero_unmatched),
                    len(no_doi),
                ],
            }
        )
        summary.to_excel(writer, sheet_name="Summary", index=False)
        in_zotero[out_cols].to_excel(writer, sheet_name="Shortlist (PubMed+Zotero)", index=False)
        not_in_zotero[out_cols].to_excel(writer, sheet_name="New from PubMed", index=False)
        if len(no_doi) > 0:
            no_doi[out_cols].to_excel(writer, sheet_name="No DOI (manual check)", index=False)

    log("  filtering_summary.xlsx         (Excel with all tabs)")

    log("\n" + "=" * 60)
    log("DONE! Your shortlist is in pubmed_in_zotero.csv")
    log("=" * 60)


def main():
    if EMAIL == "your_email@example.com":
        log("⚠️  Please edit the script and set EMAIL to your real email.")
        log("   PubMed requires an email for API use (no account needed).")
        log("   Open pubmed_filter.py, find EMAIL = ... on line 18, and change it.")
        sys.exit(1)

    if not os.path.exists(ZOTERO_CSV):
        log("⚠️  Cannot find '%s' in current folder." % ZOTERO_CSV)
        log("   Either copy Papers.csv here or edit ZOTERO_CSV path in the script.")
        sys.exit(1)

    count, webenv, query_key = search_pubmed(QUERY, EMAIL)
    if count == 0:
        return

    papers = fetch_details(count, webenv, query_key, EMAIL)
    pubmed_df = pd.DataFrame(papers)
    log("\nPubMed results: %d papers" % len(pubmed_df))

    pubmed_df.to_csv("pubmed_results_all.csv", index=False)

    in_zotero, not_in_zotero, zotero_unmatched, no_doi = cross_reference(pubmed_df, ZOTERO_CSV)

    save_outputs(pubmed_df, in_zotero, not_in_zotero, zotero_unmatched, no_doi)


if __name__ == "__main__":
    main()
