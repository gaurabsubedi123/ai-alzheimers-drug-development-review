# Pipeline

These scripts searched PubMed, downloaded full texts, screened each paper and extracted the
50-field record. They are the scripts that were run, cleaned of local paths, e-mail
addresses and server names, with comments shortened and code formatted with black. A
structural comparison of each cleaned file with its original confirmed that the logic is
unchanged; the only edits are those paths and names, the default server URL (now
`http://localhost:11434`), the prompt and schema locations, and a removed guard that
enforced the settings of one shared server.

The model is qwen3.8:27b served by Ollama, at temperature 0. Full texts are not included
because of copyright; PMIDs for every paper are in `../data/`.

## Steps, in the order they were run

| Step | Script | What it does |
|---|---|---|
| 1 | `1_search/search1.py` | Search 1 (17 June 2026): AI, Alzheimer's and drug-development terms |
| 1 | `1_search/search2.py` | Search 2 (13 October 2026): AI and Alzheimer's terms, 2021–2025 |
| 1 | `1_search/pmc_map.py` | Maps PMIDs to PMCIDs |
| 1 | `1_search/fetch_fulltext.py` | Downloads PubMed Central full text (BioC XML) |
| 1 | `1_search/split_corpus.py` | Splits records into those with verified full text and the rest |
| 2 | `2_screen/screen.py` | Relevance screen, one question per full text |
| 3 | `3_extract/extract.py` | Extraction of the 50-field record |
| 3 | `3_extract/split_part2_prompt.py` | Splits the Part 2 prompt into Parts 2a and 2b |
| 3 | `3_extract/fill_gaps.py` | Second pass for fields left empty |
| 3 | `3_extract/merge_redo.py` | Adds second-pass answers without replacing any field already answered |
| 3 | `3_extract/validate_json.py` | Checks every record against `../schema/schema_v3.py` |
| 4 | `4_tables/build_tables.py` | Turns the records into the workbook (`../data/raw/extraction_2294.xlsx`) |
| 4 | `4_tables/corpus_derivation.py` | Recounts the first corpus steps and asserts six consistency checks |

The 1,493 papers without PubMed Central full text were obtained by hand; there is no
script for that step. Their PDFs were screened with `screen.py --p622` and
`screen.py --round2`.

## Running

Python 3.9 or later, with `requests`, `pandas` and `openpyxl`, and `pdftotext` (poppler)
for PDFs. Pass `--base <url>` to point the screen and extraction at an Ollama server.
The screen and extraction read full texts from `Z_ACTIVEpapers/` inside this folder;
`corpus_derivation.py` reads from the folder named by the `ALZAI_ROOT` environment
variable. Searches need no key; NCBI asks for at most three requests a second.

## How the runs were set

- **Screen.** Context of 65,536 tokens, raised to 262,144 for the last 821 papers
  screened. For 25 papers the server cut the input to 32,770 tokens, and none of them was
  kept. They were screened again in December 2026 with the same model and prompt on the
  complete text; 11 would have been kept (Supplementary File S4, Section S4.3; outputs in
  `../data/rescreen_32k/`). The 131 Search 1 papers were not screened, because that search already
  required drug-development terms.
- **Extraction.** Context of 65,536 tokens in earlier runs, where text after 166,233
  characters was cut (128 records), and 262,144 tokens later. 2,274 records were made in
  two calls (Part 1: fields A–D; Part 2: E–R) and 8 carry the label of the unsplit
  single-call prompt. A second pass (`fill_gaps.py`, then `merge_redo.py`) added answers
  to 104 records, and 12 records were completed in a gap-filling run.
- **Prompts.** In `../prompts/`: the screen prompt, Parts 1, 2a and 2b, and the unsplit
  prompt (`Extraction_Prompt_v3_2.txt`). The two-call Part 2 prompt
  (`Extraction_Prompt_v3_2_part2.txt`) was not available; it holds the same instructions
  and field definitions as Parts 2a and 2b combined. `extract.py` reads the file named by
  `--prompt2` at start-up, so to run the three-call form give it an existing file, for
  example `--split3 --prompt2 ../prompts/Extraction_Prompt_v3_2_part2a.txt`.
  `split_part2_prompt.py` needs the missing file and is included as a record of how
  Parts 2a and 2b were made.
