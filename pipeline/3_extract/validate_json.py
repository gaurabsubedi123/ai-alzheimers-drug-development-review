"""Strict schema check for extraction JSON files.

Usage: python validate_json.py file1.json [file2.json ...]; exit code 0 means all valid.
"""

import sys, json
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "schema"))
from schema_v3 import *


def _enum_ok(val, allowed):
    return isinstance(val, str) and val in allowed


def validate(d, source_level=None):
    errs = []
    if not isinstance(d, dict):
        return ["top level is not a JSON object"]

    missing = [f for f in FIELD_ORDER if f not in d and f not in OPTIONAL_FIELDS]
    extra = [k for k in d if k not in FIELD_ORDER and k not in ("_meta",)]
    if missing:
        errs.append("missing fields: %s" % ", ".join(missing))
    if extra:
        errs.append("unexpected top-level keys: %s" % ", ".join(extra))

    for f in FIELD_ORDER:
        if f not in d:
            continue
        v = d[f]
        if f in STR_FIELDS:
            if not isinstance(v, str) or not v.strip():
                errs.append("%s must be a non-empty string" % f)
        elif f in LIST_STR:
            if not isinstance(v, list) or not v:
                errs.append('%s must be a non-empty list (use ["Not stated"])' % f)
            elif not all(isinstance(x, str) and x.strip() for x in v):
                errs.append("%s must contain only non-empty strings" % f)
        elif f in LIST_DICT:
            if not isinstance(v, list) or not v:
                errs.append(
                    '%s must be a non-empty list (use ["Not stated"] or ["Not applicable"])' % f
                )
            else:
                for i, e in enumerate(v):
                    if isinstance(e, str):
                        if e not in ("Not stated", "Not applicable"):
                            errs.append("%s[%d] is a bare string; entries must be objects" % (f, i))
                        continue
                    want = set(ENTRY_KEYS[f]) | set(OPTIONAL_ENTRY_KEYS)
                    ks = set(e)
                    if set(ENTRY_KEYS[f]) - ks:
                        errs.append(
                            "%s[%d] missing keys: %s" % (f, i, sorted(set(ENTRY_KEYS[f]) - ks))
                        )
                    if ks - want:
                        errs.append("%s[%d] unknown keys: %s" % (f, i, sorted(ks - want)))
                    for k, x in e.items():
                        if k != "figure_estimate" and not isinstance(x, str):
                            errs.append("%s[%d].%s must be a string" % (f, i, k))
        elif f in DICT_FIELDS:
            if not isinstance(v, dict):
                errs.append("%s must be an object" % f)
            else:
                keys = set(DICT_KEYS[f])
                if set(v) - keys:
                    errs.append("%s unknown keys: %s" % (f, sorted(set(v) - keys)))
                if keys - set(v):
                    errs.append("%s missing keys: %s" % (f, sorted(keys - set(v))))

    def chk(path, val, key):
        if not _enum_ok(val, ENUMS[key]):
            errs.append("%s = %r not in allowed values" % (path, val))

    if isinstance(d.get("A5"), str):
        chk("A5", d["A5"], "A5")
    if isinstance(d.get("C6"), str):
        chk("C6", d["C6"], "C6")
    for f in ("A6", "C1", "D4"):
        if isinstance(d.get(f), list):
            for x in d[f]:
                if isinstance(x, str) and x not in ENUMS[f]:
                    errs.append("%s value %r not in allowed values" % (f, x))
    for f in ("C7", "C8"):
        if isinstance(d.get(f), dict) and "used" in d[f]:
            chk("%s.used" % f, d[f]["used"], f + ".used")
    if isinstance(d.get("E1"), dict) and "score" in d["E1"]:
        chk("E1.score", d["E1"]["score"], "E1.score")
    if isinstance(d.get("F5"), dict) and "score" in d["F5"]:
        chk("F5.score", d["F5"]["score"], "F5.score")
    if isinstance(d.get("F6"), dict) and "priority" in d["F6"]:
        chk("F6.priority", d["F6"]["priority"], "F6.priority")
    if isinstance(d.get("F7"), dict) and "decision" in d["F7"]:
        chk("F7.decision", d["F7"]["decision"], "F7.decision")
    if isinstance(d.get("G3"), dict) and "score" in d["G3"]:
        chk("G3.score", d["G3"]["score"], "G3.score")
    if isinstance(d.get("F1"), dict):
        p = d["F1"].get("primary_section")
        if p not in ENUMS["F1.section"]:
            errs.append("F1.primary_section %r not allowed" % (p,))
        s = d["F1"].get("secondary_sections")
        if not isinstance(s, list):
            errs.append("F1.secondary_sections must be a list")
        else:
            for x in s:
                if x not in ENUMS["F1.section"]:
                    errs.append("F1.secondary_sections value %r not allowed" % (x,))
            if p in s:
                errs.append("F1.secondary_sections repeats the primary section")
    if isinstance(d.get("R1"), str):
        r1 = d["R1"]
        if not (r1 in ENUMS["R1"] or r1.startswith("Other:")):
            errs.append(
                "R1 = %r must be one of %s or 'Other: <short description>'" % (r1, ENUMS["R1"])
            )
    if isinstance(d.get("C4"), list):
        for i, e in enumerate(d["C4"]):
            if isinstance(e, dict) and e.get("status") not in ENUMS["C4.status"]:

                st = str(e.get("status", ""))
                if st.split(";")[0].strip() not in ENUMS["C4.status"]:
                    errs.append(
                        "C4[%d].status %r must start with one of %s" % (i, st, ENUMS["C4.status"])
                    )

    if "C1b" in d and isinstance(d["C1b"], list):
        pairs = [e for e in d["C1b"] if isinstance(e, dict)]
        b1 = [x for x in d.get("B1", []) if isinstance(x, str)]
        sentinels = ENUMS["C1b.ai_method_sentinels"]
        for i, e in enumerate(pairs):
            st = e.get("stage")
            if st not in ENUMS["C1b.stage"]:
                errs.append("C1b[%d].stage %r not in allowed values" % (i, st))
            fam = e.get("ai_method_family")
            if fam not in ENUMS["C1b.ai_method_family"]:
                errs.append("C1b[%d].ai_method_family %r not in allowed values" % (i, fam))
            m = str(e.get("ai_method", "")).strip()
            if m not in sentinels and m not in b1:
                errs.append(
                    "C1b[%d].ai_method %r is not one of the B1 methods "
                    "and not %s" % (i, m, sentinels)
                )
            if (m == "No AI method used at this stage") != (fam == "No AI at this stage"):
                errs.append(
                    "C1b[%d]: ai_method and ai_method_family disagree "
                    "about whether AI was used" % i
                )
            wd = str(e.get("what_it_did", "")).strip()
            if not wd or wd.lower() in ("not stated", "not applicable"):
                errs.append("C1b[%d].what_it_did must say concretely what the " "method did" % i)
            elif len(wd.split()) > 15:
                errs.append("C1b[%d].what_it_did is %d words, max 15" % (i, len(wd.split())))

        c1 = [x for x in d.get("C1", []) if isinstance(x, str) and x != "Not stated"]
        covered = {e.get("stage") for e in pairs}
        for st in c1:
            if st not in covered:
                errs.append("C1 lists stage %r but no C1b object pairs it with a " "method" % st)

        for st in covered:
            if st and st not in c1 and st in ENUMS["C1b.stage"]:
                errs.append("C1b pairs stage %r which is not listed in C1" % st)

    a5 = d.get("A5")
    is_review = a5 in ("Review", "Systematic Review", "Meta-Analysis")
    if a5 == "Primary Research" or a5 in ("Methodology", "Perspective", "Commentary"):
        for f in ("R1", "R3"):
            if d.get(f) != "Not applicable":
                errs.append("%s must be 'Not applicable' for non-review papers" % f)
        for f in ("R2", "R4", "R5", "R6"):
            if d.get(f) != ["Not applicable"]:
                errs.append("%s must be ['Not applicable'] for non-review papers" % f)
    if a5 == "Primary Research":

        if isinstance(d.get("E1"), dict) and d["E1"].get("score") == "Not applicable":
            errs.append(
                "E1.score cannot be 'Not applicable' for Primary Research "
                "- use 1 if the work is computational only"
            )
    if is_review:
        if isinstance(d.get("E1"), dict) and d["E1"].get("score") != "Not applicable":
            errs.append("E1.score must be 'Not applicable' for review papers")

    if isinstance(d.get("C3"), list) and isinstance(d.get("C4"), list):
        c3 = {x.strip().lower() for x in d["C3"] if isinstance(x, str)}
        c4 = {
            str(e.get("drug_compound", "")).strip().lower() for e in d["C4"] if isinstance(e, dict)
        }
        if c3 != {"not stated"} and c4:
            a = sorted(c3 - c4)[:8]
            b = sorted(c4 - c3)[:8]
            if a:
                errs.append("C3 items missing from C4 (first 8): %s" % a)
            if b:
                errs.append("C4 items missing from C3 (first 8): %s" % b)

    if (
        source_level == "FULL TEXT"
        and isinstance(d.get("F7"), dict)
        and d["F7"].get("decision") == "YES"
    ):
        errs.append("F7.decision must not be YES when the source is FULL TEXT")
    return errs


if __name__ == "__main__":
    bad = 0
    for p in sys.argv[1:]:
        try:
            d = json.load(open(p, encoding="utf-8"))
        except Exception as e:
            print("%s: INVALID JSON (%s)" % (p, e))
            bad += 1
            continue
        errs = validate(d)
        if errs:
            bad += 1
            print("%s: %d problem(s)" % (p, len(errs)))
            for e in errs[:40]:
                print("   -", e)
        else:
            print("%s: OK" % p)
    sys.exit(1 if bad else 0)
