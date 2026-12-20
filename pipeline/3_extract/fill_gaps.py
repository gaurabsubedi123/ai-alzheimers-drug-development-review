"""Second pass: ask only for the fields an extraction left empty, in small groups.

Existing fields are never overwritten; results go to --out-dir for merge_redo.py.
"""

import argparse, json, os, re, sys, time, urllib.request, urllib.error, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA = os.path.join(HERE, "..", "..", "schema")
PROMPTS = os.path.join(HERE, "..", "..", "prompts")
ROOT = os.path.dirname(HERE)
sys.path.insert(0, SCHEMA)
from schema_v3 import FIELD_ORDER, normalize_paper

ap = argparse.ArgumentParser()
ap.add_argument("--pmids", required=True)
ap.add_argument("--src-dir", default=os.path.join(HERE, "j1962_qwen"))
ap.add_argument("--out-dir", default=os.path.join(HERE, "j1962_redo"))
ap.add_argument("--base", default="http://localhost:11434")
ap.add_argument("--model", default="qwen3.8:27b")
ap.add_argument("--ctx", type=int, default=262144)
ap.add_argument("--keep-alive", dest="keep_alive", default="-1")
ap.add_argument("--max-tokens", dest="max_tokens", type=int, default=48000)
ap.add_argument("--timeout", type=int, default=3600)
ap.add_argument("--retries", type=int, default=2)
ap.add_argument("--limit", type=int, default=0)
a = ap.parse_args()


os.makedirs(a.out_dir, exist_ok=True)
LOG = os.path.join(a.out_dir, "fill_progress.jsonl")


GROUPS = [
    (
        "A-D",
        "A1 A2 A3 A4 A5 A6 B1 B2 B3 B4 B5 B6 B7 B8 B9 B10 "
        "C1 C1b C2 C3 C4 C5 C6 C7 C8 D1 D2 D3 D4".split(),
    ),
    ("E-F", "E1 E2 E3 E4 E5 F1 F2 F3 F4 F5 F6 F7".split()),
    ("G1", ["G1"]),
    ("G2-G3", ["G2", "G3"]),
    ("R", "R1 R2 R3 R4 R5 R6".split()),
]

HEADER = open(os.path.join(PROMPTS, "Extraction_Prompt_v3_2_part1.txt")).read()
HEADER = HEADER.split("=== THIS CALL ASKS FOR PART")[0].rstrip()
FULL = open(os.path.join(PROMPTS, "Extraction_Prompt_v3_2.txt")).read()


def section_body(fields):
    """Pull the rule text for the requested fields out of the master prompt."""
    out = []
    for f in fields:
        m = re.search(
            r"^%s[ \t].*?(?=^[A-R]\d{1,2}[a-z]?[ \t]|^={10,})" % re.escape(f), FULL, re.S | re.M
        )
        if m:
            out.append(m.group(0).rstrip())
    return "\n\n".join(out)


def build_prompt(fields):
    return (
        HEADER + "\n\n" + "=" * 80 + "\n"
        "=== THIS CALL ASKS FOR A SUBSET OF THE SCHEMA ===\n\n"
        "Return a JSON object containing ONLY these fields: "
        + " ".join(fields)
        + "\n\nDo NOT include any other field. Do not add commentary before or "
        "after the JSON.\nA complete object with every field listed above is "
        "required - an object that\nstops early is unusable.\n\n"
        + "=" * 80
        + "\n"
        + section_body(fields)
        + "\n"
    )


REF_PASSAGE = re.compile(r'<passage>(?:(?!</passage>).)*?section_type"?>REF<.*?</passage>', re.S)
MAX_CHARS = int((a.ctx - 1600) * 2.6)
SRC = [
    os.path.join(ROOT, "Z_ACTIVEpapers/a_papers131/%s.pdf"),
    os.path.join(ROOT, "Z_ACTIVEpapers/b_pmcXML2823/%s.xml"),
    os.path.join(ROOT, "Z_ACTIVEpapers/c_NOpmcXML1619/downloaded672/%s.pdf"),
]


def text_of(pmid):
    for pat in SRC:
        p = pat % pmid
        if os.path.exists(p):
            if p.lower().endswith(".pdf"):
                t = subprocess.run(
                    ["pdftotext", "-q", p, "-"], capture_output=True, text=True
                ).stdout
            else:
                raw = REF_PASSAGE.sub(" ", open(p, errors="ignore").read())
                t = re.sub(r"<[^>]+>", " ", raw)
            return re.sub(r"\s+", " ", t).strip()[:MAX_CHARS], p
    return "", None


def repair_json(s):
    s = (s or "").strip()
    m = re.search(r"\{.*\}", s, re.S)
    if m:
        s = m.group(0)
    for attempt in (
        lambda x: x,
        lambda x: re.sub(r",(\s*[}\]])", r"\1", x),
        lambda x: re.sub(r"[\x00-\x1f]", " ", x),
    ):
        try:
            return json.loads(attempt(s))
        except Exception:
            pass

    depth, last = 0, None
    for i, c in enumerate(s):
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                last = i
    if last:
        try:
            return json.loads(s[: last + 1])
        except Exception:
            pass
    return None


def ask(text, prompt):
    ka = a.keep_alive
    try:
        ka = int(ka)
    except ValueError:
        pass
    body = json.dumps(
        {
            "model": a.model,
            "stream": False,
            "think": False,
            "keep_alive": ka,
            "options": {"num_ctx": a.ctx, "temperature": 0, "num_predict": a.max_tokens},
            "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": text}],
        }
    ).encode()
    req = urllib.request.Request(
        a.base.rstrip("/") + "/api/chat", body, {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=a.timeout) as r:
        d = json.loads(r.read())
    m = d.get("message") or {}
    return m.get("content") or "", d.get("eval_count")


pmids = [x.strip() for x in open(a.pmids).read().split() if x.strip()]
if a.limit:
    pmids = pmids[: a.limit]

print(
    "papers: %d | filling only missing fields | groups: %s"
    % (len(pmids), ", ".join(g for g, _ in GROUPS)),
    flush=True,
)

t_start = time.time()
for i, pmid in enumerate(pmids, 1):
    out_p = os.path.join(a.out_dir, pmid + ".json")
    base = {}
    for d in (a.out_dir, a.src_dir):
        p = os.path.join(d, pmid + ".json")
        if os.path.exists(p):
            try:
                base = json.load(open(p))
                break
            except Exception:
                pass
    missing = [f for f in FIELD_ORDER if f not in base]
    if not missing:
        print("  %d/%d  %s  already complete" % (i, len(pmids), pmid), flush=True)
        continue

    txt, src = text_of(pmid)
    if not txt:
        print("  %d/%d  %s  NO SOURCE" % (i, len(pmids), pmid), flush=True)
        continue

    t0 = time.time()
    got, failed = [], []
    for name, fields in GROUPS:
        want = [f for f in fields if f in missing]
        if not want:
            continue
        for attempt in range(a.retries + 1):
            try:
                content, ntok = ask(txt, build_prompt(want))
            except Exception as e:
                time.sleep(20)
                if attempt == a.retries:
                    failed.append("%s: %s" % (name, str(e)[:40]))
                continue
            obj = repair_json(content)
            if obj is None:
                if attempt == a.retries:
                    failed.append("%s: unparseable (%s tok)" % (name, ntok))
                continue
            added = [k for k in want if k in obj]
            for k in added:
                base[k] = obj[k]
            got.append("%s %d/%d" % (name, len(added), len(want)))
            break

    base = normalize_paper(base)
    base.setdefault("_meta", {})["gap_filled"] = time.strftime("%Y-%m-%d %H:%M")
    json.dump(base, open(out_p, "w"), indent=1, ensure_ascii=False)
    now_missing = [f for f in FIELD_ORDER if f not in base or base[f] is None]
    el = time.time() - t0
    done_n = 50 - len([f for f in FIELD_ORDER if f not in base])
    rate = (time.time() - t_start) / i
    print(
        "  %d/%d  %s  %d->%d/50  %4.0fs  [%s]%s  ETA %.1f h"
        % (
            i,
            len(pmids),
            pmid,
            50 - len(missing),
            done_n,
            el,
            " ".join(got),
            (" FAILED " + "; ".join(failed)) if failed else "",
            (len(pmids) - i) * rate / 3600,
        ),
        flush=True,
    )
    with open(LOG, "a") as f:
        f.write(
            json.dumps(
                {
                    "pmid": pmid,
                    "was": 50 - len(missing),
                    "now": done_n,
                    "seconds": round(el, 1),
                    "groups": got,
                    "failed": failed,
                    "chars": len(txt),
                }
            )
            + "\n"
        )

print("done in %.1f h" % ((time.time() - t_start) / 3600), flush=True)
