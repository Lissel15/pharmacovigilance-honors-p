import os
import time
import pandas as pd
import requests

#VARIABLES CONFIGURATION
PATH = "vocabulary_clean.xlsx"          # Cleaned vocabulary file (output of the cleaning script)
DRUG_NAME = "EXAMPLE"                   # Drug name
TERM_COL = "term"                       # Column with the vocabulary terms
FREQ_COL = "frequency"                  # Column with the term frequencies
OUTPUT_PATH = f"{DRUG_NAME}_vocabulary_with_cui.xlsx"
REQUEST_DELAY = 0.2                     # Seconds between requests
TOP_N = 15                              # Terms shown for manual review
SEARCH_URL = "https://uts-ws.nlm.nih.gov/rest/search/current"


# The API key is read from an environment variable and is never written in the code:
# export UMLS_API_KEY="your_key"
API_KEY = os.environ.get("UMLS_API_KEY")
if not API_KEY:
    raise SystemExit('UMLS_API_KEY is not set. Run: export UMLS_API_KEY="your_key" and try again.')


def search(term, search_type):
    # Return the UMLS hits for one term, ignoring the "NONE" placeholder
    params = {"string": term, "apiKey": API_KEY, "pageSize": 5, "searchType": search_type}
    r = requests.get(SEARCH_URL, params=params, timeout=30)
    r.raise_for_status()
    results = r.json()["result"]["results"]
    return [res for res in results if res["ui"] != "NONE"]


def find_cui(term):
    # 1. Exact match first (most reliable). 
    # 2. Word match as a fallback.
    for search_type in ("exact", "words"):
        hits = search(term, search_type)
        if hits:
            return hits[0]["ui"], hits[0]["name"], search_type
    return None, None, "none"


vocab = pd.read_excel(PATH)

cuis, umls_names, match_types = [], [], []
for term in vocab[TERM_COL].astype(str):
    cui, name, match_type = find_cui(term)
    cuis.append(cui)
    umls_names.append(name)
    match_types.append(match_type)
    time.sleep(REQUEST_DELAY)

vocab["cui"] = cuis
vocab["umls_name"] = umls_names
vocab["match_type"] = match_types
vocab["needs_review"] = vocab["match_type"] != "exact"

# Synonym groups: terms that share the same CUI
groups = (vocab.dropna(subset=["cui"])
          .groupby(["cui", "umls_name"], as_index=False)
          .agg(terms=(TERM_COL, lambda t: "; ".join(sorted(set(t)))),
               distinct_terms=(TERM_COL, "nunique"),
               total_frequency=(FREQ_COL, "sum"))
          .sort_values("total_frequency", ascending=False))

with pd.ExcelWriter(OUTPUT_PATH) as writer:
    vocab.to_excel(writer, sheet_name="vocabulary", index=False)
    groups.to_excel(writer, sheet_name="synonym_groups", index=False)

# Summary for the report
total = len(vocab)
with_cui = vocab["cui"].notna().sum()
print(f"Terms: {total}")
print(f"With CUI: {with_cui} ({with_cui / total * 100:.1f}%)")
print(f"Without CUI: {total - with_cui}")
print(f"Unique CUIs: {vocab['cui'].nunique()}")
print(f"Exact matches: {(vocab['match_type'] == 'exact').sum()}")
print(f"Synonym groups (CUIs with more than one term): {(groups['distinct_terms'] > 1).sum()}")
print(f"\nTop {TOP_N} terms for manual review:")
print(vocab.head(TOP_N)[[TERM_COL, FREQ_COL, "cui", "umls_name", "match_type"]].to_string(index=False))
print(f"\nSaved to: {OUTPUT_PATH}")
