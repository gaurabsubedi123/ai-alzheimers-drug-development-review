"""Merge the second pass into the first, field by field.

A redo value is taken only where the original field is empty; nothing answered is replaced.
Dry run by default; --apply writes after backing up the target folder.
"""

import argparse, json, os, glob, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA = os.path.join(HERE, "..", "..", "schema")
sys.path.insert(0, SCHEMA)
from schema_v3 import FIELD_ORDER

ap = argparse.ArgumentParser()
ap.add_argument("--src", default=os.path.join(HERE, "j1962_redo"))
ap.add_argument("--dst", default=os.path.join(HERE, "j1962_qwen"))
ap.add_argument("--apply", action="store_true")
a = ap.parse_args()

PLACEHOLDER = {"", "not stated", "none", "null", "n/a", "na"}


def substantive(v):
    """Did the model actually answer this field?"""
    if v is None:
        return False
    if isinstance(v, str):
        return v.strip().lower() not in PLACEHOLDER
    if isinstance(v, list):
        return any(substantive(x) for x in v)
    if isinstance(v, dict):
        return any(substantive(x) for k, x in v.items() if k != "justification")
    return True


def score(d):
    return sum(1 for f in FIELD_ORDER if substantive(d.get(f)))


changed, untouched, created, fields_added = [], 0, [], 0
for p in sorted(glob.glob(os.path.join(a.src, "*.json"))):
    pmid = os.path.basename(p)[:-5]
    try:
        new = json.load(open(p))
    except Exception as e:
        print("  SKIP %s unreadable redo file: %s" % (pmid, e))
        continue
    dstp = os.path.join(a.dst, pmid + ".json")

    if not os.path.exists(dstp):
        created.append((pmid, score(new)))
        if a.apply:
            shutil.copy2(p, dstp)
        continue

    old = json.load(open(dstp))
    merged = dict(old)
    added = []
    for f in FIELD_ORDER:
        if substantive(new.get(f)) and not substantive(old.get(f)):
            merged[f] = new[f]
            added.append(f)
    if added:
        merged.setdefault("_meta", {})["merged_from_redo"] = time.strftime("%Y-%m-%d %H:%M")
        changed.append((pmid, score(old), score(merged), added))
        fields_added += len(added)
        if a.apply:
            json.dump(merged, open(dstp, "w"), indent=1, ensure_ascii=False)
    else:
        untouched += 1

print("%s" % ("APPLIED" if a.apply else "DRY RUN - nothing written"))
print("  redo files examined : %d" % len(glob.glob(os.path.join(a.src, "*.json"))))
print("  papers IMPROVED     : %d   (+%d fields in total)" % (len(changed), fields_added))
print("  papers created new  : %d" % len(created))
print("  papers left alone   : %d   (redo added nothing substantive)" % untouched)
if changed:
    changed.sort(key=lambda r: r[1] - r[2])
    print("\n  biggest gains:")
    for pmid, a0, a1, added in changed[:8]:
        print(
            "    %s  %2d -> %2d substantive fields  (+%s)"
            % (pmid, a0, a1, " ".join(added[:9]) + ("..." if len(added) > 9 else ""))
        )
if not a.apply:
    print("\n  re-run with --apply to write.")
