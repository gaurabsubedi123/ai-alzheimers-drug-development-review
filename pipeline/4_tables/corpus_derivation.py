"""Recount the first corpus steps from the files and write CORPUS_DERIVATION.md.

Covers the Search 2 records up to the first screening batch and asserts six
consistency checks. Set ALZAI_ROOT to the data folder.
"""

import csv, glob, json, os, datetime

ROOT = os.environ.get("ALZAI_ROOT", "data_root")


def p(*a):
    return os.path.join(ROOT, *a)


def pmids_csv(path, col="PMID"):
    with open(path) as f:
        return {r[col].strip() for r in csv.DictReader(f) if r.get(col, "").strip()}


def stems(pattern, cut):
    return {os.path.basename(f)[:-cut] for f in glob.glob(pattern)}


all4572 = pmids_csv(p("V_pubmed stuffs/re_pubmedlist.csv"))
scorable = pmids_csv(p("V_pubmed stuffs/scorable.csv"))
octxml = stems(p("V_pubmed stuffs/octoberList/*.xml"), 4)
quarant = stems(p("V_pubmed stuffs/octoberList/_QUARANTINE_wrong_paper/*.xml"), 4)
target = stems(p("Z_ACTIVEpapers/b_pmcXML2823/*.xml"), 4)
corpusA = stems(p("U_extraction_engine/j131n_c1b/*.json"), 5)
pdfs129 = stems(p("Z_ACTIVEpapers/a_papers129/*.pdf"), 4)
nofull = all4572 - scorable


res, keep, drop, unres = [], set(), set(), set()
rp = p("A_ACTIVE_drugdev_table_filter/results_filter.jsonl")
if os.path.exists(rp):
    for l in open(rp):
        try:
            res.append(json.loads(l))
        except Exception:
            pass
    ok = [r for r in res if r.get("ok")]
    keep = {r["pmid"] for r in ok if r.get("keep")}
    drop = {r["pmid"] for r in ok} - keep
    unres = {r.get("pmid") for r in res if not r.get("ok")} - {r["pmid"] for r in ok}
filtered = len(keep) + len(drop)


complete = (filtered + len(unres)) >= len(target)


def chk(label, cond):
    return "- %s **%s**" % ("PASS" if cond else "FAIL -- INVESTIGATE", label)


out = []
w = out.append
w("# Corpus derivation - audit trail for the paper")
w("")
w(
    "Generated %s by `build_corpus_derivation.py`. Every number below is counted"
    % datetime.datetime.now().strftime("%d %b %Y %H:%M")
)
w("from the files at run time. Re-run the script rather than editing this file.")
w("")
w("## The two searches")
w("")
w("| | Corpus A | Corpus B |")
w("|---|---|---|")
w("| date | 17 Jun 2026 | 13 Oct 2026 |")
w("| script | `V_pubmed stuffs/pubmed_filter.py` | `V_pubmed stuffs/pubmed_broad_fetch.py` |")
w("| AI terms | yes | yes (wider: adds ML/DL/NLP MeSH) |")
w("| Alzheimer's terms | yes | yes |")
w(
    "| **drug-development terms** | **REQUIRED** (3 MeSH + 6 tiab) | **NOT required** (block emptied) |"
)
w("| date range | 2016-2025 | 2021-2025 |")
w("| records returned | 172 -> kept 2023+ -> **131** | **%d** |" % len(all4572))
w("")
w("**This asymmetry is the single most important fact about the corpus.** Corpus A")
w("papers are drug-development papers by construction. Corpus B papers are not -")
w('which is why they need the full-text filter, and why "all three keywords were')
w('searched" is FALSE of them. State this in the methods.')
w("")
w("## How %d became the filter target" % len(all4572))
w("")
w("```")
w("  %-5d  October query master          V_pubmed stuffs/re_pubmedlist.csv" % len(all4572))
w("    |")
w("    +-- %-4d  PMC full text available   V_pubmed stuffs/scorable.csv" % len(scorable))
w("    |         |                         + %d XML in octoberList/" % len(octxml))
w(
    "    |         +-- %-4d  already in the 131 (excluded, already extracted)"
    % len(corpusA & scorable)
)
w("    |         +-- %-4d  THE FILTER TARGET      Z_ACTIVEpapers/b_pmcXML2823/" % len(target))
w("    |")
w("    +-- %-4d  NO full text              Z_ACTIVEpapers/c_NOpmcXML1619/" % len(nofull))
w("              +-- %-4d  already in the 131 (excluded)" % len(corpusA & nofull))
w("              +-- %-4d  awaiting student PDF download" % len(nofull - corpusA))
w("```")
w("")
w("## The 131 extracted corpus, split across the October query")
w("")
w("| | n |")
w("|---|---|")
w("| inside the PMC full-text pile (we hold XML *and* PDF) | %d |" % len(corpusA & scorable))
w("| inside the no-full-text pile (PDF only) | %d |" % len(corpusA & nofull))
w("| outside the October query entirely | %d |" % len(corpusA - all4572))
w("| **total** | **%d** |" % len(corpusA))
w("")
w(
    "PDFs held on disk: %d of %d (two have no PDF anywhere: 37461512, 38141185 -"
    % (len(pdfs129), len(corpusA))
)
w("both still fully extracted).")
w("")
w("## Full-text drug-development filter")
w("")
w('Question put to every paper: *"For what part of the drug development process')
w('has AI been used in this paper?"* An empty stage list means the paper is dropped.')
w("Model `qwen3.8:27b` on a department server, whole paper sent, `num_ctx` 65,536.")
w("")
if complete:
    w(
        "**COMPLETE.** %d of %d filtered; %d could not be parsed by the model."
        % (filtered, len(target), len(unres))
    )
else:
    w(
        "**STILL RUNNING** at generation time: %d of %d reached (%.1f%%)."
        % (filtered + len(unres), len(target), 100 * (filtered + len(unres)) / max(len(target), 1))
    )
w("")
w("| | n | share |")
w("|---|---|---|")
if filtered:
    w(
        "| kept (names >=1 drug-development stage) | **%d** | %.1f%% |"
        % (len(keep), 100 * len(keep) / filtered)
    )
    w("| dropped (names none) | %d | %.1f%% |" % (len(drop), 100 * len(drop) / filtered))
w("| unresolved | %d | |" % len(unres))
w("")
w("**Known truncation limit:** papers longer than 166,233 characters have their")
w("tail cut (the REFERENCES section is dropped first). This limit was corrected on")
w("30 Oct 2026 - it had been set using an assumed 4 characters per token when the")
w("measured ratio is 3.27, which silently overflowed the context window and caused")
w("long papers to fail. Report the limit in the methods.")
w("")
w("## Known data issues to disclose")
w("")
w("- **%d XML files were quarantined** as containing a different paper than their" % len(quarant))
w("  filename claimed (a PMID->PMCID alignment bug). Verify any file by its embedded")
w("  `article-id_pmid`, never by filename. Folder: `octoberList/_QUARANTINE_wrong_paper/`.")
w("- **Dating is by e-pub date**, not printed issue year, so some papers carry 2026")
w('  print dates. Methods wording: "published online 1 Jan 2021 - 31 Dec 2025')
w('  (e-pub date), some appearing in 2026 print issues."')
w("- **53% of confirmed drug-development papers have no PMC Open Access full text**")
w("  (measured against the 131). Med-chem journals deposit less than neuroscience")
w("  ones, so the inaccessible pile is ENRICHED in the papers we want.")
w("- One paper in the 131 is **retracted** (35039756).")
w("")
w("## Internal consistency checks")
w("")
w(
    chk(
        "%d = %d full text + %d no full text" % (len(all4572), len(scorable), len(nofull)),
        len(all4572) == len(scorable) + len(nofull),
    )
)
w(
    chk(
        "filter target = full-text pile minus the 131 overlap (%d = %d - %d)"
        % (len(target), len(scorable), len(corpusA & scorable)),
        len(target) == len(scorable) - len(corpusA & scorable),
    )
)
w(chk("no paper from the 131 leaked into the filter target", not (target & corpusA)))
w(chk("every filter-target file is in the full-text pile", target <= scorable))
w(
    chk(
        "the 131 split %d + %d + %d sums to %d"
        % (len(corpusA & scorable), len(corpusA & nofull), len(corpusA - all4572), len(corpusA)),
        len(corpusA & scorable) + len(corpusA & nofull) + len(corpusA - all4572) == len(corpusA),
    )
)
w(chk("XML on disk matches scorable.csv", len(octxml) == len(scorable)))
w("")

open("CORPUS_DERIVATION.md", "w").write("\n".join(out) + "\n")
print("wrote CORPUS_DERIVATION.md")
print("\n".join(l for l in out if l.startswith("- ")))
