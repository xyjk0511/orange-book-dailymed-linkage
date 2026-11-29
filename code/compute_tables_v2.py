"""struct_paper/compute_tables_v2.py — 结构短文 v2 表格计算（只读 fix2 结构输出）。

Reads ONLY structural fields from preseal/v3_fix2/product_ledger_v3_fix2.jsonl and
cross-checks against preseal/v3_fix2/coverage_v3_fix2.json /
gate_results_v3_fix2.json / short_paper_tables_v3_fix2.json. No safety/outcome
fields. Outputs struct_paper/TABLES_v2.json and struct_paper/TABLES_v2.md.
"""
import json, collections, re, os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Release layout: results are copied into <release>/results/.
# Source-tree layout: preseal/v3_fix2/ (original pipeline location).
_results_dir = os.path.join(BASE, "results")
FIX2 = _results_dir if os.path.exists(os.path.join(_results_dir, "product_ledger_v3_fix2.jsonl")) else os.path.join(BASE, "preseal", "v3_fix2")
LEDGER = os.path.join(FIX2, "product_ledger_v3_fix2.jsonl")
COV = os.path.join(FIX2, "coverage_v3_fix2.json")
GATES = os.path.join(FIX2, "gate_results_v3_fix2.json")
SPT = os.path.join(FIX2, "short_paper_tables_v3_fix2.json")
U0U1 = os.path.join(FIX2, "u0_u1_v3_fix2.json")
OUT_DIR = os.path.dirname(os.path.abspath(__file__))

CHECKLIST = ["target_appl_tierA", "ref_appl_tierA",
             "target_presentation_ok", "ref_presentation_ok",
             "target_category_ok", "ref_category_ok",
             "target_marketing_ok", "ref_marketing_ok",
             "target_name_match", "ref_name_match",
             "target_version_exact", "ref_version_exact",
             "target_retrieved", "ref_retrieved"]

def pct(n, d):
    return round(100 * n / d, 3) if d else None

def approval_decade(date_str):
    s = (date_str or "").strip()
    if not s:
        return "unknown"
    if "prior to" in s.lower():
        return "pre-1982"
    m = re.search(r"(\d{4})", s)
    if not m:
        return "unknown"
    y = int(m.group(1))
    if y < 1900 or y > 2026:
        return "unknown"
    return str(y // 10 * 10)

def approval_age_cat(date_str):
    """Same rule as build_la_gates_fix2.approval_age_cat: exact approval year."""
    s = (date_str or "").strip()
    if not s:
        return "Unknown"
    if "prior to" in s.lower():
        return "pre-1982"
    m = re.search(r"\b(\d{4})\b", s)
    if not m:
        return "Unknown"
    y = int(m.group(1))
    if y < 1900 or y > 2026:
        return "Unknown"
    age = 2026 - y
    if age < 10:
        return "<10"
    if age < 25:
        return "10-24"
    return ">=25"

def load_rows(path=LEDGER):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows

def compute(rows):
    out = {"groups": {}, "coverage_difference_pp": None,
           "first_failure_sum_check": {}, "identity_checks": {}}
    for e in (0, 1):
        rs = [r for r in rows if r["E"] == e]
        Ue = len(rs)
        la = [r for r in rs if r["LA"]]
        t_ok = sum(1 for r in rs if r["t_tierA_ok"])
        r_ok = sum(1 for r in rs if r["r_tierA_ok"])
        both = sum(1 for r in rs if r["t_tierA_ok"] and r["r_tierA_ok"])
        t_only = sum(1 for r in rs if r["t_tierA_ok"] and not r["r_tierA_ok"])
        r_only = sum(1 for r in rs if not r["t_tierA_ok"] and r["r_tierA_ok"])
        neither = sum(1 for r in rs if not r["t_tierA_ok"] and not r["r_tierA_ok"])
        ff = collections.Counter(r["first_failure"] for r in rs if r["first_failure"])
        flags = collections.Counter()
        for r in rs:
            for fl in r["flags"]:
                flags[fl] += 1
        t_ver = collections.Counter(r["t_ver_status"] for r in rs)
        r_ver = collections.Counter(r["r_ver_status"] for r in rs)
        t_p2 = collections.Counter(r["t_p2_status"] for r in rs)
        r_p2 = collections.Counter(r["r_p2_status"] for r in rs)
        t_cat = collections.Counter(r["t_cat_status"] for r in rs)
        r_cat = collections.Counter(r["r_cat_status"] for r in rs)
        t_mkt = collections.Counter(r["t_mkt_status"] for r in rs)
        r_mkt = collections.Counter(r["r_mkt_status"] for r in rs)
        # F-family representation coverage uses the presentation family key f_key
        # (normalized ref-side triple recorded on every row).
        fam = set(); fam_la = set()
        for r in rs:
            f = tuple(r["f_key"])
            fam.add(f)
            if r["LA"]:
                fam_la.add(f)
        ings = {r["ing"] for r in la}
        apps = {r["appl_norm"] for r in la}
        multi = sum(1 for r in rs if ";" in (r["ing"] or ""))
        decades = collections.Counter()
        agecat = collections.Counter()
        dosage = collections.Counter()
        route = collections.Counter()
        joint = collections.Counter()
        for r in rs:
            decades[approval_decade(r.get("approval_date"))] += 1
            agecat[approval_age_cat(r.get("approval_date"))] += 1
            dfr = r.get("dfroute") or ";"
            df, _, rt = dfr.partition(";")
            dosage[df.strip() or "unknown"] += 1
            route[rt.strip() or "unknown"] += 1
            joint[dfr.strip() or "unknown"] += 1
        g = {
            "U": Ue, "N_LA": len(la), "coverage_pct": pct(len(la), Ue),
            "target_tierA": t_ok, "ref_tierA": r_ok, "both_tierA": both,
            "target_only": t_only, "ref_only": r_only, "neither": neither,
            "target_tierA_pct": pct(t_ok, Ue), "ref_tierA_pct": pct(r_ok, Ue),
            "both_tierA_pct": pct(both, Ue),
            "joint_states_pct": {
                "both": pct(both, Ue), "target_only": pct(t_only, Ue),
                "ref_only": pct(r_only, Ue), "neither": pct(neither, Ue)},
            "first_failure_dist": dict(ff.most_common()),
            "first_failure_pct": {k: pct(v, Ue) for k, v in ff.items()},
            "marginal_flags": dict(flags.most_common()),
            "marginal_flags_pct": {k: pct(v, Ue) for k, v in flags.items()},
            "ver_status_target": dict(t_ver), "ver_status_ref": dict(r_ver),
            "p2_status_target": dict(t_p2), "p2_status_ref": dict(r_p2),
            "cat_status_target": dict(t_cat), "cat_status_ref": dict(r_cat),
            "mkt_status_target": dict(t_mkt), "mkt_status_ref": dict(r_mkt),
            "LA_ingredients": len(ings), "LA_target_applicants": len(apps),
            "F_families": len(fam), "F_covered": len(fam_la),
            "F_coverage_pct": pct(len(fam_la), len(fam)),
            "desc": {
                "multi_ingredient_n": multi,
                "multi_ingredient_pct": pct(multi, Ue),
                "single_ingredient_n": Ue - multi,
                "approval_decade_all": dict(sorted(decades.items())),
                "approval_age_cat_all": dict(sorted(agecat.items())),
                "dosage_form_distinct": len(dosage),
                "dosage_form_all": dict(dosage.most_common()),
                "route_distinct": len(route),
                "route_all": dict(route.most_common()),
                "df_route_joint_distinct": len(joint),
                "df_route_joint_all": dict(joint.most_common()),
                "p7_tablet_oral_check": {
                    "oral_route_total": route.get("ORAL", 0),
                    "oral_route_exact_tablet": joint.get("TABLET;ORAL", 0),
                    "all_routes_exact_tablet": dosage.get("TABLET", 0),
                },
            },
        }
        out["groups"][f"E{e}"] = g
        out["first_failure_sum_check"][f"E{e}"] = (
            sum(ff.values()) == Ue - len(la))
    g0, g1 = out["groups"]["E0"], out["groups"]["E1"]
    out["coverage_difference_pp"] = round(g1["coverage_pct"] - g0["coverage_pct"], 3)
    out["identity_checks"]["U1_eq_E0_plus_E1"] = g0["U"] + g1["U"]
    return out

def cross_check(t):
    notes = []
    cov = json.load(open(COV, encoding="utf-8"))
    spt = json.load(open(SPT, encoding="utf-8"))
    gates = json.load(open(GATES, encoding="utf-8"))
    u0u1 = json.load(open(U0U1, encoding="utf-8"))
    # 1. ledger-derived vs coverage_v3_fix2.json
    for e in ("E0", "E1"):
        c, g = cov[e], t["groups"][e]
        for k in ("U", "N_LA", "coverage_pct", "target_tierA", "ref_tierA",
                  "both_tierA", "target_only", "ref_only", "neither",
                  "target_tierA_pct", "ref_tierA_pct", "both_tierA_pct",
                  "LA_ingredients", "LA_target_applicants"):
            if c[k] != g[k]:
                notes.append(f"MISMATCH cov.{e}.{k}: coverage={c[k]} computed={g[k]}")
        if dict(c["first_failure_dist"]) != g["first_failure_dist"]:
            notes.append(f"MISMATCH cov.{e}.first_failure_dist")
        if {k: v for k, v in c["marginal_flags"].items() if v != 0} != g["marginal_flags"]:
            notes.append(f"MISMATCH cov.{e}.marginal_flags")
        cf = cov["F_family_coverage"][e]
        for k in ("F_families", "F_covered", "F_coverage_pct"):
            if cf[k] != g[k]:
                notes.append(f"MISMATCH cov.{e}.{k}: {cf[k]} vs {g[k]}")
    if cov["coverage_difference_pp"] != t["coverage_difference_pp"]:
        notes.append(f"MISMATCH cov.coverage_difference_pp: {cov['coverage_difference_pp']} vs {t['coverage_difference_pp']}")
    # 2. ledger-derived vs short_paper_tables_v3_fix2.json
    for e in ("E0", "E1"):
        s, g = spt["groups"][e], t["groups"][e]
        for k in ("U", "N_LA", "coverage_pct", "target_tierA", "ref_tierA",
                  "both_tierA", "target_only", "ref_only", "neither",
                  "LA_ingredients", "LA_target_applicants",
                  "F_families", "F_covered", "F_coverage_pct"):
            if s[k] != g[k]:
                notes.append(f"MISMATCH spt.{e}.{k}: {s[k]} vs {g[k]}")
        sd, gd = s["desc"], g["desc"]
        for k in ("multi_ingredient_n", "approval_decade_all",
                  "approval_age_cat_all", "dosage_form_all", "route_all",
                  "df_route_joint_all"):
            if sd[k] != gd[k]:
                notes.append(f"MISMATCH spt.{e}.desc.{k}")
    if spt["coverage_difference_pp"] != t["coverage_difference_pp"]:
        notes.append("MISMATCH spt.coverage_difference_pp")
    # 3. frozen expectations (fix2 gate evidence)
    g5 = gates["gates"]["G5"]["evidence"]
    exp = {"E0": {"U": 9671, "N_LA": 580, "coverage_pct": 5.997,
                  "both_tierA": 7570, "LA_ingredients": 97,
                  "LA_target_applicants": 62},
           "E1": {"U": 1067, "N_LA": 26, "coverage_pct": 2.437,
                  "both_tierA": 657, "LA_ingredients": 7,
                  "LA_target_applicants": 8}}
    for e, d in exp.items():
        for k, v in d.items():
            if t["groups"][e][k] != v:
                notes.append(f"FIX2-MISMATCH {e}.{k}: expected {v}, got {t['groups'][e][k]}")
        if g5[e]["N"] != t["groups"][e]["N_LA"]:
            notes.append(f"G5-MISMATCH {e}.N")
        if g5[e]["ingredients"] != t["groups"][e]["LA_ingredients"]:
            notes.append(f"G5-MISMATCH {e}.ingredients")
        if g5[e]["target_applicants"] != t["groups"][e]["LA_target_applicants"]:
            notes.append(f"G5-MISMATCH {e}.target_applicants")
    if t["coverage_difference_pp"] != -3.56:
        notes.append(f"FIX2-MISMATCH diff: expected -3.56, got {t['coverage_difference_pp']}")
    # 4. cohort frame identities
    if u0u1["U1"] != t["identity_checks"]["U1_eq_E0_plus_E1"]:
        notes.append("U0U1-MISMATCH U1 total")
    if u0u1["E0"] != t["groups"]["E0"]["U"] or u0u1["E1"] != t["groups"]["E1"]["U"]:
        notes.append("U0U1-MISMATCH E0/E1 split")
    t["cross_check_notes"] = notes
    return t

def md(t):
    L = []
    L.append("# TABLES_v2.md — Structural paper v2 frozen tables (generated by compute_tables_v2.py; data source preseal/v3_fix2/)\n")
    L.append("## Table 1 — Cohort and stratified linkage coverage\n")
    L.append("| Metric | E0 (RLD marketed, RX) | E1 (RLD discontinued, DISCN) |")
    L.append("|---|---:|---:|")
    for k, lab in [("U", "Products in U1 (denominator)"),
                   ("target_tierA", "Target Tier A application-id evidence, n"),
                   ("ref_tierA", "Reference Tier A application-id evidence, n"),
                   ("both_tierA", "Both Tier A, n"),
                   ("target_only", "Target only Tier A, n"),
                   ("ref_only", "Reference only Tier A, n"),
                   ("neither", "Neither Tier A, n"),
                   ("N_LA", "Both roles pass full checklist (L_A), n"),
                   ("LA_ingredients", "L_A distinct ingredients"),
                   ("LA_target_applicants", "L_A distinct target applicants"),
                   ("F_covered", "Presentation families represented in L_A, n"),
                   ("F_families", "Presentation families total")]:
        L.append(f"| {lab} | {t['groups']['E0'][k]:,} | {t['groups']['E1'][k]:,} |")
    L.append(f"| Target Tier A, % | {t['groups']['E0']['target_tierA_pct']}% | {t['groups']['E1']['target_tierA_pct']}% |")
    L.append(f"| Reference Tier A, % | {t['groups']['E0']['ref_tierA_pct']}% | {t['groups']['E1']['ref_tierA_pct']}% |")
    L.append(f"| Both Tier A, % | {t['groups']['E0']['both_tierA_pct']}% | {t['groups']['E1']['both_tierA_pct']}% |")
    L.append(f"| L_A coverage, % | {t['groups']['E0']['coverage_pct']}% | {t['groups']['E1']['coverage_pct']}% |")
    L.append(f"| F-family representation coverage, % | {t['groups']['E0']['F_coverage_pct']}% | {t['groups']['E1']['F_coverage_pct']}% |")
    L.append(f"\nCoverage difference (E1 - E0): **{t['coverage_difference_pp']} pp**\n")
    L.append("## Table 2 — Checklist outcome and first-failure distribution (fixed order)\n")
    L.append("| First-failure category (fixed order) | E0 n | E0 % | E0 marginal | E1 n | E1 % | E1 marginal |")
    L.append("|---|---:|---:|---:|---:|---:|---:|")
    for c in CHECKLIST:
        e0, e1 = t["groups"]["E0"], t["groups"]["E1"]
        L.append(f"| {c} | {e0['first_failure_dist'].get(c,0):,} | {e0['first_failure_pct'].get(c,0)}% "
                 f"| {e0['marginal_flags'].get(c,0):,} | {e1['first_failure_dist'].get(c,0):,} "
                 f"| {e1['first_failure_pct'].get(c,0)}% | {e1['marginal_flags'].get(c,0):,} |")
    L.append("| Sum of first-failure | %s | - | - | %s | - | - |" % (
        f"{sum(t['groups']['E0']['first_failure_dist'].values()):,}",
        f"{sum(t['groups']['E1']['first_failure_dist'].values()):,}"))
    L.append("\n## Table S4 — P2 complete-presentation status, four states\n")
    L.append("| P2 status | E0 target | E0 ref | E1 target | E1 ref |")
    L.append("|---|---:|---:|---:|---:|")
    stats = sorted(set(t["groups"]["E0"]["p2_status_target"]) |
                   set(t["groups"]["E0"]["p2_status_ref"]) |
                   set(t["groups"]["E1"]["p2_status_target"]) |
                   set(t["groups"]["E1"]["p2_status_ref"]))
    for s in stats:
        L.append("| %s | %s | %s | %s | %s |" % (
            s,
            f"{t['groups']['E0']['p2_status_target'].get(s,0):,}",
            f"{t['groups']['E0']['p2_status_ref'].get(s,0):,}",
            f"{t['groups']['E1']['p2_status_target'].get(s,0):,}",
            f"{t['groups']['E1']['p2_status_ref'].get(s,0):,}"))
    L.append("\n## Table S1 — Tier A joint states\n")
    L.append("| State | E0 n | E0 % | E1 n | E1 % |")
    L.append("|---|---:|---:|---:|---:|")
    for k in ("both", "target_only", "ref_only", "neither"):
        e0, e1 = t["groups"]["E0"], t["groups"]["E1"]
        nk = {"both": "both_tierA", "target_only": "target_only",
              "ref_only": "ref_only", "neither": "neither"}[k]
        L.append(f"| {k} | {e0[nk]:,} | {e0['joint_states_pct'][k]}% | {e1[nk]:,} | {e1['joint_states_pct'][k]}% |")
    L.append("\n## Table S2 — Version-verification status of selected documents\n")
    L.append("| Status | E0 target | E0 ref | E1 target | E1 ref |")
    L.append("|---|---:|---:|---:|---:|")
    stats = sorted(set(t["groups"]["E0"]["ver_status_target"]) |
                   set(t["groups"]["E0"]["ver_status_ref"]) |
                   set(t["groups"]["E1"]["ver_status_target"]) |
                   set(t["groups"]["E1"]["ver_status_ref"]))
    for s in stats:
        L.append("| %s | %s | %s | %s | %s |" % (
            s,
            f"{t['groups']['E0']['ver_status_target'].get(s,0):,}",
            f"{t['groups']['E0']['ver_status_ref'].get(s,0):,}",
            f"{t['groups']['E1']['ver_status_target'].get(s,0):,}",
            f"{t['groups']['E1']['ver_status_ref'].get(s,0):,}"))
    L.append("\n## Table S3 — Category and marketing-status distributions\n")
    L.append("| Status | E0 t_cat | E0 r_cat | E1 t_cat | E1 r_cat |")
    L.append("|---|---:|---:|---:|---:|")
    stats = sorted(set(t["groups"]["E0"]["cat_status_target"]) |
                   set(t["groups"]["E0"]["cat_status_ref"]) |
                   set(t["groups"]["E1"]["cat_status_target"]) |
                   set(t["groups"]["E1"]["cat_status_ref"]))
    for s in stats:
        L.append("| %s | %s | %s | %s | %s |" % (
            s,
            f"{t['groups']['E0']['cat_status_target'].get(s,0):,}",
            f"{t['groups']['E0']['cat_status_ref'].get(s,0):,}",
            f"{t['groups']['E1']['cat_status_target'].get(s,0):,}",
            f"{t['groups']['E1']['cat_status_ref'].get(s,0):,}"))
    L.append("")
    L.append("| Status | E0 t_mkt | E0 r_mkt | E1 t_mkt | E1 r_mkt |")
    L.append("|---|---:|---:|---:|---:|")
    stats = sorted(set(t["groups"]["E0"]["mkt_status_target"]) |
                   set(t["groups"]["E0"]["mkt_status_ref"]) |
                   set(t["groups"]["E1"]["mkt_status_target"]) |
                   set(t["groups"]["E1"]["mkt_status_ref"]))
    for s in stats:
        L.append("| %s | %s | %s | %s | %s |" % (
            s,
            f"{t['groups']['E0']['mkt_status_target'].get(s,0):,}",
            f"{t['groups']['E0']['mkt_status_ref'].get(s,0):,}",
            f"{t['groups']['E1']['mkt_status_target'].get(s,0):,}",
            f"{t['groups']['E1']['mkt_status_ref'].get(s,0):,}"))
    L.append("\n## Table S5 — Frame descriptors (all categories, incl. pre-1982 and unknown)\n")
    for e in ("E0", "E1"):
        d = t["groups"][e]["desc"]
        L.append(f"### {e} (U = {t['groups'][e]['U']:,})")
        L.append(f"Multi-ingredient products: {d['multi_ingredient_n']:,} ({d['multi_ingredient_pct']}%)\n")
        L.append("| Approval decade | n |")
        L.append("|---|---:|")
        for k, v in sorted(d['approval_decade_all'].items()):
            L.append(f"| {k} | {v:,} |")
        L.append("")
        L.append("| Approval-age category | n |")
        L.append("|---|---:|")
        for k, v in sorted(d['approval_age_cat_all'].items()):
            L.append(f"| {k} | {v:,} |")
        L.append("")
        L.append(f"Dosage forms ({d['dosage_form_distinct']} distinct):")
        L.append("| Dosage form | n |")
        L.append("|---|---:|")
        for k, v in d['dosage_form_all'].items():
            L.append(f"| {k} | {v:,} |")
        L.append("")
        L.append(f"Routes ({d['route_distinct']} distinct):")
        L.append("| Route | n |")
        L.append("|---|---:|")
        for k, v in d['route_all'].items():
            L.append(f"| {k} | {v:,} |")
        L.append("")
        L.append(f"Joint dosage-form;route categories ({d['df_route_joint_distinct']} distinct):")
        L.append("| Dosage form;Route | n |")
        L.append("|---|---:|")
        for k, v in d['df_route_joint_all'].items():
            L.append(f"| {k} | {v:,} |")
        L.append("")
        p7 = d["p7_tablet_oral_check"]
        L.append(f"P7 cross-check: oral-route total {p7['oral_route_total']:,}; exact TABLET;ORAL {p7['oral_route_exact_tablet']:,}; "
                 f"TABLET across all routes {p7['all_routes_exact_tablet']:,}\n")
    if t.get("cross_check_notes"):
        L.append("\n## CROSS-CHECK MISMATCHES\n")
        L += [f"- {n}" for n in t["cross_check_notes"]]
    else:
        L.append("\nCross-check vs coverage_v3_fix2.json, gate_results_v3_fix2.json, short_paper_tables_v3_fix2.json: all consistent.\n")
    return "\n".join(L)

def main():
    rows = load_rows()
    t = cross_check(compute(rows))
    with open(os.path.join(OUT_DIR, "TABLES_v2.json"), "w", encoding="utf-8") as f:
        json.dump(t, f, indent=1)
    with open(os.path.join(OUT_DIR, "TABLES_v2.md"), "w", encoding="utf-8") as f:
        f.write(md(t))
    print(json.dumps({"U1": t["identity_checks"]["U1_eq_E0_plus_E1"],
                      "E0_LA": t["groups"]["E0"]["N_LA"],
                      "E1_LA": t["groups"]["E1"]["N_LA"],
                      "diff_pp": t["coverage_difference_pp"],
                      "ff_sums_ok": t["first_failure_sum_check"],
                      "mismatches": t["cross_check_notes"]}, indent=1))

if __name__ == "__main__":
    main()


