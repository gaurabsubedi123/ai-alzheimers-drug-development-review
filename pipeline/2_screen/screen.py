"""Relevance screen: one fixed question per full text, asked of qwen3.8:27b through Ollama.

An empty stage list drops the paper. One JSONL row is written per attempt and the last
row per PMID is the decision. Run with --p622 or --round2 for the hand-obtained PDFs.
"""

import argparse, csv, glob, json, os, re, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PROMPTS = os.path.join(HERE, "..", "..", "prompts")
ROOT = os.path.dirname(HERE)
XML = os.path.join(ROOT, "Z_ACTIVEpapers/b_pmcXML2823")
PROMPT = open(os.path.join(PROMPTS, "Filter_Prompt_v1.txt")).read()

STAGES = [
    "Target Identification",
    "Target Validation",
    "Hit/Lead Discovery / Virtual Screening",
    "Lead Optimization",
    "De Novo Drug Design",
    "Drug Repurposing / Repositioning",
    "ADMET / Toxicity / BBB Prediction",
    "Biomarker Discovery",
    "Clinical Trial Design / Optimization",
    "Combination Therapy Design",
    "Full Pipeline / Multiple Stages",
]
AIV = ["Yes", "No", "Unclear", "Not applicable"]
CONF = ["High", "Medium", "Low"]

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://localhost:11434")
ap.add_argument("--model", default="qwen3.8:27b")
ap.add_argument("--ctx", type=int, default=65536)
ap.add_argument("--out", default=os.path.join(HERE, "results_filter.jsonl"))
ap.add_argument("--val", action="store_true")
ap.add_argument(
    "--round2",
    action="store_true",
    help="the 821 round-two PDFs of the 947 (flat <PMID>.pdf, " "content-verified 24 Nov 2026)",
)
ap.add_argument(
    "--p622",
    action="store_true",
    help="the 622 student-obtained PDFs in Z_ACTIVEpapers/c_NOpmcXML1619/downloaded672",
)
ap.add_argument("--only", default="")


ap.add_argument("--keep-alive", dest="keep_alive", type=int, default=-1, help="Ollama keep_alive.")
ap.add_argument("--workers", type=int, default=1)
ap.add_argument(
    "--v1",
    action="store_true",
    help="use /v1/chat/completions instead of /api/chat " "(when /api/chat does not respond)",
)
ap.add_argument(
    "--max-tokens",
    dest="max_tokens",
    type=int,
    default=6000,
    help="/v1 only. Must be generous: the model reasons before "
    "emitting the JSON and a tight budget returns an empty string.",
)
a = ap.parse_args()


MAX_CHARS = int((a.ctx - 1600) * 2.6)


class Unreachable(Exception):
    pass


NETERR = (
    "nodename nor servname",
    "name or service not known",
    "connection refused",
    "no route to host",
    "timed out",
    "temporary failure in name resolution",
    "network is unreachable",
)


def pdf_text(path):
    """Plain text of a PDF via pdftotext."""
    import subprocess

    try:
        return subprocess.run(
            ["pdftotext", "-q", path, "-"], capture_output=True, timeout=300
        ).stdout.decode("utf-8", "replace")
    except Exception:
        return ""


def paper_text(path):
    """Plain text of a BioC XML or a PDF. Returns (text, how_it_was_shortened)."""
    if path.lower().endswith(".pdf"):
        t = re.sub(r"\s+", " ", pdf_text(path)).strip()
        if not t:
            return "", "PDF UNREADABLE"
        if len(t) <= MAX_CHARS:
            return t, "whole paper (pdf)"

        return t[:MAX_CHARS], "pdf TRUNCATED at %d chars" % MAX_CHARS
    raw = open(path, encoding="utf-8", errors="replace").read()

    norefs = re.sub(
        r"<passage>(?:(?!</passage>).)*?" r'<infon key="section_type">REF</infon>.*?</passage>',
        " ",
        raw,
        flags=re.S,
    )

    def flat(x):
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", x)).strip()

    full, trimmed = flat(raw), flat(norefs)
    if len(full) <= MAX_CHARS:
        return full, "whole paper"
    if len(trimmed) <= MAX_CHARS:
        return trimmed, "references dropped"
    return trimmed[:MAX_CHARS], "TRUNCATED at %d chars" % MAX_CHARS


def call(text):
    """Ask the model through /api/chat (default, think off) or /v1/chat/completions."""
    msgs = [{"role": "system", "content": PROMPT}, {"role": "user", "content": text}]
    if a.v1:
        body = json.dumps(
            {"model": a.model, "messages": msgs, "temperature": 0, "max_tokens": a.max_tokens}
        ).encode()
        url = a.base.rstrip("/") + "/v1/chat/completions"
        hdrs = {"Content-Type": "application/json", "Authorization": "Bearer ollama"}
    else:

        body = json.dumps(
            {
                "model": a.model,
                "stream": False,
                "think": False,
                "keep_alive": a.keep_alive,
                "options": {"temperature": 0, "num_predict": 700, "num_ctx": a.ctx},
                "messages": msgs,
            }
        ).encode()
        url = a.base.rstrip("/") + "/api/chat"
        hdrs = {"Content-Type": "application/json"}
    req = urllib.request.Request(url, body, hdrs)
    try:
        with urllib.request.urlopen(req, timeout=2400) as r:
            d = json.loads(r.read())
    except Exception as e:
        if any(k in str(e).lower() for k in NETERR):
            raise Unreachable(str(e)[:80])
        raise
    if a.v1:
        ch = (d.get("choices") or [{}])[0]
        txt = (ch.get("message") or {}).get("content") or ""

        d["prompt_eval_count"] = (d.get("usage") or {}).get("prompt_tokens", 0)
        return txt, d
    return d.get("message", {}).get("content", "") or "", d


ALIAS = {}
for _s in STAGES:
    ALIAS[_s.lower()] = _s
ALIAS.update(
    {
        "virtual screening": "Hit/Lead Discovery / Virtual Screening",
        "hit discovery": "Hit/Lead Discovery / Virtual Screening",
        "lead discovery": "Hit/Lead Discovery / Virtual Screening",
        "hit/lead discovery": "Hit/Lead Discovery / Virtual Screening",
        "high-throughput screening": "Hit/Lead Discovery / Virtual Screening",
        "lead optimisation": "Lead Optimization",
        "drug repurposing": "Drug Repurposing / Repositioning",
        "drug repositioning": "Drug Repurposing / Repositioning",
        "repurposing": "Drug Repurposing / Repositioning",
        "de novo design": "De Novo Drug Design",
        "de novo drug design": "De Novo Drug Design",
        "admet": "ADMET / Toxicity / BBB Prediction",
        "admet prediction": "ADMET / Toxicity / BBB Prediction",
        "toxicity prediction": "ADMET / Toxicity / BBB Prediction",
        "bbb prediction": "ADMET / Toxicity / BBB Prediction",
        "biomarker discovery": "Biomarker Discovery",
        "biomarker identification": "Biomarker Discovery",
        "target identification": "Target Identification",
        "target validation": "Target Validation",
        "clinical trial design": "Clinical Trial Design / Optimization",
        "clinical trial optimization": "Clinical Trial Design / Optimization",
        "combination therapy": "Combination Therapy Design",
        "full pipeline": "Full Pipeline / Multiple Stages",
        "multiple stages": "Full Pipeline / Multiple Stages",
    }
)


def coerce_meta(o):
    """ai_used_for_it and confidence are metadata - they do NOT decide keep/drop.
    Coerce near-misses rather than failing the paper over them."""
    v = str(o.get("ai_used_for_it", "")).strip()
    if v not in AIV:
        low = v.lower()
        if low.startswith("y") or low in ("true", "1"):
            o["ai_used_for_it"] = "Yes"
        elif low.startswith("n/a") or "not applicable" in low:
            o["ai_used_for_it"] = "Not applicable"
        elif low.startswith("n"):
            o["ai_used_for_it"] = "No"
        else:
            o["ai_used_for_it"] = "Unclear"
            o["ai_used_raw"] = v
    c = str(o.get("confidence", "")).strip()
    if c not in CONF:
        try:
            f = float(c)
            o["confidence"] = "High" if f >= 0.8 else ("Medium" if f >= 0.5 else "Low")
        except ValueError:
            lc = c.lower()
            o["confidence"] = (
                "High" if lc.startswith("h") else "Low" if lc.startswith("l") else "Medium"
            )
        o["confidence_raw"] = c
    return o


def clean_stages(o):
    """Canonicalise stage names; drop ones that are not real stages."""
    raw = o.get("stages")
    if not isinstance(raw, list):
        return None
    kept, dropped = [], []
    for x in raw:
        if not isinstance(x, str):
            dropped.append(str(x))
            continue
        c = ALIAS.get(x.strip().lower())
        if c and c not in kept:
            kept.append(c)
        elif not c:
            dropped.append(x)
    o["stages"] = kept
    if dropped:
        o["stages_discarded"] = dropped
    return o


def check(o):
    errs = []
    if not isinstance(o, dict):
        return ["not a JSON object"]
    st = o.get("stages")
    if not isinstance(st, list):
        errs.append("stages is not a list")
    else:
        for x in st:
            if x not in STAGES:
                errs.append("stage %r not in the controlled list" % (x,))
    if o.get("ai_used_for_it") not in AIV:
        errs.append("ai_used_for_it %r invalid" % (o.get("ai_used_for_it"),))
    if o.get("confidence") not in CONF:
        errs.append("confidence %r invalid" % (o.get("confidence"),))
    if not str(o.get("evidence", "")).strip():
        errs.append("evidence is empty")
    return errs


EXT = "xml"
if a.p622:

    XML = os.path.join(ROOT, "Z_ACTIVEpapers/c_NOpmcXML1619/downloaded672")
    EXT = "pdf"
    if a.out == os.path.join(HERE, "results_filter.jsonl"):
        a.out = os.path.join(HERE, "results_filter_622.jsonl")
elif a.round2:

    XML = os.path.join(ROOT, "Z_ACTIVEpapers/c_NOpmcXML1619/round2_838")
    EXT = "pdf"
    if a.out == os.path.join(HERE, "results_filter.jsonl"):
        a.out = os.path.join(HERE, "results_filter_round2.jsonl")
elif a.val:

    XML = os.path.join(ROOT, "Z_ACTIVEpapers/a_papers129")
    EXT = "pdf"
    if a.out == os.path.join(HERE, "results_filter.jsonl"):
        a.out = os.path.join(HERE, "results_129_validation.jsonl")
want = sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(XML, "*." + EXT)))
if a.only:
    keep = {x.strip() for x in a.only.split(",") if x.strip()}
    want = [p for p in want if p in keep]

done = set()
if os.path.exists(a.out):
    for ln in open(a.out):
        try:
            o = json.loads(ln)
            if o.get("ok"):
                done.add(o["pmid"])
        except Exception:
            pass
todo = [p for p in want if p not in done]
print("%d papers to filter (%d already done)  num_ctx=%d" % (len(todo), len(done), a.ctx))

try:
    urllib.request.urlopen(a.base.rstrip("/") + "/api/tags", timeout=15).read()
except Exception as e:
    sys.exit("CANNOT REACH %s\n  %s\n  Check the server URL and re-run." % (a.base, str(e)[:90]))

out = open(a.out, "a")
import threading
from concurrent.futures import ThreadPoolExecutor

lock = threading.Lock()
t0 = time.time()
counts = {"keep": 0, "drop": 0, "bad": 0, "n": 0}
stop = threading.Event()


def do_one(pmid):
    if stop.is_set():
        return
    text, how = paper_text(os.path.join(XML, pmid + "." + EXT))
    obj, errs, meta = None, ["no attempt"], {}
    for attempt in range(3):
        if stop.is_set():
            return
        msg = text
        if attempt and errs:
            msg = text + (
                "\n\nYour previous answer was REJECTED: "
                + "; ".join(errs[:4])
                + ". Return the corrected JSON object only."
            )
        try:
            raw, meta = call(msg)
        except Unreachable as e:
            if not stop.is_set():
                stop.set()
                print(
                    "\nLOST THE CONNECTION to %s\n  %s\n  Reconnect the VPN "
                    "and re-run - it resumes." % (a.base, e),
                    flush=True,
                )
            return
        except Exception as e:
            errs = ["request failed: %s" % str(e)[:60]]
            time.sleep(3)
            continue
        m = re.search(r"\{.*\}", raw, re.S)
        try:
            obj = json.loads(m.group(0) if m else raw)
        except Exception as e:
            errs = ["unparseable JSON: %s" % str(e)[:60]]
            obj = None
            continue
        obj = clean_stages(obj) or obj
        if isinstance(obj, dict):
            obj = coerce_meta(obj)
        errs = check(obj)
        if not errs:
            break
    ok = obj is not None and not errs
    stages = obj.get("stages", []) if ok else []
    rec = {
        "pmid": pmid,
        "ok": ok,
        "keep": bool(stages) if ok else None,
        "stages": stages,
        "evidence": (obj or {}).get("evidence", ""),
        "ai_used_for_it": (obj or {}).get("ai_used_for_it", ""),
        "confidence": (obj or {}).get("confidence", ""),
        "text_sent": how,
        "chars_sent": len(text),
        "prompt_eval": meta.get("prompt_eval_count", 0),
        "stages_discarded": (obj or {}).get("stages_discarded", []),
        "errors": errs[:4] if not ok else [],
    }
    with lock:
        out.write(json.dumps(rec) + "\n")
        out.flush()
        counts["n"] += 1
        counts["keep" if (ok and stages) else ("drop" if ok else "bad")] += 1
        n = counts["n"]
        el = time.time() - t0
        print(
            "  %4d/%d  %s  %-10s %-20s %.1f s/paper  ETA %.1f h"
            % (
                n,
                len(todo),
                pmid,
                ("KEEP " + str(len(stages))) if ok and stages else ("drop" if ok else "FAILED"),
                how,
                el / n,
                (len(todo) - n) * el / n / 3600,
            ),
            flush=True,
        )


if a.workers > 1:
    print("running %d workers in parallel" % a.workers, flush=True)
    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(do_one, todo))
else:
    for pmid in todo:
        do_one(pmid)
        if stop.is_set():
            break
if stop.is_set():
    out.flush()
    sys.exit("\n%d papers saved this run." % counts["n"])
nkeep, ndrop, nbad = counts["keep"], counts["drop"], counts["bad"]
print("\ndone: %d keep | %d drop | %d failed  -> %s" % (nkeep, ndrop, nbad, a.out))
print(
    "elapsed %.2f h at %.1f s/paper"
    % ((time.time() - t0) / 3600, (time.time() - t0) / max(len(todo), 1))
)
