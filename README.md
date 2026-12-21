# AI across the Alzheimer's disease drug development pipeline

Data and code for the systematic review *Artificial intelligence across the Alzheimer's
disease drug development pipeline* (Arjyal, Subedi, Fonseca, Cummings; submitted to
*Alzheimer's & Dementia: Translational Research & Clinical Interventions*).

We searched PubMed for AI studies in Alzheimer's disease published 2021–2025. A language
model (qwen3.8:27b, temperature 0, run locally through Ollama) screened the full texts and
filled a 50-field record per paper. This repository holds the pipeline that was run, its
output, and the code that turns that output into every table, figure and number in the
paper and in Supplementary File S4.

## Contents

| Folder | What is in it |
|---|---|
| `pipeline/` | The search, download, screen and extraction scripts that were run (see `pipeline/README.md`) |
| `prompts/` | The screening prompt and the extraction prompts, exactly as run |
| `schema/` | The 50-field schema used to validate the model output |
| `data/raw/` | Pipeline output: both search exports, the screening output (`screen_results.zip`), the extraction (`extraction_2294.xlsx` and the per-paper JSON in `extraction_json.zip`), duplicate pairs, and the lists of excluded, unparseable and unobtainable papers |
| `data/rescreen_32k/` | The December 2026 re-screen of the 25 papers the server cut to 32,770 tokens, with ten controls |
| `data/hand_checks/` | The hand checks of the model's answers, one file per check (raters by initials); `sample2_gs_corrections.csv` lists the one spelling correction made after scoring, and `sample2_gs_first_pass.csv` keeps the levels from the rater's first pass, before the papers were re-read against the written level rule (S4.10) |
| `data/` | Search strings, method aliases, search route of each paper, the 2026 pipeline shares by CADRO category, the randomized trials behind Table 3, and the class of each drug named by three or more repurposing papers |
| `analysis/` | Analysis scripts (below) |
| `notebooks/analysis.ipynb` | The whole analysis in one place, with tables, figures and a check against the paper and S4 |
| `results/` | Tables and figures written by the scripts |

## Reproduce the paper

Python 3.10 or later.

```
pip install -r requirements.txt
cd analysis
python dedup.py        # 2,294 records -> 2,249 papers (data/corpus_2249.xlsx)
python counts.py       # levels, stages, years, methods -> results/numbers.csv, stages.csv, years.csv, methods_by_year.csv
python categories.py   # targets, drugs, datasets, modalities, limitations, trial tasks -> one CSV per table
python figures.py      # Figures 2 and 3 -> results/figures/
python flow.py         # search, screen and extraction counts (Figure 1, S4)
python rescreen.py     # re-screen of the 25 cut papers
python venues.py       # journals of the 126 unobtainable papers
python quality.py      # completeness of the extraction records
python robustness.py   # main finding by search route and without biomarker-only papers
python handchecks.py   # agreement with the hand checks, 95% intervals -> results/corrected_share.csv, stage_agreement.csv
python extval.py       # validation on a separate existing human cohort -> results/extval.csv
```

Or open `notebooks/analysis.ipynb` and run all cells. The last three check cells compare the
computed numbers with the values quoted in the paper (including the full-text routes and the AI methods by year) and in S4.

| Paper | Made by | Output |
|---|---|---|
| Figure 1 (flow) | `flow.py` | `results/flow.csv` |
| Table 1 | `counts.py` | `results/stages.csv` |
| Table 2 | `categories.py` | `results/targets_top.csv` |
| Table 3 | `categories.py` + `data/repurposing_trials.csv` | `results/repurposing_convergence.csv` |
| Figure 2 (panels A-D) | `figures.py` (C-D read `results/methods_by_year.csv`) | `results/figures/figure2_papers_and_datasets.pdf` |
| Figure 3 | `figures.py` | `results/figures/figure3_targets_vs_pipeline.pdf` |
| Numbers in the text | `counts.py`, `categories.py`, `handchecks.py`, `extval.py` | `results/numbers.csv`, `results/corrected_share.csv`, `results/extval.csv` |

| Supplementary File S4 | Made by | Output |
|---|---|---|
| S4.1, S4.2 searches and corpus flow | `flow.py` | `results/flow.csv` |
| S4.2.1 unobtainable papers | `venues.py` | `results/venues_unobtainable.csv` |
| S4.3 screen, truncated texts and re-screen | `flow.py`, `rescreen.py` | `results/flow.csv`, `results/rescreen_32k.csv` |
| S4.4 agreement of screen and extraction (Table S4.1) | `flow.py` | `results/screen_agreement.csv` |
| S4.5 de-duplication | `dedup.py` | `data/dedup_decisions.csv` |
| S4.6 extraction calls and completeness | `flow.py`, `quality.py` | `results/flow.csv`, printed |
| S4.9, S4.10 hand checks and keyword rules; stage agreement; corrected living-system share | `handchecks.py` | printed; `results/stage_agreement.csv`, `results/corrected_share.csv` |
| S4.7.1 validation on a separate existing human cohort | `extval.py` | `results/extval.csv` |
| S4.11 robustness | `robustness.py` | `results/robustness.csv` |

## Notes

- A paper counts as original research if the model gave it a level from 1 to 5; reviews
  and commentaries have no level.
- Datasets, modalities, CADRO categories, stated limitations and trial tasks are grouped by
  the keyword rules in `analysis/rules.py`. A blind hand check found them precise but
  incomplete for limitations and trial tasks, so those counts are minimums.
- Full texts are not included because of copyright. PMIDs are given for every paper.
- Code is formatted with black (line length 100).

## License

Code: MIT (see `LICENSE`). Data and prompts: CC BY 4.0.

## Citation

Please cite the paper (details will be added on publication).
