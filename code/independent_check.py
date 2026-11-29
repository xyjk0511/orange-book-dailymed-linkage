"""Independent source-field cross-check (v3_fix2).

CRITICAL ISOLATION RULE:
- Imports ZERO production parser/pipeline modules (NO spl_census_fix2, NO
  p2_presentation, NO build_u0_u1_fix2, NO build_la_gates_fix2, NO preseal.*).
- Uses stdlib xml.etree.ElementTree + zipfile + hashlib independently to read
  raw SPL XML structural headers ONLY (ZERO safety/outcome sections!) for the
  pre-fixed sample list in INDEPENDENT_SAMPLE.json, and cross-checks EVERY
  source field against:
    1. preseal/v3_fix2/spl_products_part{1..5}.jsonl (production census output)
    2. preseal/v3_fix2/product_ledger_v3_fix2.jsonl (production ledger output,
       verifying known cross-strength counterexamples are rejected and any ledger
       selected provenance matching a sample SETID agrees byte-for-byte with raw XML).
- Writes preseal/v3_fix2/INDEPENDENT_CHECK.json.
- Terminological note: this is single-author independent-implementation
  cross-checking / source-field verification (NOT two-author independent review).
"""
import argparse
import hashlib
import io
import json
import os
import sys
import zipfile
import xml.etree.ElementTree as ET

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

NS = "{urn:hl7-org:v3}"
APPL_OID = "2.16.840.1.113883.3.150"
NDC_OID = "2.16.840.1.113883.6.69"

DEFAULT_DATA_DIR = os.environ.get("P34_DATA_ROOT", "<DATA_ROOT>")
DEFAULT_OUT_DIR = os.path.dirname(os.path.abspath(__file__))

# Known cross-strength counterexample (OB_key, forbidden_mismatched_SETID) pairs
# from struct_paper/REVIEW_V1_AGY.md that MUST NOT enter L_A via these labels.
KNOWN_COUNTEREXAMPLE_FORBIDDEN_LINKS = [
    {"role": "R", "ob_key": ["N", "050625", "003"], "setid": "5e5926a7-1de0-4b54-a5c0-286b6200ff82",
     "desc": "Cyclosporine 50MG ref matched to 25mg/100mg-only SPL"},
    {"role": "T", "ob_key": ["A", "202189", "002"], "setid": "653cf774-2996-4bc2-b88f-8b4b0eb2e08c",
     "desc": "Bupropion HCl 300MG target matched to 150mg-only SPL"},
    {"role": "T", "ob_key": ["A", "077739", "002"], "setid": "ac4ac150-d3e6-4bd1-8a4a-7d63fade3e49",
     "desc": "Metoprolol Tartrate 50MG target matched to 37.5mg/75mg-only SPL"},
    {"role": "T", "ob_key": ["A", "077739", "003"], "setid": "ac4ac150-d3e6-4bd1-8a4a-7d63fade3e49",
     "desc": "Metoprolol Tartrate 100MG target matched to 37.5mg/75mg-only SPL"},
]


def _part_zip_path(data_dir, part):
    if part == 1:
        return os.path.join(data_dir, "data", "dm_spl_release_human_rx_part1.zip")
    return os.path.join(data_dir, "preseal", "data", f"dm_spl_release_human_rx_part{part}.zip")


def _text_or_none(el):
    if el is None:
        return None
    val = "".join(el.itertext()).strip()
    return val if val else None


def independent_read_raw_spl(data_dir, part, inner_path):
    """Independently read raw SPL XML structural header + product nodes only."""
    zpath = _part_zip_path(data_dir, part)
    with zipfile.ZipFile(zpath) as outer_z:
        blob = outer_z.read(inner_path)
    with zipfile.ZipFile(io.BytesIO(blob)) as inner_z:
        xml_names = [n for n in inner_z.namelist() if n.lower().endswith(".xml")]
        if not xml_names:
            raise ValueError(f"No XML in {inner_path}")
        raw_bytes = inner_z.read(xml_names[0])

    sha = hashlib.sha256(raw_bytes).hexdigest()
    root = ET.fromstring(raw_bytes)

    # Document header ONLY (never touch <section>/<text>)
    doc_code = root.find(NS + "code").get("code") if root.find(NS + "code") is not None else None
    setid = root.find(NS + "setId").get("root") if root.find(NS + "setId") is not None else None
    ver = root.find(NS + "versionNumber").get("value") if root.find(NS + "versionNumber") is not None else None
    eff = root.find(NS + "effectiveTime").get("value") if root.find(NS + "effectiveTime") is not None else None
    authors = sorted({
        t for a in root.findall(NS + "author")
        for ro in a.findall(NS + "assignedEntity/" + NS + "representedOrganization")
        for nm in ro.findall(NS + "name")
        for t in [_text_or_none(nm)] if t is not None
    })

    # Product nodes ONLY
    prods = []
    for outer in root.iter(NS + "manufacturedProduct"):
        inner_m = outer.find(NS + "manufacturedProduct")
        legacy_m = outer.find(NS + "manufacturedMedicine")
        if inner_m is None and legacy_m is None:
            continue
        schema = "mixed_conflict" if (inner_m is not None and legacy_m is not None) else ("modern" if inner_m is not None else "legacy")
        M = inner_m if schema == "modern" else legacy_m

        apprs = set()
        mkts = set()
        for so in outer.findall(NS + "subjectOf"):
            for ap in so.findall(NS + "approval"):
                ide = ap.find(NS + "id")
                ce = ap.find(NS + "code")
                apprs.add((
                    ide.get("extension") if ide is not None else None,
                    ide.get("root") if ide is not None else None,
                    ce.get("code") if ce is not None else None,
                ))
            for mk in so.findall(NS + "marketingAct"):
                sc = mk.find(NS + "statusCode")
                et = mk.find(NS + "effectiveTime")
                lo = et.find(NS + "low") if et is not None else None
                hi = et.find(NS + "high") if et is not None else None
                mkts.add((
                    sc.get("code") if sc is not None else None,
                    lo.get("value") if lo is not None else None,
                    hi.get("value") if hi is not None else None,
                ))

        forms = sorted({
            (fc.get("code"), fc.get("displayName"))
            for fc in (M.findall(NS + "formCode") if M is not None else [])
        }, key=lambda x: (x[0] or "", x[1] or ""))

        routes = sorted({
            (rc.get("code"), rc.get("displayName"))
            for ci in outer.findall(NS + "consumedIn")
            for sa in ci.findall(NS + "substanceAdministration")
            for rc in sa.findall(NS + "routeCode")
        }, key=lambda x: (x[0] or "", x[1] or ""))

        has_parts = bool(M.findall(NS + "part")) if M is not None else False

        ings = []
        if schema == "modern":
            for ing in M.findall(NS + "ingredient"):
                cc = ing.get("classCode")
                if cc in ("IACT", "CNTM"):
                    continue
                sub = ing.find(NS + "ingredientSubstance")
                nm = _text_or_none(sub.find(NS + "name")) if sub is not None else None
                q = ing.find(NS + "quantity")
                nu = q.find(NS + "numerator") if q is not None else None
                du = q.find(NS + "denominator") if q is not None else None
                ings.append({
                    "class_code": cc,
                    "name": nm,
                    "num_v": nu.get("value") if nu is not None else None,
                    "num_u": nu.get("unit") if nu is not None else None,
                    "den_v": du.get("value") if du is not None else None,
                    "den_u": du.get("unit") if du is not None else None,
                })
        elif schema == "legacy":
            for ing in M.findall(NS + "activeIngredient"):
                sub = ing.find(NS + "activeIngredientSubstance")
                nm = _text_or_none(sub.find(NS + "name")) if sub is not None else None
                q = ing.find(NS + "quantity")
                nu = q.find(NS + "numerator") if q is not None else None
                du = q.find(NS + "denominator") if q is not None else None
                ings.append({
                    "class_code": "LEGACY_ACT",
                    "name": nm,
                    "num_v": nu.get("value") if nu is not None else None,
                    "num_u": nu.get("unit") if nu is not None else None,
                    "den_v": du.get("value") if du is not None else None,
                    "den_u": du.get("unit") if du is not None else None,
                })

        prods.append({
            "prod_idx": len(prods),
            "schema": schema,
            "approvals": sorted(apprs, key=lambda x: (x[0] or "", x[1] or "", x[2] or "")),
            "mkts": sorted(mkts, key=lambda x: (x[0] or "", x[1] or "", x[2] or "")),
            "forms": forms,
            "routes": routes,
            "has_parts": has_parts,
            "ingredients": ings,
        })

    return {
        "xml_sha256": sha,
        "doc_code": doc_code,
        "setid": setid,
        "version_number": ver,
        "effective_time": eff,
        "author_orgs": authors,
        "products": prods,
    }


def _normalize_prod_census_rec(rec):
    doc = rec["doc"]
    prods = []
    for p in rec["products"]:
        apprs = sorted(
            [(a.get("ext"), a.get("root"), a.get("code")) for a in (p.get("approvals") or [])],
            key=lambda x: (x[0] or "", x[1] or "", x[2] or ""),
        )
        mkts = sorted(
            [(m.get("status"), m.get("low"), m.get("high")) for m in (p.get("mkts") or [])],
            key=lambda x: (x[0] or "", x[1] or "", x[2] or ""),
        )
        forms = sorted(
            [(f.get("code"), f.get("display")) for f in (p.get("forms") or [])],
            key=lambda x: (x[0] or "", x[1] or ""),
        )
        routes = sorted(
            [(r.get("code"), r.get("display")) for r in (p.get("routes") or [])],
            key=lambda x: (x[0] or "", x[1] or ""),
        )
        ings = []
        for i in (p.get("ingredients") or []):
            q0 = (i.get("qtys") or [None])[0]
            nu = q0.get("num") if q0 else None
            du = q0.get("den") if q0 else None
            ings.append({
                "class_code": i.get("class_code"),
                "name": i.get("name"),
                "num_v": nu.get("v") if nu else None,
                "num_u": nu.get("u") if nu else None,
                "den_v": du.get("v") if du else None,
                "den_u": du.get("u") if du else None,
            })
        prods.append({
            "prod_idx": p["prod_idx"],
            "schema": p["schema"],
            "approvals": apprs,
            "mkts": mkts,
            "forms": forms,
            "routes": routes,
            "has_parts": p["has_parts"],
            "ingredients": ings,
        })
    return {
        "xml_sha256": rec["xml_sha256"],
        "doc_code": doc.get("doc_code"),
        "setid": doc.get("setid"),
        "version_number": doc.get("version_number"),
        "effective_time": doc.get("effective_time"),
        "author_orgs": doc.get("author_orgs") or [],
        "products": prods,
    }


def main():
    ap = argparse.ArgumentParser(description="Independent source-field cross-check (v3_fix2)")
    ap.add_argument("--data-dir", default=DEFAULT_DATA_DIR)
    ap.add_argument("--outdir", default=DEFAULT_OUT_DIR)
    args = ap.parse_args()

    sample_path = os.path.join(args.outdir, "INDEPENDENT_SAMPLE.json")
    sample_bytes = open(sample_path, "rb").read()
    sample_sha256 = hashlib.sha256(sample_bytes).hexdigest()
    samples = json.loads(sample_bytes.decode("utf-8"))["samples"]

    # Index target (part, inner) records from production census jsonl
    wanted = {(s["part"], s["inner"]): s for s in samples}
    wanted_setids = {s["setid"].lower() for s in samples}
    census_found = {}
    for part in sorted({s["part"] for s in samples}):
        cpath = os.path.join(args.outdir, f"spl_products_part{part}.jsonl")
        if not os.path.exists(cpath):
            continue
        with open(cpath, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                k = (r.get("part"), r.get("inner"))
                if k in wanted:
                    census_found[k] = r

    # 1. Independently read raw XMLs and cross-check against census output
    census_checks = []
    indep_by_setid = {}
    mismatches = []

    for s in samples:
        k = (s["part"], s["inner"])
        indep = independent_read_raw_spl(args.data_dir, s["part"], s["inner"])
        indep_by_setid[s["setid"].lower()] = indep
        prod_rec = census_found.get(k)
        if prod_rec is None:
            mismatches.append({"sample_id": s["id"], "error": "missing_from_census"})
            census_checks.append({"sample_id": s["id"], "setid": s["setid"], "match": False, "error": "missing_from_census"})
            continue
        prod_norm = _normalize_prod_census_rec(prod_rec)
        diffs = []
        for field in ("xml_sha256", "doc_code", "setid", "version_number", "effective_time", "author_orgs", "products"):
            if indep[field] != prod_norm[field]:
                diffs.append({"field": field, "indep": indep[field], "prod": prod_norm[field]})
        ok = (len(diffs) == 0)
        if not ok:
            mismatches.append({"sample_id": s["id"], "diffs": diffs})
        census_checks.append({
            "sample_id": s["id"],
            "category": s["category"],
            "setid": s["setid"],
            "xml_sha256": indep["xml_sha256"],
            "n_products": len(indep["products"]),
            "match": ok,
            "diffs": diffs,
        })

    # 2. Cross-check production ledger against known counterexamples AND sample SETIDs
    ledger_path = os.path.join(args.outdir, "product_ledger_v3_fix2.jsonl")
    counterexample_checks = {i: {"spec": ce, "found_in_u1": False, "la_with_forbidden_setid": False, "observed_rows": []}
                             for i, ce in enumerate(KNOWN_COUNTEREXAMPLE_FORBIDDEN_LINKS)}
    ledger_sample_checks = []
    ledger_mismatches = []

    if os.path.exists(ledger_path):
        with open(ledger_path, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                row = json.loads(line)
                # Check forbidden cross-strength counterexamples
                for i, ce in enumerate(KNOWN_COUNTEREXAMPLE_FORBIDDEN_LINKS):
                    obk = row["ref_key"] if ce["role"] == "R" else row["key"]
                    if obk == ce["ob_key"]:
                        counterexample_checks[i]["found_in_u1"] = True
                        sel = row["sel_r"] if ce["role"] == "R" else row["sel_t"]
                        sel_sid = (sel.get("setid") or "").lower() if sel else None
                        p2_st = row["r_p2_status"] if ce["role"] == "R" else row["t_p2_status"]
                        counterexample_checks[i]["observed_rows"].append({
                            "target_key": row["key"], "ref_key": row["ref_key"],
                            "LA": row["LA"], "p2_status": p2_st, "sel_setid": sel_sid,
                        })
                        if row["LA"] and sel_sid == ce["setid"].lower():
                            counterexample_checks[i]["la_with_forbidden_setid"] = True
                            ledger_mismatches.append({
                                "error": "forbidden_counterexample_entered_LA",
                                "ce": ce, "row_key": row["key"],
                            })

                # Cross-check any ledger row whose selected target/ref is in our 17 sample SETIDs
                for role_key, sel_field in (("T", "sel_t"), ("R", "sel_r")):
                    sel = row.get(sel_field)
                    if not sel:
                        continue
                    sid = (sel.get("setid") or "").lower()
                    if sid in indep_by_setid:
                        indep = indep_by_setid[sid]
                        pidx = sel.get("prod_idx")
                        ip = indep["products"][pidx] if (pidx is not None and pidx < len(indep["products"])) else None
                        ldiffs = []
                        if sel.get("xml_sha256") != indep["xml_sha256"]:
                            ldiffs.append("xml_sha256")
                        if sel.get("version_number") != indep["version_number"]:
                            ldiffs.append("version_number")
                        if sel.get("doc_code") != indep["doc_code"]:
                            ldiffs.append("doc_code")
                        expected_auth = indep["author_orgs"][0] if len(indep["author_orgs"]) == 1 else None
                        if sel.get("author_org") != expected_auth:
                            ldiffs.append("author_org")
                        if ip is None:
                            ldiffs.append("prod_idx_oob")
                        else:
                            if sel.get("schema") != ip["schema"]:
                                ldiffs.append("schema")
                            exp_appr = ip["approvals"][0] if len(ip["approvals"]) == 1 else (None, None, None)
                            if sel.get("appl_ext") != exp_appr[0] or sel.get("appl_code") != exp_appr[2]:
                                ldiffs.append("approval")
                        ledger_sample_checks.append({
                            "role": role_key,
                            "target_key": row["key"],
                            "ref_key": row["ref_key"],
                            "LA": row["LA"],
                            "setid": sid,
                            "prod_idx": pidx,
                            "match": len(ldiffs) == 0,
                            "diffs": ldiffs,
                        })
                        if ldiffs:
                            ledger_mismatches.append({
                                "role": role_key, "target_key": row["key"], "setid": sid, "diffs": ldiffs,
                            })

    ce_list = list(counterexample_checks.values())
    all_ce_clean = all(not c["la_with_forbidden_setid"] for c in ce_list)
    all_pass = (len(mismatches) == 0 and len(ledger_mismatches) == 0 and all_ce_clean)

    report = {
        "method_note": "Single-author independent-implementation cross-check / source-field verification (zero imports from production parser; zero safety/outcome content accessed).",
        "sample_file_sha256": sample_sha256,
        "n_samples_checked": len(samples),
        "n_census_exact_matches": sum(1 for c in census_checks if c["match"]),
        "n_ledger_sample_rows_checked": len(ledger_sample_checks),
        "n_ledger_sample_exact_matches": sum(1 for c in ledger_sample_checks if c["match"]),
        "all_counterexamples_blocked": all_ce_clean,
        "overall_pass": all_pass,
        "census_mismatches": mismatches,
        "ledger_mismatches": ledger_mismatches,
        "counterexample_checks": ce_list,
        "census_checks": census_checks,
        "ledger_sample_checks": ledger_sample_checks[:50],
    }

    out_path = os.path.join(args.outdir, "INDEPENDENT_CHECK.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    print(json.dumps({
        "overall_pass": all_pass,
        "n_samples_checked": report["n_samples_checked"],
        "n_census_exact_matches": report["n_census_exact_matches"],
        "n_ledger_sample_rows_checked": report["n_ledger_sample_rows_checked"],
        "n_ledger_sample_exact_matches": report["n_ledger_sample_exact_matches"],
        "all_counterexamples_blocked": all_ce_clean,
    }, indent=2, ensure_ascii=False))

    if not all_pass:
        sys.exit(1)


if __name__ == "__main__":
    main()
