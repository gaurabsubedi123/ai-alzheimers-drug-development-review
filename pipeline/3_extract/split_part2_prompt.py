"""Split the Part 2 extraction prompt into Part 2a (E-F) and Part 2b (G and R).

The shared header and closing checks are kept; only the requested fields change.
"""

import os, re

HERE = os.path.dirname(os.path.abspath(__file__))
PROMPTS = os.path.join(HERE, "..", "..", "prompts")
SRC = os.path.join(PROMPTS, "Extraction_Prompt_v3_2_part2.txt")

FIELDS_A = "E1 E2 E3 E4 E5 F1 F2 F3 F4 F5 F6 F7"
FIELDS_B = "G1 G2 G3 R1 R2 R3 R4 R5 R6"

text = open(SRC).read()
lines = text.split("\n")


def line_index(pred, start=0):
    for i in range(start, len(lines)):
        if pred(lines[i]):
            return i
    raise SystemExit("could not locate a required marker in " + SRC)


i_ask = line_index(lambda l: l.startswith("=== THIS CALL ASKS FOR PART"))

i_secE = line_index(lambda l: l.startswith("SECTION E:"), i_ask)

i_secG = line_index(lambda l: l.startswith("SECTION G:"), i_secE)

i_final = line_index(lambda l: l.startswith("FINAL CHECK BEFORE RESPONDING"))

header = "\n".join(lines[:i_ask]).rstrip() + "\n"

body_EF = "\n".join(lines[i_secE - 1 : i_secG - 1]).rstrip() + "\n"
body_GR = "\n".join(lines[i_secG - 1 : i_final - 1]).rstrip() + "\n"
tail = "\n".join(lines[i_final - 1 :]).rstrip() + "\n"


def ask_block(part, total, fields):
    return (
        "\n=== THIS CALL ASKS FOR PART %s OF %s ===\n\n"
        "Return a JSON object containing ONLY these fields: %s\n\n"
        "Do NOT include any other field. Do not add commentary before or after "
        "the JSON.\nA complete object with every field listed above is required "
        "- an object that\nstops early is unusable.\n\n" % (part, total, fields)
    )


out_a = header + ask_block("2a", "3", FIELDS_A) + body_EF + "\n" + tail
out_b = header + ask_block("2b", "3", FIELDS_B) + body_GR + "\n" + tail

pa = os.path.join(PROMPTS, "Extraction_Prompt_v3_2_part2a.txt")
pb = os.path.join(PROMPTS, "Extraction_Prompt_v3_2_part2b.txt")
open(pa, "w").write(out_a)
open(pb, "w").write(out_b)

for p, flds in ((pa, FIELDS_A), (pb, FIELDS_B)):
    t = open(p).read()
    missing = [f for f in flds.split() if not re.search(r"\b%s\b" % f, t)]
    print(
        "%-42s %7d chars  %2d fields  %s"
        % (
            os.path.basename(p),
            len(t),
            len(flds.split()),
            "OK" if not missing else "MISSING FROM BODY: %s" % missing,
        )
    )

print("\n(part2 original was %d chars; 2a+2b = %d)" % (len(text), len(out_a) + len(out_b)))
