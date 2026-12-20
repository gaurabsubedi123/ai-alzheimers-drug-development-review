"""Keyword rules used to group free-text fields into categories.

These are the rules reported in Supplementary File S4. They are first-pass
rules: a blind hand check found them precise but incomplete for limitations
and trial tasks, so those counts are minimums.
"""

import re

# Target -> CADRO category (Cummings et al., 2026 pipeline report)
CADRO = [
    ("Amyloid-beta", r"amyloid|aβ|abeta|a-beta|\bapp\b|bace|secretase|psen|presenilin|adam10"),
    ("Tau", r"\btau|mapt|gsk-?3|cdk5|p-?tau|neurofibril|dyrk1a"),
    (
        "Neurotransmitter receptors/enzymes",
        r"cholinesterase|\bache\b|\bbche\b|cholin|nmda|grin|glutamat|serotonin|5-ht|\bhtr\d|dopamin|\bdrd\d|muscarin|nicotinic|chrn|gaba(?!rap)|adrenergic|histamin|monoamine|\bmao|\bgrm\d|\bgabr|\bslc6a|\bslc1a|opioid|cannabin|\bcnr\d|sigma|melaton|orexin|adenosine|\badora",
    ),
    (
        "Inflammation/immune",
        r"trem2|cd33|nlrp3|inflamm|microgli|\bil-?\d|\bil\d|tnf|nf-?κb|nfkb|cytokine|complement|c1q|\bc3\b|tlr\d|cox-?2|ptgs2|stat3|spi1|inpp5d|cx3cr1|immun|ptpn|\bjak\d|tyk2|\bcxc|\bccl\d|\bccr\d|\bfpr\d|cd36|\bgfap|astrocyt|leukotrien|\bpad\d|deiminase|galectin|\blgals|\bcsf1r|\bp2y|\bp2x",
    ),
    (
        "APOE/lipids",
        r"apoe|apolipoprotein|lipid|cholesterol|\bclu\b|clusterin|abca7|\blrp1|sorl1|\bapoc|\bapoa|\bpon\d|\bldlr|\bpla2|sphingo|ceramide",
    ),
    ("Oxidative stress", r"oxidat|nrf2|nfe2l2|\bsod\d|\bros\b|keap1|hmox1|antioxid"),
    (
        "Metabolism/bioenergetics",
        r"insulin|glucose|mitochond|ampk|ppar|glp-?1|mtor|metabol|diabet|pgc-?1|mitophag|pink1|parkin|\bnduf|\bopa1|trap1|spg7|\bdld\b|\bpdh|\bgot\d|\bbcat|\bbdh\d|\bfbp\d|ketone|nad\+?|\bnadsyn|\bcox\d|oxphos|respirat",
    ),
    (
        "Synaptic plasticity/neuroprotection",
        r"synap|bdnf|trkb|ntrk2|neuroprotect|psd-?95|snap25|pde\d|phosphodiesterase",
    ),
    (
        "Proteostasis/proteinopathy",
        r"autophag|proteasom|ubiquit|\bhsp\d|chaperon|tdp-?43|synuclein|snca|lysosom|trpml|gabarap|\bhspa\d|\batg\d|\blc3|cathepsin|\bctsh?\b|\bctsd\b|er stress|endoplasmic reticulum stress|unfolded protein|dnajb|brichos|transthyretin|\bpsm[abcd]|sumo|aggregat|huntingtin",
    ),
    ("Growth factors/hormones", r"estrogen|\besr\d|\bngf\b|\bigf|growth factor|hormon|\begfr"),
    (
        "Vascular",
        r"vascular|vegf|angiotens|\bace2?\b|endotheli|blood-brain barrier|\bagtr|\bmmp\d|pericyte",
    ),
    (
        "Epigenetic",
        r"hdac|epigen|methylat|dnmt|sirt|\bfto\b|ythdf|\bmettl|mirna|microrna|\bmir\d|lncrna|neat1|non-coding",
    ),
    ("Circadian rhythm", r"circadian|\bclock\b|\bbmal|\bper\d|\bcry\d|sleep"),
    ("Gut-brain axis", r"gut|microbio|microbiota|bacteri"),
    ("Cell death", r"apoptos|caspase|bcl-?2|\btp53|\bp53|necropt|ferropt"),
]

# Target name harmonization before counting individual targets
TARGET_ALIASES = [
    (r"^(amyloid[- ]?(beta|β)|aβ\d*|abeta\d*|amyloid)\b.*", "Amyloid-beta"),
    (r"^(tau|mapt|tau protein|p-?tau.*|hyperphosphorylated tau.*)$", "Tau/MAPT"),
    (r"^(acetylcholinesterase.*|ache)$", "AChE"),
    (r"^(butyrylcholinesterase.*|bche)$", "BChE"),
    (r"^(bace-?1.*|β-secretase.*|beta-secretase.*)$", "BACE1"),
    (r"^(gsk-?3β?|gsk3b|glycogen synthase kinase.*)$", "GSK-3β"),
    (r"^(apoe\d?|apolipoprotein e.*)$", "APOE"),
    (r"^(app|amyloid precursor protein.*)$", "APP"),
]
# disease or brain-region words that are not molecular targets
NOT_A_TARGET = r"alzheimer|dementia|cognitive|hippocamp|cortex|amygdala|neurodegenerat|parkinson|disease$|brain|schizophren"

# Approved AD drugs, left out of the repurposing count
AD_DRUGS = {
    "donepezil",
    "galantamine",
    "rivastigmine",
    "memantine",
    "lecanemab",
    "aducanumab",
    "donanemab",
    "tacrine",
    "huperzine a",
    "solanezumab",
    "gantenerumab",
}

DATASETS = [
    ("ADNI", r"adni|neuroimaging initiative"),
    ("UK Biobank", r"uk biobank"),
    ("GEO", r"\bgse\d|gene expression omnibus|\bgeo\b"),
    ("ROSMAP", r"rosmap|religious orders|rush memory"),
    ("NACC", r"\bnacc\b|national alzheimer.s coordinating"),
    ("AIBL", r"aibl"),
    ("OASIS", r"oasis"),
    ("A4/LEARN", r"\ba4\b|anti-amyloid treatment in asymptomatic"),
    ("AMP-AD", r"amp-ad|msbb|mount sinai brain bank|mayo"),
    ("DrugBank", r"drugbank"),
    ("ChEMBL", r"chembl"),
    ("PubChem", r"pubchem"),
    ("STRING", r"\bstring\b(?!ent)"),
    ("KEGG", r"kegg"),
    (
        "Health records/claims",
        r"electronic health|\behr\b|claims|medicare|optum|marketscan|truveta|insurance|health record",
    ),
    (
        "Completed-trial data",
        r"clinical trial data|trial data|clinicaltrials\.gov|critical path|c-path|codr|pooled.*trial",
    ),
]

MODALITIES = [
    ("MRI", r"\bmri\b|magnetic resonance|structural imaging|t1-weighted"),
    ("PET", r"\bpet\b|positron"),
    ("Blood/plasma", r"plasma|serum|blood"),
    ("CSF", r"\bcsf\b|cerebrospinal"),
    (
        "Genetic/omics",
        r"gene expression|transcript|genom|snp|gwas|rna-?seq|methylation|proteom|metabolom",
    ),
    ("EEG/MEG", r"\beeg\b|\bmeg\b|electroenceph"),
    ("Speech/language", r"speech|voice|(?<!large )language(?! model)|linguistic|audio"),
    ("Retina/eye", r"retina|retinal|\boct\b|\beyes?\b|ocular"),
    (
        "Digital/wearable",
        r"wearable|smartphone|digital (biomarker|marker|cognitive|assessment|device)|actigraph|\bgait\b|keystroke|mobile app",
    ),
    (
        "Clinical/cognitive scores",
        r"mmse|cognitive (test|score)|neuropsych|clinical data|demograph|cdr",
    ),
]

LIMITATIONS = [
    ("Small sample size", r"small sample|limited sample|sample size|small (cohort|number|dataset)"),
    (
        "No external validation",
        r"external validation|independent (cohort|dataset|validation)|not (been )?validated|validation in (other|independent|larger)|generali[sz]",
    ),
    (
        "No experimental confirmation",
        r"experimental validation|wet[- ]lab|in vivo|in vitro|experimentally (validated|verified|confirmed)|further experiment",
    ),
    (
        "Cross-sectional or retrospective",
        r"cross-sectional|retrospective|causal|observational|confound",
    ),
    (
        "Limited cohort diversity",
        r"divers|ethnic|racial|white|caucasian|representativ|population (bias|specific)",
    ),
    (
        "Data quality or heterogeneity",
        r"missing data|data quality|heterogene|batch effect|noise|imbalanc",
    ),
    (
        "Single site or dataset",
        r"single (cent|site|dataset|cohort|database)|one (dataset|cohort)|only (one|adni)",
    ),
    ("Interpretability", r"interpretab|black[- ]box|explainab"),
    ("Short follow-up", r"follow-up|longitudinal"),
]

TRIAL_TASKS = [
    ("Predict progression or conversion", r"progress|conver|decline|trajector"),
    (
        "Enrichment or participant selection",
        r"enrich|(patient|participant|subject) selection|select(ing)? (patients|participants|subjects)|recruit|eligib|stratif|identify (participants|patients)|pre-?screen",
    ),
    (
        "Trial emulation in real-world data",
        r"emulat|real-world|electronic health|claims|target trial|risk of (ad|dementia).*(drug|medication)|associated with (reduced|lower)",
    ),
    (
        "Sample size or trial efficiency",
        r"sample size|statistical power|trial (cost|efficien)|cost[- ]effective|reduce (the )?(number|cost)",
    ),
    ("Outcome measurement", r"endpoint|outcome measure|digital (marker|biomarker)|composite"),
    ("Safety monitoring", r"aria|safety|adverse"),
]

# AI method names: free-text aliases (Supplementary File S3)
METHOD_ALIASES = {
    "random forest": "random forest",
    "rf": "random forest",
    "support vector machine": "support vector machine",
    "svm": "support vector machine",
    "logistic regression": "logistic regression",
    "lr": "logistic regression",
}


def compile_rules(rules):
    return [(name, re.compile(pattern, re.I)) for name, pattern in rules]


def match(text, compiled):
    """Names of every rule whose pattern appears in text."""
    return [name for name, rx in compiled if rx.search(str(text))]
