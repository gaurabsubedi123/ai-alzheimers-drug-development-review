"""Extraction: fill the 50-field record for each paper retained by the screen.

Two calls by default (Part 1: A-D, Part 2: E-R), three with --split3 (Part 2a, 2b).
Writes one JSON per paper to --out-dir; a paper with a valid JSON is skipped.
"""

import argparse, json, os, re, subprocess, sys, time, glob
import urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA = os.path.join(HERE, "..", "..", "schema")
PROMPTS = os.path.join(HERE, "..", "..", "prompts")
ROOT = os.path.dirname(HERE)
sys.path.insert(0, SCHEMA)

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://localhost:11434")
ap.add_argument("--model", default="qwen3.8:27b")
ap.add_argument("--prompt1", default=os.path.join(PROMPTS, "Extraction_Prompt_v3_2_part1.txt"))
ap.add_argument("--prompt2", default=os.path.join(PROMPTS, "Extraction_Prompt_v3_2_part2.txt"))
ap.add_argument(
    "--single",
    action="store_true",
    help="one call with the full v3.2 prompt. NOT recommended: the "
    "model stops after ~40 fields and silently drops G1-G3 and R1-R6.",
)
ap.add_argument("--out-dir", default=os.path.join(HERE, "j1962_qwen"))
ap.add_argument("--workers", type=int, default=1)
ap.add_argument(
    "--max-tokens",
    dest="max_tokens",
    type=int,
    default=48000,
    help="51 fields plus hidden reasoning. Too small returns an "
    "empty string with a full reasoning field.",
)
ap.add_argument("--limit", type=int, default=0, help="stop after N papers (for measuring)")
ap.add_argument("--only", default="")
ap.add_argument(
    "--retries",
    type=int,
    default=2,
    help="re-ask on unparseable JSON; the model is not fully "
    "deterministic so a retry often succeeds",
)
ap.add_argument("--timeout", type=int, default=3600)
ap.add_argument("--native", action="store_true", help="use /api/chat with num_ctx and think:false")
ap.add_argument(
    "--ctx", type=int, default=262144, help="context window in tokens; earlier runs used 65536"
)
ap.add_argument("--keep-alive", dest="keep_alive", default="-1", help="Ollama keep_alive")
ap.add_argument("--prompt2a", default=os.path.join(PROMPTS, "Extraction_Prompt_v3_2_part2a.txt"))
ap.add_argument("--prompt2b", default=os.path.join(PROMPTS, "Extraction_Prompt_v3_2_part2b.txt"))
ap.add_argument(
    "--split3",
    action="store_true",
    help="THREE calls: part1 (A-D), part2a (E-F), part2b (G-R). Use this "
    "for the redo. 110 of the 1,948 two-call extractions stopped "
    "before G2/G3/R1-R6; a shorter final ask is the fix.",
)
a = ap.parse_args()


PROMPT1 = open(a.prompt1).read()
PROMPT2 = open(a.prompt2).read()
PROMPT_SINGLE = os.path.join(PROMPTS, "Extraction_Prompt_v3_2.txt")
FIELDS1 = [
    f
    for f in (
        "A1 A2 A3 A4 A5 A6 B1 B2 B3 B4 B5 B6 B7 B8 B9 B10 "
        "C1 C1b C2 C3 C4 C5 C6 C7 C8 D1 D2 D3 D4"
    ).split()
]
FIELDS2 = [f for f in ("E1 E2 E3 E4 E5 F1 F2 F3 F4 F5 F6 F7 G1 G2 G3 " "R1 R2 R3 R4 R5 R6").split()]
PROMPT2A = open(a.prompt2a).read() if os.path.exists(a.prompt2a) else ""
PROMPT2B = open(a.prompt2b).read() if os.path.exists(a.prompt2b) else ""
FIELDS2A = "E1 E2 E3 E4 E5 F1 F2 F3 F4 F5 F6 F7".split()
FIELDS2B = "G1 G2 G3 R1 R2 R3 R4 R5 R6".split()


MAX_CHARS = int((a.ctx - 1600) * 2.6)

SRC = [
    os.path.join(ROOT, "Z_ACTIVEpapers/a_papers131/%s.pdf"),
    os.path.join(ROOT, "Z_ACTIVEpapers/b_pmcXML2823/%s.xml"),
    os.path.join(ROOT, "Z_ACTIVEpapers/c_NOpmcXML1619/downloaded672/%s.pdf"),
    os.path.join(ROOT, "Z_ACTIVEpapers/c_NOpmcXML1619/round2_838/%s.pdf"),
]


NETERR = (
    "connection refused",
    "connection reset",
    "timed out",
    "timeout",
    "nodename nor servname",
    "name or service not known",
    "network is unreachable",
    "broken pipe",
    "errno 61",
    "errno 60",
    "errno 51",
    "errno 8",
)


def server_up():
    """Cheap liveness probe - does the endpoint answer at all?"""
    try:
        urllib.request.urlopen(a.base.rstrip("/") + "/api/tags", timeout=10).read()
        return True
    except Exception:
        return False


def wait_for_server():
    """Block until the server answers again."""
    waited = 0
    while not server_up():
        if waited % 300 == 0:
            print(
                "  [%s] server unreachable - waiting (%d min so far)"
                % (time.strftime("%H:%M:%S"), waited // 60),
                flush=True,
            )
        time.sleep(30)
        waited += 30
    if waited:
        print(
            "  [%s] server back after %d min - resuming"
            % (time.strftime("%H:%M:%S"), waited // 60),
            flush=True,
        )


def dedupe(p):
    last = {}
    for line in open(p):
        line = line.strip()
        if line:
            r = json.loads(line)
            last[r["pmid"]] = r
    return last


def targets():
    """The 2,360: the 131, plus every keep from all three filter runs."""
    f = os.path.join(ROOT, "A_ACTIVE_drugdev_table_filter")
    out = {os.path.basename(x)[:-5] for x in glob.glob(os.path.join(HERE, "j131n_c1b", "*.json"))}
    for name in (
        "results_filter_FINAL_30Oct.jsonl",
        "results_filter_622.jsonl",
        "results_filter_round2.jsonl",
    ):
        for p, r in dedupe(os.path.join(f, name)).items():
            if r.get("keep"):
                out.add(p)
    return sorted(out)


def source_of(pmid):
    for pat in SRC:
        p = pat % pmid
        if os.path.exists(p):
            return p
    return None


REF_PASSAGE = re.compile(r'<passage>(?:(?!</passage>).)*?section_type"?>REF<.*?</passage>', re.S)


def text_of(path, strip_refs=True):
    if path.lower().endswith(".pdf"):
        t = subprocess.run(["pdftotext", "-q", path, "-"], capture_output=True, text=True).stdout
    else:
        raw = open(path, encoding="utf-8", errors="ignore").read()
        if strip_refs:
            raw = REF_PASSAGE.sub(" ", raw)
        t = re.sub(r"<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", t).strip()


def ask(text, prompt):
    msgs = [{"role": "system", "content": prompt}, {"role": "user", "content": text}]
    if a.native:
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
                "messages": msgs,
            }
        ).encode()
        url, hdrs = a.base.rstrip("/") + "/api/chat", {"Content-Type": "application/json"}
    else:
        body = json.dumps(
            {"model": a.model, "messages": msgs, "temperature": 0, "max_tokens": a.max_tokens}
        ).encode()
        url = a.base.rstrip("/") + "/v1/chat/completions"
        hdrs = {"Content-Type": "application/json", "Authorization": "Bearer ollama"}
    req = urllib.request.Request(url, body, hdrs)
    with urllib.request.urlopen(req, timeout=a.timeout) as r:
        d = json.loads(r.read())
    if a.native:
        m = d.get("message") or {}
        d = {
            "choices": [
                {
                    "message": {
                        "content": m.get("content") or "",
                        "reasoning": m.get("thinking") or "",
                    },
                    "finish_reason": d.get("done_reason"),
                }
            ],
            "usage": {
                "prompt_tokens": d.get("prompt_eval_count"),
                "completion_tokens": d.get("eval_count"),
            },
        }
    return d


def repair_json(txt):
    """Try increasingly forgiving parses of a JSON object the model got slightly
    wrong. Returns (obj, how) or (None, reason)."""
    m = re.search(r"\{.*\}", txt, re.S)
    cand = m.group(0) if m else txt[txt.find("{") :] if "{" in txt else ""
    if not cand:
        return None, "no JSON object in reply"
    try:
        return json.loads(cand), "clean"
    except json.JSONDecodeError:
        pass

    fixed = re.sub(r",(\s*[}\]])", r"\1", cand)
    try:
        return json.loads(fixed), "repaired: trailing comma"
    except json.JSONDecodeError:
        pass

    fixed2 = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", fixed)
    try:
        return json.loads(fixed2), "repaired: control chars"
    except json.JSONDecodeError:
        pass

    depth, instr, esc, last_ok = 0, False, False, None
    for i, c in enumerate(fixed2):
        if esc:
            esc = False
            continue
        if c == "\\" and instr:
            esc = True
            continue
        if c == '"':
            instr = not instr
            continue
        if instr:
            continue
        if c in "{[":
            depth += 1
        elif c in "}]":
            depth -= 1
            if depth == 0:
                last_ok = i
        elif c == "," and depth == 1:
            last_ok = i
    if last_ok:
        trunc = fixed2[:last_ok].rstrip().rstrip(",")
        for close in ("}", "]}", "}]}", "]}]}"):
            try:
                return json.loads(trunc + close), "SALVAGED from truncated reply"
            except json.JSONDecodeError:
                continue
    return None, "unparseable even after repair"


try:
    import schema_v3, validate_json

    HAVE_SCHEMA = True
except Exception:
    HAVE_SCHEMA = False


def one(pmid):
    t0 = time.time()
    row = {"pmid": pmid, "ok": False, "errors": []}
    src = source_of(pmid)
    if not src:
        row["errors"].append("no source file on disk")
        return row
    row["source"] = os.path.relpath(src, ROOT)
    txt = text_of(src)
    if len(txt) < 500:
        row["errors"].append("extracted text too short (%d chars) - scanned PDF?" % len(txt))
        return row
    row["truncated"] = len(txt) > MAX_CHARS
    txt = txt[:MAX_CHARS]
    row["chars_sent"] = len(txt)

    parts, obj, content = [], {}, ""
    if a.single:
        prompts = [(PROMPT_SINGLE, None)]
    elif a.split3:
        prompts = [(PROMPT1, FIELDS1), (PROMPT2A, FIELDS2A), (PROMPT2B, FIELDS2B)]
    else:
        prompts = [(PROMPT1, FIELDS1), (PROMPT2, FIELDS2)]
    for idx, (pr, want) in enumerate(prompts, 1):
        src_prompt = open(pr).read() if isinstance(pr, str) and os.path.exists(pr) else pr
        try:
            d = ask(txt, src_prompt)
        except Exception as e:
            msg = str(e)
            if any(k in msg.lower() for k in NETERR):

                wait_for_server()
                try:
                    d = ask(txt, src_prompt)
                except Exception as e2:
                    row["errors"].append("part %d failed after reconnect: %s" % (idx, str(e2)[:90]))
                    row["seconds"] = round(time.time() - t0, 1)
                    return row
            else:
                row["errors"].append("part %d request failed: %s" % (idx, msg[:100]))
                row["seconds"] = round(time.time() - t0, 1)
                return row
        ch = (d.get("choices") or [{}])[0]
        msg = ch.get("message") or {}
        c = msg.get("content") or ""
        u = d.get("usage") or {}
        parts.append(
            {
                "part": idx,
                "finish_reason": ch.get("finish_reason"),
                "prompt_tokens": u.get("prompt_tokens"),
                "completion_tokens": u.get("completion_tokens"),
                "reasoning_chars": len(msg.get("reasoning") or ""),
            }
        )
        piece, how = repair_json(c)
        if piece is None:
            row["errors"].append("part %d: %s" % (idx, how))
            row["parts"] = parts
            row["seconds"] = round(time.time() - t0, 1)
            return row
        if how != "clean":
            row.setdefault("repair", []).append("part %d %s" % (idx, how))
        if want:
            miss = [k for k in want if k not in piece]
            if miss:
                row.setdefault("missing", []).extend(miss)
        obj.update(piece)
        content += c
    row["parts"] = parts
    row["prompt_tokens"] = sum(p["prompt_tokens"] or 0 for p in parts)
    row["completion_tokens"] = sum(p["completion_tokens"] or 0 for p in parts)
    row["reasoning_chars"] = sum(p["reasoning_chars"] for p in parts)

    if row["prompt_tokens"] and row["chars_sent"] / row["prompt_tokens"] > 6:
        row["errors"].append(
            "prompt_tokens %s implausibly low for %d chars - "
            "context may be capped" % (row["prompt_tokens"], row["chars_sent"])
        )
    if not obj:
        row["errors"].append("nothing parsed from either part")
        row["seconds"] = round(time.time() - t0, 1)
        return row
    how = "; ".join(row.get("repair") or []) or "clean"
    obj.setdefault("_meta", {})
    if how != "clean":
        obj["_meta"]["json_repair"] = how
    obj["_meta"].update(
        {
            "pmid": pmid,
            "model": a.model,
            "prompt": "v3_2 single" if a.single else "v3_2 split in two",
            "source_level": "FULL TEXT" + (" (TRUNCATED)" if row["truncated"] else ""),
        }
    )
    if HAVE_SCHEMA:
        try:
            errs = (
                validate_json.validate(validate_json.normalize_paper(obj))
                if hasattr(validate_json, "normalize_paper")
                else []
            )
            if errs:
                row["schema_errors"] = errs[:5]
        except Exception:
            pass
    with open(os.path.join(a.out_dir, pmid + ".json"), "w") as fh:
        json.dump(obj, fh, indent=1)
    row["ok"] = True
    row["fields"] = len(obj)
    row["seconds"] = round(time.time() - t0, 1)
    return row


def one_with_retry(pmid):
    last = None
    for attempt in range(a.retries + 1):
        r = one(pmid)
        if r["ok"]:
            if attempt:
                r["attempts"] = attempt + 1
            return r
        last = r
        if "no source file" in " ".join(r.get("errors") or []):
            break
    last["attempts"] = a.retries + 1
    return last


def main():
    os.makedirs(a.out_dir, exist_ok=True)
    want = targets()
    if a.only:
        keep = {x.strip() for x in a.only.split(",") if x.strip()}
        want = [p for p in want if p in keep]

    done = set()
    for d in (a.out_dir, os.path.join(HERE, "j1962_qwen"), os.path.join(HERE, "j1922_final")):
        done |= {os.path.basename(f)[:-5] for f in glob.glob(os.path.join(d, "*.json"))}

    skipf = os.path.join(HERE, "skip_pmids.txt")
    if os.path.exists(skipf):
        skip = {l.split("#")[0].strip() for l in open(skipf)}
        skip = {x for x in skip if x}
        if skip:
            sys.stderr.write("skipping %d known-bad papers (skip_pmids.txt)\n" % len(skip))
            done |= skip
    todo = [p for p in want if p not in done]
    if a.limit:
        todo = todo[: a.limit]
    wait_for_server()
    print(
        "target %d | already done %d | this run %d | workers %d | max_tokens %d"
        % (len(want), len(done), len(todo), a.workers, a.max_tokens),
        flush=True,
    )
    if not todo:
        return
    prog = open(os.path.join(a.out_dir, "progress.jsonl"), "a")
    t0, n, ok = time.time(), 0, 0
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(one_with_retry, p): p for p in todo}
        for fut in as_completed(futs):
            r = fut.result()
            n += 1
            ok += bool(r["ok"])
            prog.write(json.dumps(r) + "\n")
            prog.flush()
            rate = (time.time() - t0) / n
            print(
                "  %4d/%d  %s  %-3s %6.0fs  %s  ETA %.1f h"
                % (
                    n,
                    len(todo),
                    r["pmid"],
                    "OK" if r["ok"] else "ERR",
                    r.get("seconds", 0),
                    (r.get("errors") or [""])[0][:52],
                    (len(todo) - n) * rate / 3600,
                ),
                flush=True,
            )
    print(
        "\ndone: %d ok, %d failed, %.0f s/paper wall clock"
        % (ok, n - ok, (time.time() - t0) / max(n, 1))
    )


main()
