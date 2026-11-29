"""v3_fix2 U0/U1 cohort rebuild from raw Orange Book (P4 + PREREG_v3 §3.1).

Rebuilds U0, U1, RLD exposure assignment, and complete OB-by-application product
index directly from raw preserved Orange Book products.txt:
- P4 fix: target side U0 restricted STRICTLY to Appl_Type == "A" and Type == "RX"
  (NEVER includes DISCN or OTC targets).
- Exact written v2/v3 presentation definition F:
    F = (nfkc_upper_ws(Ingredient), nfkc_upper_ws(DF;Route), nfkc_upper_ws(Strength))
  Restores exact written v2 string normalization (Unicode NFKC, uppercase, trim,
  whitespace collapse) without undocumented coarse norm_form/norm_route collapse
  (PREREG_v3 §3.1: "An undocumented normalization that changes reference uniqueness
  blocks frame finalization").
- RLD uniqueness assessed across ALL RLD=="Yes" products in Orange Book BEFORE
  filtering Appl_Type=="N" or Type in {"RX", "DISCN"} (PREREG_v3 §3.1 steps 1-5).
- Exact exposure rule: RLD.Type=="RX" -> E=0; RLD.Type=="DISCN" -> E=1;
  otherwise -> OUT_OF_SCOPE_RLD_TYPE (OTC never E=0).
- Also exports complete OB product sets indexed by (Appl_Type, Appl_No) so P2
  checks product uniqueness against the ENTIRE application product set.
"""
import argparse
import collections
import csv
import hashlib
import json
import os
import re
import sys
import unicodedata

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DEFAULT_DATA_DIR = os.environ.get("P34_DATA_ROOT", "<DATA_ROOT>")
DEFAULT_OUT_DIR = os.environ.get("P34_WORK", os.path.dirname(os.path.abspath(__file__)))

LEGAL_SUFFIXES = frozenset({
    "INC", "INCORPORATED", "LLC", "LTD", "LIMITED",
    "CORP", "CORPORATION", "CO", "COMPANY", "PLC",
})

VALID_APPL_TYPES = frozenset({"A", "N"})
VALID_TYPES = frozenset({"RX", "DISCN", "OTC"})
VALID_YN = frozenset({"Yes", "No"})


def nfkc_upper_ws(s):
    """Exact v2/v3 string normalization: Unicode NFKC, trim, uppercase, collapse whitespace."""
    if s is None:
        return ""
    s = unicodedata.normalize("NFKC", str(s)).strip().upper()
    return re.sub(r"\s+", " ", s)


def norm_name(s):
    """Unchanged v2/v3 applicant-name normalization."""
    if not s:
        return None
    s = re.sub(r"[^A-Za-z0-9 ]", " ", unicodedata.normalize("NFKC", str(s)).upper())
    toks = [t for t in s.split() if t]
    while toks and toks[-1] in LEGAL_SUFFIXES:
        toks.pop()
    return " ".join(toks) if toks else None


def canonical_f_key(ing, dfroute, strength):
    """Exact written v2/v3 presentation tuple F = (Ingredient, DF;Route, Strength)."""
    return (nfkc_upper_ws(ing), nfkc_upper_ws(dfroute), nfkc_upper_ws(strength))


def exposure_of(rld_type):
    """Exact v3 §3.1 rule: RX->0, DISCN->1, anything else -> None (OUT_OF_SCOPE)."""
    if rld_type == "RX":
        return 0
    if rld_type == "DISCN":
        return 1
    return None


def validate_and_dedup_ob(raw_rows):
    """Validate Orange Book schema, key widths, code sets, and duplicate keys."""
    by_key = {}
    exact_dups = 0
    invalid_rows = []
    for idx, raw in enumerate(raw_rows):
        r = {k.strip(): (v.strip() if v is not None else "") for k, v in raw.items() if k is not None}
        at = r.get("Appl_Type", "")
        ano = r.get("Appl_No", "")
        pno = r.get("Product_No", "")
        typ = r.get("Type", "")
        rld = r.get("RLD", "")
        rs = r.get("RS", "")
        if (
            at not in VALID_APPL_TYPES
            or not re.fullmatch(r"\d{6}", ano)
            or not re.fullmatch(r"\d{3}", pno)
            or typ not in VALID_TYPES
            or rld not in VALID_YN
            or rs not in VALID_YN
        ):
            invalid_rows.append({"row_idx": idx, "key": [at, ano, pno], "type": typ, "rld": rld, "rs": rs})
            continue
        key = (at, ano, pno)
        rec = {
            "Appl_Type": at,
            "Appl_No": ano,
            "Product_No": pno,
            "Ingredient": r.get("Ingredient", ""),
            "DF;Route": r.get("DF;Route", ""),
            "Strength": r.get("Strength", ""),
            "RLD": rld,
            "RS": rs,
            "Type": typ,
            "Applicant": r.get("Applicant", ""),
            "Applicant_Full_Name": r.get("Applicant_Full_Name", ""),
            "TE_Code": r.get("TE_Code", ""),
            "Approval_Date": r.get("Approval_Date", ""),
            "Trade_Name": r.get("Trade_Name", ""),
            "_f_key": list(canonical_f_key(r.get("Ingredient", ""), r.get("DF;Route", ""), r.get("Strength", ""))),
            "_appl_norm": norm_name(r.get("Applicant_Full_Name", "")),
        }
        if key in by_key:
            if by_key[key] == rec:
                exact_dups += 1
            else:
                raise ValueError(f"Conflicting duplicate OB key {key} at row {idx}")
        else:
            by_key[key] = rec
    return list(by_key.values()), {"raw_rows": len(raw_rows), "exact_dups": exact_dups, "invalid_rows": invalid_rows}


def load_ob_file(ob_path):
    with open(ob_path, encoding="utf-8", errors="replace") as f:
        raw_rows = list(csv.DictReader(f, delimiter="~"))
    ob_sha256 = hashlib.sha256(open(ob_path, "rb").read()).hexdigest()
    rows, val_stats = validate_and_dedup_ob(raw_rows)
    val_stats["ob_sha256"] = ob_sha256
    return rows, val_stats


def build_u0_u1(ob_rows):
    """Build U0 (RX ANDA only) and U1 (unique NDA RLD with Type in {RX, DISCN}).

    Uniqueness is assessed across ALL RLD=='Yes' products BEFORE filtering
    Appl_Type=='N' or Type in {'RX', 'DISCN'}.
    """
    # Index ALL OB products by (Appl_Type, Appl_No) for P2 full-application uniqueness
    ob_by_app = collections.defaultdict(list)
    for r in ob_rows:
        app_id = f"{r['Appl_Type']}-{r['Appl_No']}"
        ob_by_app[app_id].append({
            "key": [r["Appl_Type"], r["Appl_No"], r["Product_No"]],
            "Appl_Type": r["Appl_Type"],
            "Appl_No": r["Appl_No"],
            "Product_No": r["Product_No"],
            "Type": r["Type"],
            "RLD": r["RLD"],
            "Ingredient": r["Ingredient"],
            "DF;Route": r["DF;Route"],
            "Strength": r["Strength"],
            "Applicant_Full_Name": r["Applicant_Full_Name"],
            "appl_norm": r["_appl_norm"],
            "Approval_Date": r["Approval_Date"],
            "Trade_Name": r["Trade_Name"],
            "f_key": r["_f_key"],
        })
    for app_id in ob_by_app:
        ob_by_app[app_id].sort(key=lambda x: tuple(x["key"]))

    # Index ALL RLD == "Yes" products across the ENTIRE Orange Book by canonical F
    rld_by_f = collections.defaultdict(list)
    all_rlds = [r for r in ob_rows if r["RLD"] == "Yes"]
    for r in all_rlds:
        f = tuple(r["_f_key"])
        if all(f):
            rld_by_f[f].append(r)

    # P4: Target side U0 strictly Appl_Type == "A" and Type == "RX" with complete F
    all_anda_rx = [r for r in ob_rows if r["Appl_Type"] == "A" and r["Type"] == "RX"]
    all_anda_discn = [r for r in ob_rows if r["Appl_Type"] == "A" and r["Type"] == "DISCN"]
    all_anda_otc = [r for r in ob_rows if r["Appl_Type"] == "A" and r["Type"] == "OTC"]

    incomplete_f = 0
    u0_rows = []
    for r in all_anda_rx:
        if all(r["_f_key"]):
            u0_rows.append(r)
        else:
            incomplete_f += 1

    # Match each U0 RX ANDA to ALL RLD=="Yes" products sharing exact F
    u1_rows = []
    excluded_counts = collections.Counter()
    oos_by_ref_type = collections.Counter()
    oos_by_ref_appl_type = collections.Counter()

    for r in u0_rows:
        f = tuple(r["_f_key"])
        refs = rld_by_f.get(f, [])
        uniq = {(x["Appl_Type"], x["Appl_No"], x["Product_No"]): x for x in refs}
        if len(uniq) == 0:
            excluded_counts["no_rld_match"] += 1
            continue
        if len(uniq) > 1:
            excluded_counts["multi_rld_match"] += 1
            continue
        ref = next(iter(uniq.values()))
        if ref["Appl_Type"] != "N":
            excluded_counts["out_of_scope_rld_appl_type"] += 1
            oos_by_ref_appl_type[f"{ref['Appl_Type']}:{ref['Type']}"] += 1
            continue
        E = exposure_of(ref["Type"])
        if E is None:
            excluded_counts["out_of_scope_rld_type"] += 1
            oos_by_ref_type[ref["Type"]] += 1
            continue

        u1_rows.append({
            "key": [r["Appl_Type"], r["Appl_No"], r["Product_No"]],
            "target_type": r["Type"],
            "ref_key": [ref["Appl_Type"], ref["Appl_No"], ref["Product_No"]],
            "ref_type": ref["Type"],
            "E": E,
            "f_key": list(f),
            "ing": r["_f_key"][0],
            "dfroute_norm": r["_f_key"][1],
            "strength_norm": r["_f_key"][2],
            "ing_raw": r["Ingredient"],
            "dfroute": r["DF;Route"],
            "strength": r["Strength"],
            "ref_ing_raw": ref["Ingredient"],
            "ref_dfroute": ref["DF;Route"],
            "ref_strength": ref["Strength"],
            "appl": r["Applicant_Full_Name"],
            "appl_norm": r["_appl_norm"],
            "ref_appl": ref["Applicant_Full_Name"],
            "ref_appl_norm": ref["_appl_norm"],
            "approval_date": r["Approval_Date"],
            "ref_approval_date": ref["Approval_Date"],
            "trade_name": r["Trade_Name"],
            "ref_trade_name": ref["Trade_Name"],
        })

    u1_rows.sort(key=lambda x: tuple(x["key"]))

    n_e0 = sum(1 for r in u1_rows if r["E"] == 0)
    n_e1 = sum(1 for r in u1_rows if r["E"] == 1)
    n_u1 = len(u1_rows)
    n_u0 = len(u0_rows)

    target_non_rx = sum(1 for r in u1_rows if r["key"][0] != "A" or r["target_type"] != "RX")
    e0_bad_ref = sum(1 for r in u1_rows if r["E"] == 0 and (r["ref_key"][0] != "N" or r["ref_type"] != "RX"))
    e1_bad_ref = sum(1 for r in u1_rows if r["E"] == 1 and (r["ref_key"][0] != "N" or r["ref_type"] != "DISCN"))

    identities = {
        "u0_eq_rx_anda_minus_incomplete_f": n_u0 == len(all_anda_rx) - incomplete_f,
        "u0_partition_conserved": (
            n_u0
            == excluded_counts["no_rld_match"]
            + excluded_counts["multi_rld_match"]
            + excluded_counts["out_of_scope_rld_appl_type"]
            + excluded_counts["out_of_scope_rld_type"]
            + n_e0
            + n_e1
        ),
        "u1_eq_e0_plus_e1": n_u1 == n_e0 + n_e1,
        "all_u1_targets_are_rx_anda": target_non_rx == 0,
        "all_e0_refs_are_rx_nda": e0_bad_ref == 0,
        "all_e1_refs_are_discn_nda": e1_bad_ref == 0,
        "zero_otc_refs_in_u1": sum(1 for r in u1_rows if r["ref_type"] == "OTC") == 0,
    }

    summary = {
        "f_definition": "exact_v2_nfkc_upper_ws(Ingredient, DF;Route, Strength)",
        "n_ob_unique_products": len(ob_rows),
        "n_rld_all": len(all_rlds),
        "n_rld_nda": sum(1 for r in all_rlds if r["Appl_Type"] == "N"),
        "n_rld_anda": sum(1 for r in all_rlds if r["Appl_Type"] == "A"),
        "n_anda_rx": len(all_anda_rx),
        "n_anda_discn_excluded_p4": len(all_anda_discn),
        "n_anda_otc_excluded": len(all_anda_otc),
        "n_u0_rx_anda_complete_f": n_u0,
        "n_u0_incomplete_f_excluded": incomplete_f,
        "exclusions_from_u0": {
            "no_rld_match": excluded_counts["no_rld_match"],
            "multi_rld_match": excluded_counts["multi_rld_match"],
            "out_of_scope_rld_appl_type": excluded_counts["out_of_scope_rld_appl_type"],
            "out_of_scope_rld_appl_type_detail": dict(oos_by_ref_appl_type),
            "out_of_scope_rld_type": excluded_counts["out_of_scope_rld_type"],
            "out_of_scope_rld_type_detail": dict(oos_by_ref_type),
        },
        "U1": n_u1,
        "E0": n_e0,
        "E1": n_e1,
        "identities": identities,
        "all_identities_pass": all(identities.values()),
    }
    return u1_rows, dict(ob_by_app), summary


def main():
    ap = argparse.ArgumentParser(description="Rebuild U0/U1 from raw Orange Book (v3_fix2)")
    ap.add_argument("--data-dir", default=DEFAULT_DATA_DIR)
    ap.add_argument("--outdir", default=DEFAULT_OUT_DIR)
    args = ap.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    ob_path = os.path.join(args.data_dir, "data", "orangebook", "products.txt")
    ob_rows, val_stats = load_ob_file(ob_path)
    u1_rows, ob_by_app, summary = build_u0_u1(ob_rows)
    summary["ob_validation"] = val_stats

    # Deterministic hash of U1 product keys
    u1_keys = [r["key"] for r in u1_rows]
    summary["u1_keys_sha256"] = hashlib.sha256(json.dumps(u1_keys).encode("utf-8")).hexdigest()

    with open(os.path.join(args.outdir, "cohort_ledger_v3_fix2.jsonl"), "w", encoding="utf-8") as f:
        for r in u1_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(os.path.join(args.outdir, "ob_by_app_v3_fix2.json"), "w", encoding="utf-8") as f:
        json.dump(ob_by_app, f, ensure_ascii=False)
    with open(os.path.join(args.outdir, "u0_u1_v3_fix2.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
