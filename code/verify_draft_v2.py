"""struct_paper/verify_draft_v2.py — draft_v2 一致性核对。

Checks:
1. Every result number quoted in the draft matches TABLES_v2.json (or the frozen
   v1->v2 comparison values declared below).
2. Citation markers [n] are consecutive and every listed reference is cited.
3. Structured abstract <=250 words; plain-language summary <=200 words;
   main text (sections 1-6) <=3,000 words; <=5 main tables/figures.
4. Forbidden terms: preregistered / pre-registered / registered on OSF.
Run: python struct_paper/verify_draft_v2.py
"""
import json, re, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
DRAFT = open(os.path.join(BASE, "draft_v2.md"), encoding="utf-8").read()
T = json.load(open(os.path.join(BASE, "TABLES_v2.json"), encoding="utf-8"))
G0, G1 = T["groups"]["E0"], T["groups"]["E1"]

errors = []

def flat_check(literal, value, ctx):
    if isinstance(value, float):
        ok = abs(value - float(literal.replace(",", "").rstrip("%"))) < 1e-6
    else:
        ok = int(literal.replace(",", "")) == value
    if not ok:
        errors.append(f"NUMBER MISMATCH {ctx}: draft='{literal}' TABLES={value}")

expected = {
    "9,671": G0["U"], "1,067": G1["U"], "10,738": G0["U"] + G1["U"],
    "7,998": G0["target_tierA"], "895": G1["target_tierA"],
    "9,116": G0["ref_tierA"], "772": G1["ref_tierA"],
    "7,570": G0["both_tierA"], "657": G1["both_tierA"],
    "580": G0["N_LA"], "26": G1["N_LA"],
    "97": G0["LA_ingredients"], "62": G0["LA_target_applicants"],
    "214": G0["F_covered"], "1,724": G0["F_families"],
    "19": G1["F_covered"], "222": G1["F_families"],
    "1,673": G0["first_failure_dist"]["target_appl_tierA"],
    "172": G1["first_failure_dist"]["target_appl_tierA"],
    "428": G0["first_failure_dist"]["ref_appl_tierA"],
    "238": G1["first_failure_dist"]["ref_appl_tierA"],
    "2,695": G0["first_failure_dist"]["target_presentation_ok"],
    "143": G1["first_failure_dist"]["target_presentation_ok"],
    "874": G0["first_failure_dist"]["ref_presentation_ok"],
    "147": G1["first_failure_dist"]["ref_presentation_ok"],
    "2,124": G0["first_failure_dist"]["target_name_match"],
    "205": G1["first_failure_dist"]["target_name_match"],
    "904": G0["first_failure_dist"]["ref_name_match"],
    "106": G1["first_failure_dist"]["ref_name_match"],
    "194": G0["first_failure_dist"]["ref_category_ok"],
    "18": G0["first_failure_dist"]["target_marketing_ok"],
    "11": G1["first_failure_dist"]["ref_category_ok"],
    "88": G0["first_failure_dist"]["target_version_exact"],
    "93": G0["first_failure_dist"]["ref_version_exact"],
    "555": G0["marginal_flags"]["ref_appl_tierA"],
    "295": G1["marginal_flags"]["ref_appl_tierA"],
    "278": G0["marginal_flags"]["target_version_exact"],
    "460": G0["marginal_flags"]["ref_version_exact"],
    "25": G1["marginal_flags"]["target_version_exact"],
    "12": G1["marginal_flags"]["ref_version_exact"],
    "127": G0["neither"], "57": G1["neither"],
    "965": G0["desc"]["multi_ingredient_n"],
    "85": G1["desc"]["multi_ingredient_n"],
    "4,381": G0["desc"]["p7_tablet_oral_check"]["oral_route_exact_tablet"],
    "7,510": G0["desc"]["p7_tablet_oral_check"]["oral_route_total"],
    "4,440": G0["desc"]["p7_tablet_oral_check"]["all_routes_exact_tablet"],
    "340": G1["desc"]["p7_tablet_oral_check"]["oral_route_exact_tablet"],
    "890": G1["desc"]["p7_tablet_oral_check"]["oral_route_total"],
    "348": G1["desc"]["p7_tablet_oral_check"]["all_routes_exact_tablet"],
    "1,580": G0["p2_status_target"]["UNRESOLVED"],
    "2,544": G0["p2_status_ref"]["UNRESOLVED"],
    "7,236": 7236,   # U0 exclusions: no match
    "1,464": 1464,   # multiple matches
    "621": 621,      # out-of-scope RLD appl type
    "76": 76,        # out-of-scope RLD type
    # fix2 support floors
    "7": G1["LA_ingredients"], "8": G1["LA_target_applicants"],
    "9": G1["first_failure_dist"]["target_version_exact"],
    # numbers from appended Table 1 (joint states)
    "1,546": G0["ref_only"], "115": G1["ref_only"],
    # numbers from appended Table 2 (marginal flags not already checked)
    "2,843": G0["marginal_flags"]["target_presentation_ok"],
    "3,958": G0["marginal_flags"]["ref_presentation_ok"],
    "2,948": G0["marginal_flags"]["target_name_match"],
    "2,730": G0["marginal_flags"]["ref_name_match"],
    "245": G1["marginal_flags"]["target_presentation_ok"],
    "319": G1["marginal_flags"]["ref_presentation_ok"],
    "383": G1["marginal_flags"]["target_name_match"],
    "340": G1["marginal_flags"]["ref_name_match"],
    "379": G0["marginal_flags"]["ref_category_ok"],
    "14": G1["marginal_flags"]["ref_category_ok"],
    "22": G0["marginal_flags"]["target_marketing_ok"],
    "4": G1["marginal_flags"]["target_marketing_ok"],
    # Table 2 sum of first-failures
    "9,091": sum(G0["first_failure_dist"].values()),
    "1,041": sum(G1["first_failure_dist"].values()),
    # superseded v1 frame numbers quoted in section 3.5 (from COMPARE_v3_vs_fix2)
    "16,102": 16102,
}
pct_expected = {
    "78.28": round(G0["both_tierA_pct"], 2), "61.58": round(G1["both_tierA_pct"], 2),
    "6.00": round(G0["coverage_pct"], 2), "2.44": round(G1["coverage_pct"], 2),
    "82.70": round(G0["target_tierA_pct"], 2), "83.88": round(G1["target_tierA_pct"], 2),
    "94.26": round(G0["ref_tierA_pct"], 2), "72.35": round(G1["ref_tierA_pct"], 2),
    "12.41": round(G0["F_coverage_pct"], 2), "8.56": round(G1["F_coverage_pct"], 2),
    "27.87": round(G0["first_failure_pct"]["target_presentation_ok"], 2),
    "13.40": round(G1["first_failure_pct"]["target_presentation_ok"], 2),
    "9.04": round(G0["first_failure_pct"]["ref_presentation_ok"], 2),
    "13.78": round(G1["first_failure_pct"]["ref_presentation_ok"], 2),
    "21.96": round(G0["first_failure_pct"]["target_name_match"], 2),
    "19.21": round(G1["first_failure_pct"]["target_name_match"], 2),
    "9.35": round(G0["first_failure_pct"]["ref_name_match"], 2),
    "9.93": round(G1["first_failure_pct"]["ref_name_match"], 2),
    "17.30": round(G0["first_failure_pct"]["target_appl_tierA"], 2),
    "16.12": round(G1["first_failure_pct"]["target_appl_tierA"], 2),
    "4.43": round(G0["first_failure_pct"]["ref_appl_tierA"], 2),
    "22.31": round(G1["first_failure_pct"]["ref_appl_tierA"], 2),
    "5.74": round(G0["marginal_flags_pct"]["ref_appl_tierA"], 2),
    "27.65": round(G1["marginal_flags_pct"]["ref_appl_tierA"], 2),
    "1.31": round(G0["joint_states_pct"]["neither"], 2),
    "5.34": round(G1["joint_states_pct"]["neither"], 2),
    "9.98": round(G0["desc"]["multi_ingredient_pct"], 2),
    "7.97": round(G1["desc"]["multi_ingredient_pct"], 2),
    "3.56": abs(round(T["coverage_difference_pp"], 2)),
    # superseded v1 values quoted in section 3.5 (COMPARE_v3_vs_fix2.md)
    "6.53": 6.53, "39.7": 39.7, "50.8": 50.8,
}
for lit, val in expected.items():
    if lit not in DRAFT:
        errors.append(f"NUMBER MISSING {lit} (expected {val})")
    else:
        flat_check(lit, val, lit)
for lit, val in pct_expected.items():
    if lit not in DRAFT:
        errors.append(f"PCT MISSING {lit}% (expected {val})")
    else:
        flat_check(lit, val, lit + "%")

# every large comma-number in the draft must be a known figure
allowed = set(expected) | {str(v) for v in expected.values() if isinstance(v, int)}
allowed |= {"3,000"}
for m in re.finditer(r"\b\d{1,3}(?:,\d{3})+\b", DRAFT):
    if m.group(0) not in allowed:
        errors.append(f"UNVERIFIED NUMBER in draft: {m.group(0)}")

# --- 2. citations ---
body = DRAFT.split("## References")[0]
cited = sorted(set(int(n) for n in re.findall(r"\[(\d+)\]", body)))
listed = sorted(set(int(n) for n in re.findall(r"^\[(\d+)\]",
                  DRAFT.split("## References")[1], re.M)))
if cited != list(range(1, max(cited) + 1)):
    errors.append(f"CITATION NUMBERS NOT CONSECUTIVE: {cited}")
if cited != listed:
    errors.append(f"CITED {cited} != LISTED {listed}")

# --- 3. word counts ---
def wc(txt):
    return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'/-]*", txt))
abstract = DRAFT.split("## Abstract")[1].split("**Word count")[0].split("\n", 1)[1]
pls = DRAFT.split("## Plain Language Summary")[1].split("## Abstract")[0]
main = DRAFT.split("## 1. Introduction")[1].split("## 7.")[0]
a_w, p_w, m_w = wc(abstract), wc(pls), wc(main)
if a_w > 250:
    errors.append(f"ABSTRACT {a_w} words > 250")
if p_w > 200:
    errors.append(f"PLS {p_w} words > 200")
if m_w > 3000:
    errors.append(f"MAIN TEXT {m_w} words > 3000")
# declared abstract word count must match actual
m = re.search(r"\*\*Word count:\*\* (\d+)", DRAFT)
if m and int(m.group(1)) != a_w:
    errors.append(f"DECLARED abstract count {m.group(1)} != actual {a_w}")

# --- 4. forbidden terms ---
for term in ("preregistered", "pre-registered", "registered on OSF"):
    if re.search(term, DRAFT, re.I):
        errors.append(f"FORBIDDEN TERM: {term}")

print(f"words: abstract={a_w} pls={p_w} main={m_w}")
if errors:
    print("\n".join(errors)); sys.exit(1)
print("ALL CHECKS PASS")
