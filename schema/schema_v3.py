"""
schema_v3.py  -  single source of truth for the extraction JSON (prompt v3).

Used by:
  * validate_json.py   (checks a paper JSON against the schema)
  * build_tables.py    (normalises key-name drift so tables never silently drop rows)
  * run_extraction.py  (validates model output and retries on schema errors)
"""
import re, json

FIELD_ORDER = (
    ["A%d" % i for i in range(1, 7)] + ["B%d" % i for i in range(1, 11)] +
    ["C1", "C1b"] + ["C%d" % i for i in range(2, 9)] +
    ["D%d" % i for i in range(1, 5)] +
    ["E%d" % i for i in range(1, 6)] + ["F%d" % i for i in range(1, 8)] +
    ["G1", "G2", "G3"] + ["R%d" % i for i in range(1, 7)]
)

# Fields added after the first corpus was extracted. They are validated when
# present but never required, so the 131 v3.1 extractions stay valid.
OPTIONAL_FIELDS = {"C1b"}

# ---- kinds ---------------------------------------------------------------
STR_FIELDS   = {"A1", "A2", "A3", "A4", "A5", "C6", "F2", "R1", "R3"}
LIST_STR     = {"A6", "B1", "B2", "B3", "B4", "B6", "B8", "B9", "B10", "C1", "C2", "C3",
                "C5", "D1", "D2", "D4", "E2", "E4", "E5", "F3", "F4", "R2", "R5", "R6"}
LIST_DICT    = {"B5", "B7", "C1b", "C4", "D3", "E3", "G1", "G2", "R4"}
DICT_FIELDS  = {"C7", "C8", "E1", "F1", "F5", "F6", "F7", "G3"}

# ---- fixed key names for every dict-entry field --------------------------
ENTRY_KEYS = {
    "B5": ["study_reference", "what_was_counted", "exact_number", "unit", "context"],
    "B7": ["study_reference", "metric_name", "exact_value", "model_method",
           "dataset_test_set_cohort", "comparator_baseline", "comparator_value",
           "uncertainty", "p_value"],
    "C1b": ["stage", "ai_method", "ai_method_family", "what_it_did",
            "study_reference"],
    "C4": ["drug_compound", "status"],
    "D3": ["study_reference", "what_was_counted", "exact_number", "unit", "group_cohort", "context"],
    "E3": ["study_reference", "outcome_metric", "exact_value", "unit", "group_condition",
           "comparator_control", "comparator_value", "sample_size", "uncertainty", "p_value",
           "dose", "timepoint_duration", "method"],
    "G1": ["study_reference", "result_type", "metric_outcome", "exact_value", "unit",
           "method_model_drug_group", "dataset_cohort_condition", "comparator_control",
           "comparator_value", "uncertainty", "p_value", "sample_size",
           "timepoint_duration", "context"],
    "G2": ["study_reference", "metric_outcome", "proposed_method_group", "proposed_value",
           "comparator_baseline", "comparator_value", "difference_improvement",
           "statistical_significance"],
    "R4": ["stage", "exact_number", "unit", "details"],
}
OPTIONAL_ENTRY_KEYS = ["source", "figure_estimate", "note"]

DICT_KEYS = {
    "C7": ["used", "software", "details"],
    "C8": ["used", "details"],
    "E1": ["score", "highest_validation_level", "justification"],
    "F1": ["primary_section", "secondary_sections"],
    "F5": ["score", "justification"],
    "F6": ["priority", "justification"],
    "F7": ["decision", "justification"],
    "G3": ["score", "justification", "numerical_evidence_types_present",
           "important_numerical_information_missing"],
}

# ---- controlled vocabularies ---------------------------------------------
ENUMS = {
    "A5": ["Primary Research", "Review", "Systematic Review", "Meta-Analysis", "Perspective",
           "Commentary", "Methodology", "Not stated"],
    "A6": ["Computational only", "Computational + In vitro", "Computational + In vivo",
           "Computational + Clinical validation", "Literature review", "Mixed", "Not stated"],
    "C1": ["Target Identification", "Target Validation", "Hit/Lead Discovery / Virtual Screening",
           "Lead Optimization", "De Novo Drug Design", "Drug Repurposing / Repositioning",
           "ADMET / Toxicity / BBB Prediction", "Biomarker Discovery",
           "Clinical Trial Design / Optimization", "Combination Therapy Design",
           "Full Pipeline / Multiple Stages", "Not stated"],
    "C6": ["AD only", "AD + other dementias", "AD + aging", "broader neurodegeneration",
           "pan-disease approach", "Not stated"],
    "D4": ["Human data", "Mouse model", "Cell line", "In silico only", "Multiple", "Other",
           "Not stated"],
    "C1b.ai_method_sentinels": ["No AI method used at this stage", "Not stated"],
    # The extracting model assigns the family, because a named model
    # ("MDCT-DTA", "KronRLS") cannot be classified from its name alone - 31% of
    # the 131 corpus's method strings are such names.
    "C1b.ai_method_family": [
        "Transformer / LLM", "Pretrained / foundation model",
        "Graph neural network", "Convolutional network", "Recurrent network",
        "Attention / other architecture", "Other neural network",
        "Generative model", "Reinforcement learning", "Tree ensemble / ensemble",
        "SVM", "Classical statistical ML", "Clustering / similarity",
        "Knowledge graph / embedding", "NLP (non-LLM)", "Optimisation / search",
        "Training strategy", "No AI at this stage", "Not stated"],
    "C7.used": ["Yes", "No", "Not stated"],
    "C8.used": ["Yes", "No", "Not stated"],
    "E1.score": ["1", "2", "3", "4", "5", "Not applicable"],
    "F1.section": ["AI for Target Identification & Validation", "AI for Drug Repurposing",
                   "AI for Lead Discovery & Virtual Screening", "AI for De Novo Molecular Design",
                   "AI for ADMET & Toxicity Prediction", "AI for Biomarker Discovery",
                   "AI for Clinical Trial Optimization", "Multi-omics & Network-Based Approaches",
                   "LLMs & Generative AI in Drug Development", "Knowledge Graphs & Data Integration",
                   "Explainable AI in Drug Development", "Digital Twins & Precision Medicine",
                   "Combination Therapy Design", "Introduction / Background", "Not stated"],
    "F5.score": ["1", "2", "3", "4", "5"],
    "F6.priority": ["MUST CITE", "SHOULD CITE", "OPTIONAL CITE"],
    "F7.decision": ["YES", "SKIM", "NO"],
    "G3.score": ["0", "1", "2", "3", "4", "5"],
    "R1": ["Narrative review", "Systematic review", "Meta-analysis", "Other", "Not stated",
           "Not applicable"],
    "C4.status": ["approved", "clinical trial", "preclinical", "novel", "other", "Not stated"],
}

ENUMS["C1b.stage"] = ENUMS["C1"]

# ---- alias maps (old / drifted key -> canonical key) ---------------------
def _k(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")

ALIASES = {
    "study_reference": ["study", "study_ref", "study_refs", "reviewed_study", "study_context",
                        "reference", "ref", "refs", "study_label"],
    "exact_number": ["number", "size", "exact_size", "data_size", "reported_size",
                     "training_input_size", "training_or_input_size", "count", "exact_count"],
    "what_was_counted": ["counted", "what_counted", "model_or_data", "training_data",
                         "screening_units"],
    "context": ["brief_context", "additional_data", "detail", "details_context", "description"],
    "uncertainty": ["confidence_interval_sd_se_range", "confidence_interval", "ci_sd_se_range",
                    "sd_se_ci_range", "confidence_interval_sd_se", "ci"],
    "p_value": ["p_value_or_significance", "p", "pvalue", "p_value_significance"],
    "model_method": ["model", "method", "model_or_method"],
    "dataset_test_set_cohort": ["dataset_test_set", "dataset", "test_set", "cohort",
                                "dataset_cohort"],
    "group_cohort": ["group", "cohort_group"],
    "drug_compound": ["drug", "drugs", "drug_or_compound", "compound", "compounds",
                      "drug_compound_name"],
    "outcome_metric": ["outcome", "metric", "outcome_metric_name"],
    "group_condition": ["group", "condition", "group_or_condition"],
    "comparator_control": ["comparator", "control"],
    "timepoint_duration": ["duration_timepoint", "timepoint", "duration"],
    "difference_improvement": ["difference_improvement_explicitly_stated", "difference",
                               "improvement"],
    "metric_outcome": ["metric", "outcome", "metric_or_outcome"],
    "method_model_drug_group": ["method_model_drug_group", "method", "model", "drug_group"],
    "dataset_cohort_condition": ["dataset_cohort", "dataset", "condition", "cohort_condition"],
    "proposed_method_group": ["proposed_method", "proposed_group", "method_group"],
    "primary_section": ["primary", "primary_review_section"],
    "secondary_sections": ["secondary", "secondary_review_sections"],
    "highest_validation_level": ["level", "validation_level", "highest_level"],
    "justification": ["reason", "rationale"],
    "stage": ["step", "record_stage"],
}
_ALIAS_LOOKUP = {}
for canon, alist in ALIASES.items():
    _ALIAS_LOOKUP[_k(canon)] = canon
    for a in alist:
        _ALIAS_LOOKUP.setdefault(_k(a), canon)


# ---- field-specific aliases (v2-style output -> v3 keys) -------------------------------
_U = ["confidence_interval", "confidence_interval_sd_se_range", "ci", "sd_range", "range", "sd", "se"]
FIELD_ALIASES = {
    "B5": {"number": "exact_number", "value": "exact_number", "exact_size": "exact_number", "size": "exact_number",
           "what": "what_was_counted", "counted": "what_was_counted", "training_data": "what_was_counted",
           "model": "what_was_counted", "study": "study_reference"},
    "B7": {"value": "exact_value", "model": "model_method", "metric": "metric_name", "dataset": "dataset_test_set_cohort",
           "comparator": "comparator_baseline", "study": "study_reference", **{k: "uncertainty" for k in _U}},
    "C4": {"drug": "drug_compound", "compound": "drug_compound", "drug_or_compound": "drug_compound"},
    "D3": {"number": "exact_number", "value": "exact_number", "what": "what_was_counted", "counted": "what_was_counted",
           "group": "group_cohort", "cohort": "group_cohort", "study": "study_reference"},
    "E3": {"outcome": "outcome_metric", "metric": "outcome_metric", "value": "exact_value", "group": "group_condition",
           "condition": "group_condition", "comparator": "comparator_control", "study": "study_reference",
           "duration_timepoint": "timepoint_duration", **{k: "uncertainty" for k in _U}},
    "G1": {"metric": "metric_outcome", "value": "exact_value", "method": "method_model_drug_group",
           "dataset": "dataset_cohort_condition", "comparator": "comparator_control", "brief_context": "context",
           "study": "study_reference", **{k: "uncertainty" for k in _U}},
    "G2": {"metric": "metric_outcome", "comparator": "comparator_baseline", "comparators": "comparator_baseline",
           "comparator_group": "comparator_baseline", "proposed_method": "proposed_method_group",
           "proposed": "proposed_method_group", "proposed_group": "proposed_method_group",
           "significance": "statistical_significance", "difference": "difference_improvement",
           "improvement": "difference_improvement", "study": "study_reference"},
    "R4": {"number": "exact_number", "what": "stage", "context": "details"},
}
DICT_ALIASES = {"C8": {"description": "details"}, "C7": {"description": "details"},
                "E1": {"level": "highest_validation_level", "reason": "justification"}}
PLACEHOLDERS = ("not stated", "not applicable")

REF_RE = re.compile(r"\[\d+(?:\s*[,–\-]\s*\d+)*\]")

def canon_key(k):
    return _ALIAS_LOOKUP.get(_k(k), _k(k))

def normalize_entry(field, entry):
    """Map drifted key names onto the canonical keys. Unknown keys are kept under 'note'."""
    if not isinstance(entry, dict):
        return entry
    want = ENTRY_KEYS[field]
    out = {}
    extras = []
    for k, v in entry.items():
        ck = FIELD_ALIASES.get(field, {}).get(_k(k)) or (_k(k) if _k(k) in want else canon_key(k))
        if ck in want or ck in OPTIONAL_ENTRY_KEYS:
            if ck in out and out[ck] not in ("", None, "Not stated"):
                extras.append("%s: %s" % (k, v))
            else:
                out[ck] = v
        else:
            extras.append("%s: %s" % (k, v))
    # pull a [nn] reference out of free-text context/what_was_counted when missing
    if "study_reference" in want and not out.get("study_reference"):
        m = REF_RE.search(" ".join(str(entry.get(k, "")) for k in entry))
        if m:
            out["study_reference"] = m.group(0)
    if extras:
        out["note"] = ("; ".join(extras) if "note" not in out else out["note"] + "; " + "; ".join(extras))
    for k in want:
        out.setdefault(k, "Not stated" if k != "study_reference" else "Not applicable")
    return out

def _split_label(txt):
    """'Training set: 6,771' -> ('Training set', '6,771'); otherwise (txt, None)"""
    if ": " in txt:
        a, b = txt.rsplit(": ", 1)
        return a.strip(), b.strip()
    return txt.strip(), None

def _fix_string_items(field, items):
    out, has_dict = [], any(isinstance(x, dict) for x in items)
    for x in items:
        if not isinstance(x, str):
            out.append(x); continue
        low = x.strip().lower()
        if low.startswith(PLACEHOLDERS):
            if not has_dict:
                out.append("Not applicable" if low.startswith("not applicable") else "Not stated")
            continue
        if field == "C4":
            n, st = _split_label(x)
            out.append({"drug_compound": n, "status": st or "Not stated"})
        elif field in ("B5", "D3"):
            n, v = _split_label(x)
            out.append({"what_was_counted": n, "exact_number": v or "Not stated"})
        elif field == "R4":
            n, v = _split_label(x)
            out.append({"stage": n, "exact_number": v or "Not stated"})
        else:
            out.append({"note": x})
    return out or [("Not stated")]

_A5 = {"editorial": "Commentary", "letter": "Commentary", "opinion": "Perspective", "narrative review": "Review",
       "literature review": "Review", "scoping review": "Review", "primary study": "Primary Research",
       "original research": "Primary Research"}

def _canon_enum(val, allowed):
    """case-insensitive match; also 'Value (extra text)' -> 'Value'"""
    if isinstance(val, str):
        v = val.strip().lower()
        for a in allowed:
            if v == a.lower():
                return a
        for a in sorted(allowed, key=len, reverse=True):
            al = a.lower()
            if v.startswith(al + " (") or v.startswith(al + " -") or v.startswith(al + ";"):
                return a
    return val

def _status(st):
    if not isinstance(st, str): return st
    low = st.strip().lower()
    for key, canon in (("fda-approved", "approved"), ("fda approved", "approved"), ("approved", "approved"),
                       ("clinical trial", "clinical trial"), ("clinical", "clinical trial"),
                       ("preclinical", "preclinical"), ("novel", "novel"), ("other", "other"),
                       ("not stated", "Not stated")):
        if low.startswith(key):
            return canon if low == key or len(low) == len(key) else canon + "; " + st.strip()
    return st

def normalize_paper(d):
    """Return a copy of a paper JSON with all dict-entry fields / dict fields key-normalised
    and v2-style values (strings in object lists, stringified lists, casing) repaired."""
    out = {}
    for f in FIELD_ORDER:
        v = d.get(f)
        if f in LIST_DICT:
            if isinstance(v, str): v = [v]
            if isinstance(v, list):
                v = _fix_string_items(f, v)
                out[f] = [normalize_entry(f, e) if isinstance(e, dict) else e for e in v]
            else:
                out[f] = v
        elif f in DICT_FIELDS:
            if f == "E1" and isinstance(v, str):
                v = {"score": "Not applicable" if v.lower().startswith("not applicable") else "Not stated",
                     "highest_validation_level": v, "justification": v}
            if isinstance(v, dict):
                nv = {}
                for k, x in v.items():
                    ck = DICT_ALIASES.get(f, {}).get(_k(k)) or canon_key(k)
                    if ck in nv and nv[ck] not in ("", None, "Not stated"): continue
                    nv[ck] = x
                for k in DICT_KEYS[f]:
                    nv.setdefault(k, "Not stated" if k not in ("secondary_sections",) else [])
                extra = {k: x for k, x in nv.items() if k not in DICT_KEYS[f]}
                for k in extra: del nv[k]
                if extra and "justification" in nv and isinstance(nv["justification"], str):
                    nv["justification"] += " | " + "; ".join("%s: %s" % kv for kv in extra.items())
                if f in ("E1", "F5", "F6", "F7", "G3") and "score" in nv and nv["score"] is not None:
                    nv["score"] = str(nv["score"])
                out[f] = nv
            elif v is None and f not in d:
                # 11 Nov 2026: 110 of the 1,948 extractions stopped early and simply
                # lack the tail fields (G2/G3/R1-R6 mostly). An absent dict field means
                # "the model never answered it" -- same meaning as Not stated -- so emit
                # the canonical empty dict rather than None, which crashed every caller
                # that did d["G3"].get(...). Papers that DID answer are untouched.
                nv = {k: ("Not stated" if k not in ("secondary_sections",) else []) for k in DICT_KEYS[f]}
                out[f] = nv
            else:
                out[f] = v
        elif v is None and f not in d:
            out[f] = [] if (f in LIST_STR or f in LIST_DICT) else ""
        else:
            out[f] = v
    # enum repair
    for e in out.get("C4") or []:
        if isinstance(e, dict): e["status"] = _status(e.get("status"))
    if isinstance(out.get("R1"), str):
        r = out["R1"].strip()
        r = "Other: " + r[7:-1] if r.lower().startswith("other (") and r.endswith(")") else r
        out["R1"] = _canon_enum(r, ENUMS["R1"])
    if isinstance(out.get("A5"), str):
        out["A5"] = _A5.get(out["A5"].strip().lower(), _canon_enum(out["A5"], ENUMS["A5"]))
    if isinstance(out.get("C6"), str):
        out["C6"] = _canon_enum(out["C6"], ENUMS["C6"])
    for f in ("A6", "C1", "D4"):
        v = out.get(f)
        if isinstance(v, str): v = [v]
        if isinstance(v, list):
            v = [_canon_enum(x, ENUMS[f]) for x in v if not (isinstance(x, str) and x.lower().startswith("note"))]
            out[f] = v or ["Not stated"]
    if isinstance(out.get("F1"), dict):
        for k in ("primary_section",):
            out["F1"][k] = _canon_enum(out["F1"].get(k), ENUMS["F1.section"])
        sec = out["F1"].get("secondary_sections")
        if isinstance(sec, str): sec = [] if sec.lower().startswith("not") else [sec]
        out["F1"]["secondary_sections"] = [_canon_enum(x, ENUMS["F1.section"]) for x in (sec or [])
                                           if x != out["F1"].get("primary_section")]
    return out
