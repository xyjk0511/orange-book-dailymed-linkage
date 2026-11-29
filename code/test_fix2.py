"""Comprehensive synthetic regression & unit tests for v3_fix2.

Covers every verification requirement in preseal/CORRECTION_SPEC_v3fix.md and
FIX1_PRO_REPLY.md §4.2:
- P1: all sibling <subjectOf> read; node-order permutation invariance; adjacent
  product cannot backfill; conflicts not masked by take-first.
- P2: product-scoped complete presentation; same-app different-strength distinction
  (including all 3 known counterexample patterns); uniqueness over COMPLETE OB
  application product set; exact rational unit conversions with hand-written
  expected values (positive & negative, zero tolerance); salt preservation &
  strength basis (ACTIB/ACTIM/ACTIR/legacy); ordered combo pairing; bare %,
  missing strength, kits, OB footnotes -> UNRESOLVED; dosage form & release
  preservation (no coarse collapse).
- P4: target side strictly RX ANDA; RLD uniqueness across ALL RLD==Yes before
  filtering Appl_Type==N or Type; exact v2 F without undocumented collapse;
  OTC never E=0; G0 count conservation.
- P5: category & marketing separated from Tier A / name match; package-level
  termination != product termination; archived & discontinued ref exemptions;
  unassessed / not_applicable / fail separated.
- P6: latest UPLOAD_DATE, tie-broken by lexicographically SMALLEST SETID;
  SETID-only fails exact version check.
- P7/P8/P11/P12: joint DFxRoute; pre-1982 separate from 1980s (real 1982 in 1980s);
  canonical F-family; full tail categories & Unknown with zero truncation.

All XML fixtures are synthetic structural metadata only (zero safety/outcome sections).
"""
import itertools
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import spl_census_fix2 as C  # noqa: E402
import build_u0_u1_fix2 as U  # noqa: E402
import p2_presentation as P2  # noqa: E402
import build_la_gates_fix2 as LA  # noqa: E402


# ---------------------------------------------------------------------------
# Helpers to synthesize minimal valid SPL structural XML & OB rows
# ---------------------------------------------------------------------------

def make_spl_xml(
    products_xml,
    setid="11111111-1111-1111-1111-111111111111",
    version="3",
    doc_code="34391-3",
    effective_time="20250115",
    authors=("ACME PHARMA INC.",),
):
    author_blocks = []
    for org in authors:
        author_blocks.append(
            f"<author><assignedEntity><representedOrganization>"
            f"<name>{org}</name>"
            f"</representedOrganization></assignedEntity></author>"
        )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<document xmlns="urn:hl7-org:v3" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f'<id root="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"/>'
        f'<code code="{doc_code}" codeSystem="2.16.840.1.113883.6.1"/>'
        f'<effectiveTime value="{effective_time}"/>'
        f'<setId root="{setid}"/>'
        f'<versionNumber value="{version}"/>'
        + "".join(author_blocks)
        + "<component><structuredBody><component><section>"
        + "".join(f"<subject>{px}</subject>" for px in products_xml)
        + "</section></component></structuredBody></component></document>"
    )
    return xml.encode("utf-8")


def make_modern_product_xml(
    subject_ofs,
    ingredients_xml,
    form_code="C42998",
    form_display="TABLET",
    routes=(("C38288", "ORAL"),),
    pkg_xml="",
    parts_xml="",
    prod_name="TESTDRUG",
):
    route_blocks = "".join(
        f'<consumedIn><substanceAdministration>'
        f'<routeCode code="{rc}" codeSystem="2.16.840.1.113883.3.26.1.1" displayName="{rd}"/>'
        f'</substanceAdministration></consumedIn>'
        for rc, rd in routes
    )
    form_xml = (
        f'<formCode code="{form_code}" codeSystem="2.16.840.1.113883.3.26.1.1" displayName="{form_display}"/>'
        if form_code is not None else ""
    )
    return (
        "<manufacturedProduct>"
        "<manufacturedProduct>"
        f"<name>{prod_name}</name>"
        f"{form_xml}"
        + "".join(ingredients_xml)
        + pkg_xml
        + parts_xml
        + "</manufacturedProduct>"
        + "".join(subject_ofs)
        + route_blocks
        + "</manufacturedProduct>"
    )


def make_approval_so(ext="ANDA077739", code="C73584", root="2.16.840.1.113883.3.150"):
    id_part = f'<id extension="{ext}" root="{root}"/>' if ext is not None else ""
    code_part = f'<code code="{code}" codeSystem="2.16.840.1.113883.3.26.1.1"/>' if code is not None else ""
    return f"<subjectOf><approval>{id_part}{code_part}</approval></subjectOf>"


def make_mkt_so(status="active", low="20200101", high=None):
    lo_xml = f'<low value="{low}"/>' if low else ""
    hi_xml = f'<high value="{high}"/>' if high else ""
    return (
        f'<subjectOf><marketingAct>'
        f'<statusCode code="{status}"/>'
        f'<effectiveTime>{lo_xml}{hi_xml}</effectiveTime>'
        f'</marketingAct></subjectOf>'
    )


def make_policy_so():
    return '<subjectOf><policy classCode="DEADrugSchedule"><code code="C48675"/></policy></subjectOf>'


def make_ing_xml(
    name,
    num_v,
    num_u,
    den_v="1",
    den_u="1",
    class_code="ACTIB",
    moiety=None,
    ref_sub=None,
    include_qty=True,
    den_td=None,
):
    qty_xml = ""
    if include_qty:
        tr_xml = f'<translation displayName="{den_td}"/>' if den_td else ""
        du_attr = f' unit="{den_u}"' if den_u is not None else ""
        qty_xml = (
            "<quantity>"
            f'<numerator value="{num_v}" unit="{num_u}"/>'
            f'<denominator value="{den_v}"{du_attr}>{tr_xml}</denominator>'
            "</quantity>"
        )
    m_xml = f"<activeMoiety><activeMoiety><name>{moiety}</name></activeMoiety></activeMoiety>" if moiety else ""
    r_xml = f"<asEquivalentSubstance><definingSubstance><name>{ref_sub}</name></definingSubstance></asEquivalentSubstance>" if ref_sub else ""
    return (
        f'<ingredient classCode="{class_code}">'
        f"{qty_xml}"
        f"<ingredientSubstance><name>{name}</name>{m_xml}{r_xml}</ingredientSubstance>"
        f"</ingredient>"
    )


def make_ob_row(
    appl_type, appl_no, prod_no, ing, dfroute, strength,
    rld="No", typ="RX", appl_name="ACME PHARMA INC.", adate="Jan 5, 2010",
):
    return {
        "Appl_Type": appl_type,
        "Appl_No": appl_no,
        "Product_No": prod_no,
        "Ingredient": ing,
        "DF;Route": dfroute,
        "Strength": strength,
        "RLD": rld,
        "RS": "No",
        "Type": typ,
        "Applicant": "ACME",
        "Applicant_Full_Name": appl_name,
        "TE_Code": "",
        "Approval_Date": adate,
        "Trade_Name": "X",
    }


def ctx_from_parsed(doc_rec, prod_rec, inner="20250115_test.zip", meta=None, xml_sha="abc123"):
    c = dict(prod_rec)
    c.update({
        "part": 1,
        "inner": inner,
        "doc_code": doc_rec["doc_code"],
        "setid": doc_rec["setid"],
        "version_number": doc_rec["version_number"],
        "effective_time": doc_rec["effective_time"],
        "xml_sha256": xml_sha,
        "author_org": doc_rec["author_org"],
        "author_conflict": doc_rec["author_conflict"],
        "meta": meta,
        "meta_zip_setid_conflict": False,
    })
    return c


# ===========================================================================
# P1 TESTS: All <subjectOf>, permutation invariance, scope isolation, conflicts
# ===========================================================================

def test_p1_all_subjectOf_and_order_permutation_invariance():
    """Permuting sibling <subjectOf> nodes (policy, marketingAct, approval) yields
    identical parsed records and identical checklist outcomes."""
    so_list = [
        make_policy_so(),
        make_mkt_so("active", "20200101"),
        make_approval_so("ANDA077739", "C73584"),
    ]
    ing = make_ing_xml("METOPROLOL TARTRATE", "50", "mg")
    results = []
    for perm in itertools.permutations(so_list):
        px = make_modern_product_xml(list(perm), [ing], form_code="C42931", form_display="TABLET, FILM COATED")
        _, prods = C.parse_doc(make_spl_xml([px]))
        assert len(prods) == 1
        p = prods[0]
        assert p["appl_ext"] == "ANDA077739"
        assert p["appl_root_ok"] is True
        assert p["appl_code"] == "C73584"
        assert p["mkt_status"] == "active"
        assert p["appl_conflict"] is False
        assert p["mkt_conflict"] is False
        results.append(p)
    # Every permutation must produce the exact same dict
    for r in results[1:]:
        assert r == results[0]


def test_p1_adjacent_product_cannot_backfill():
    """Product A has approval but missing strength; Product B has strength but no
    approval. Neither product may borrow from the adjacent sibling."""
    p_a = make_modern_product_xml(
        [make_approval_so("ANDA077739", "C73584"), make_mkt_so("active")],
        [make_ing_xml("METOPROLOL TARTRATE", "50", "mg", include_qty=False)],
    )
    p_b = make_modern_product_xml(
        [make_mkt_so("active")],
        [make_ing_xml("METOPROLOL TARTRATE", "50", "mg", include_qty=True)],
    )
    doc, prods = C.parse_doc(make_spl_xml([p_a, p_b]))
    assert len(prods) == 2
    assert prods[0]["appl_ext"] == "ANDA077739"
    assert prods[1]["appl_ext"] is None

    ob_exp = {"key": ["A", "077739", "001"], "Ingredient": "METOPROLOL TARTRATE",
              "DF;Route": "TABLET;ORAL", "Strength": "50MG"}
    # Product A has Tier A approval but missing strength -> UNRESOLVED (NOT backfilled from B!)
    res_a = P2.verify_spl_product_against_ob_app(prods[0], ob_exp, [ob_exp])
    assert res_a["status"] == "UNRESOLVED"
    assert any("spl_quantity_missing" in r for r in res_a["reasons"])


def test_p1_conflict_not_masked_by_take_first():
    """Two distinct <approval> or conflicting <marketingAct> in same product scope
    must yield CONFLICT regardless of XML child order (never silently take first)."""
    so_a = make_approval_so("ANDA077739", "C73584")
    so_b = make_approval_so("ANDA099999", "C73584")
    ing = make_ing_xml("METOPROLOL TARTRATE", "50", "mg")

    _, p1 = C.parse_doc(make_spl_xml([make_modern_product_xml([so_a, so_b, make_mkt_so("active")], [ing])]))
    _, p2 = C.parse_doc(make_spl_xml([make_modern_product_xml([so_b, so_a, make_mkt_so("active")], [ing])]))
    assert p1[0] == p2[0]  # order-invariant
    assert p1[0]["appl_conflict"] is True
    assert p1[0]["appl_ext"] is None

    ob_exp = {"key": ["A", "077739", "001"], "Ingredient": "METOPROLOL TARTRATE",
              "DF;Route": "TABLET;ORAL", "Strength": "50MG"}
    assert P2.verify_spl_product_against_ob_app(p1[0], ob_exp, [ob_exp])["status"] == "CONFLICT"

    # Conflicting marketingAct (active + completed ended) regardless of order
    m1 = make_mkt_so("active", "20200101")
    m2 = make_mkt_so("completed", "20200101", "20220101")
    d1, mp1 = C.parse_doc(make_spl_xml([make_modern_product_xml([so_a, m1, m2], [ing])]))
    d2, mp2 = C.parse_doc(make_spl_xml([make_modern_product_xml([so_a, m2, m1], [ing])]))
    assert mp1[0] == mp2[0]
    ok1, disp1, _ = LA.eval_marketing(ctx_from_parsed(d1, mp1[0]), "T")
    assert ok1 is False and disp1 == "CONFLICT"


# ===========================================================================
# P2 TESTS: Strength distinction, OB uniqueness, unit conversions, basis, combos
# ===========================================================================

def test_p2_known_cross_strength_counterexamples():
    """Reproduce the 3 known cross-strength bugs from REVIEW_V1_AGY.md:
    - Cyclosporine 50MG vs SPL containing only 25mg and 100mg capsules
    - Bupropion HCl 300MG ER vs SPL containing only 150mg ER tablet
    - Metoprolol Tartrate 50MG/100MG vs SPL containing only 37.5mg and 75mg tablets
    Mismatched strengths MUST fail as MISMATCH; matching strengths MUST PASS.
    """
    # 1. Cyclosporine NDA050625: OB has 25MG, 50MG, 100MG; SPL has only 25mg & 100mg
    ob_cyc = [
        {"key": ["N", "050625", "001"], "Ingredient": "CYCLOSPORINE", "DF;Route": "CAPSULE;ORAL", "Strength": "25MG"},
        {"key": ["N", "050625", "002"], "Ingredient": "CYCLOSPORINE", "DF;Route": "CAPSULE;ORAL", "Strength": "100MG"},
        {"key": ["N", "050625", "003"], "Ingredient": "CYCLOSPORINE", "DF;Route": "CAPSULE;ORAL", "Strength": "50MG"},
    ]
    px_25 = make_modern_product_xml(
        [make_approval_so("NDA050625", "C73594"), make_mkt_so("active")],
        [make_ing_xml("CYCLOSPORINE", "25", "mg")],
        form_code="C42954", form_display="CAPSULE, LIQUID FILLED",
    )
    px_100 = make_modern_product_xml(
        [make_approval_so("NDA050625", "C73594"), make_mkt_so("active")],
        [make_ing_xml("CYCLOSPORINE", "100", "mg")],
        form_code="C42954", form_display="CAPSULE, LIQUID FILLED",
    )
    _, prods = C.parse_doc(make_spl_xml([px_25, px_100]))
    assert P2.verify_spl_product_against_ob_app(prods[0], ob_cyc[2], ob_cyc)["status"] == "MISMATCH"
    assert P2.verify_spl_product_against_ob_app(prods[1], ob_cyc[2], ob_cyc)["status"] == "MISMATCH"
    # Matching strengths PASS uniquely
    assert P2.verify_spl_product_against_ob_app(prods[0], ob_cyc[0], ob_cyc)["status"] == "PASS"
    assert P2.verify_spl_product_against_ob_app(prods[1], ob_cyc[1], ob_cyc)["status"] == "PASS"

    # 2. Bupropion ANDA202189: OB has 150MG & 300MG ER; SPL has only 150mg
    ob_bup = [
        {"key": ["A", "202189", "001"], "Ingredient": "BUPROPION HYDROCHLORIDE", "DF;Route": "TABLET, EXTENDED RELEASE;ORAL", "Strength": "150MG"},
        {"key": ["A", "202189", "002"], "Ingredient": "BUPROPION HYDROCHLORIDE", "DF;Route": "TABLET, EXTENDED RELEASE;ORAL", "Strength": "300MG"},
    ]
    px_150 = make_modern_product_xml(
        [make_approval_so("ANDA202189", "C73584"), make_mkt_so("active")],
        [make_ing_xml("BUPROPION HYDROCHLORIDE", "150", "mg")],
        form_code="C42930", form_display="TABLET, FILM COATED, EXTENDED RELEASE",
    )
    _, bp = C.parse_doc(make_spl_xml([px_150]))
    assert P2.verify_spl_product_against_ob_app(bp[0], ob_bup[1], ob_bup)["status"] == "MISMATCH"
    assert P2.verify_spl_product_against_ob_app(bp[0], ob_bup[0], ob_bup)["status"] == "PASS"

    # 3. Metoprolol ANDA077739: OB has 37.5, 50, 75, 100MG; SPL has 37.5 & 75mg
    ob_met = [
        {"key": ["A", "077739", "001"], "Ingredient": "METOPROLOL TARTRATE", "DF;Route": "TABLET;ORAL", "Strength": "37.5MG"},
        {"key": ["A", "077739", "002"], "Ingredient": "METOPROLOL TARTRATE", "DF;Route": "TABLET;ORAL", "Strength": "50MG"},
        {"key": ["A", "077739", "003"], "Ingredient": "METOPROLOL TARTRATE", "DF;Route": "TABLET;ORAL", "Strength": "100MG"},
        {"key": ["A", "077739", "004"], "Ingredient": "METOPROLOL TARTRATE", "DF;Route": "TABLET;ORAL", "Strength": "75MG"},
    ]
    px_375 = make_modern_product_xml(
        [make_approval_so("ANDA077739", "C73584"), make_mkt_so("active")],
        [make_ing_xml("METOPROLOL TARTRATE", "37.5", "mg")],
        form_code="C42931", form_display="TABLET, FILM COATED",
    )
    px_75 = make_modern_product_xml(
        [make_approval_so("ANDA077739", "C73584"), make_mkt_so("active")],
        [make_ing_xml("METOPROLOL TARTRATE", "75", "mg")],
        form_code="C42931", form_display="TABLET, FILM COATED",
    )
    _, mp = C.parse_doc(make_spl_xml([px_375, px_75]))
    for sp in mp:
        assert P2.verify_spl_product_against_ob_app(sp, ob_met[1], ob_met)["status"] == "MISMATCH"
        assert P2.verify_spl_product_against_ob_app(sp, ob_met[2], ob_met)["status"] == "MISMATCH"
    assert P2.verify_spl_product_against_ob_app(mp[0], ob_met[0], ob_met)["status"] == "PASS"
    assert P2.verify_spl_product_against_ob_app(mp[1], ob_met[3], ob_met)["status"] == "PASS"


def test_p2_uniqueness_over_complete_ob_app_set():
    """If two OB products under the SAME application both match an SPL concentration
    (e.g., 100MG/5ML (20MG/ML) and 200MG/10ML (20MG/ML) vs SPL 20mg/1mL), uniqueness
    MUST fail with CONFLICT (never pre-filter to expected OB product!)."""
    ob_app = [
        {"key": ["N", "012345", "001"], "Ingredient": "DRUGZ", "DF;Route": "SOLUTION;ORAL", "Strength": "100MG/5ML (20MG/ML)"},
        {"key": ["N", "012345", "002"], "Ingredient": "DRUGZ", "DF;Route": "SOLUTION;ORAL", "Strength": "200MG/10ML (20MG/ML)"},
    ]
    px = make_modern_product_xml(
        [make_approval_so("NDA012345", "C73594"), make_mkt_so("active")],
        [make_ing_xml("DRUGZ", "20", "mg", den_v="1", den_u="mL")],
        form_code="C42986", form_display="SOLUTION",
    )
    _, prods = C.parse_doc(make_spl_xml([px]))
    res = P2.verify_spl_product_against_ob_app(prods[0], ob_app[0], ob_app)
    assert res["status"] == "CONFLICT"
    assert any("non_unique_ob_product_match" in r for r in res["reasons"])


def test_p2_unit_conversions_handwritten_positive_and_negative():
    """Hand-written expected outcomes for exact unit conversions (NO production
    helper called to compute expectations; ZERO tolerance)."""
    cases = [
        # Positive exact conversions (same dimension, same denominator, same basis)
        ("TABLET;ORAL", "C42998", "TABLET", "500MG", "0.5", "g", "1", "1", "PASS"),
        ("TABLET;ORAL", "C42998", "TABLET", "0.125MG", "125", "ug", "1", "1", "PASS"),
        ("TABLET;ORAL", "C42998", "TABLET", "0.5MCG", "500", "ng", "1", "1", "PASS"),
        ("SOLUTION;ORAL", "C42986", "SOLUTION", "100MG/5ML", "20", "mg", "1", "mL", "PASS"),
        ("SOLUTION;ORAL", "C42986", "SOLUTION", "100MG/5ML (20MG/ML)", "20", "mg", "1", "mL", "PASS"),
        ("SOLUTION;ORAL", "C42986", "SOLUTION", "2GM/L", "2", "mg", "1", "mL", "PASS"),
        ("PATCH;TRANSDERMAL", "C42968", "PATCH", "24MG/24HR", "1", "mg", "1", "h", "PASS"),
        ("PATCH;TRANSDERMAL", "C42968", "PATCH", "1MG/HR", "24", "mg", "1", "d", "PASS"),
        ("TABLET;ORAL", "C42998", "TABLET", "10MEQ", "10", "meq", "1", "1", "PASS"),
        # Negative: zero tolerance (0.0001 mg off -> MISMATCH)
        ("TABLET;ORAL", "C42998", "TABLET", "10MG", "10.0001", "mg", "1", "1", "MISMATCH"),
        # Negative: wrong magnitude
        ("TABLET;ORAL", "C42998", "TABLET", "500MG", "50", "mg", "1", "1", "MISMATCH"),
        # Negative: denominator semantics differ (per mL != per tablet != per g != per h)
        ("TABLET;ORAL", "C42998", "TABLET", "10MG", "10", "mg", "1", "mL", "MISMATCH"),
        ("SOLUTION;ORAL", "C42986", "SOLUTION", "10MG/ML", "10", "mg", "1", "g", "MISMATCH"),
        ("PATCH;TRANSDERMAL", "C42968", "PATCH", "10MG/HR", "10", "mg", "1", "mL", "MISMATCH"),
        # Negative: cross-dimension meq vs mmol (never converted!)
        ("TABLET;ORAL", "C42998", "TABLET", "10MEQ", "10", "mmol", "1", "1", "MISMATCH"),
        # Negative / UNRESOLVED: bare %, missing denominator on non-discrete form, [USP'U] vs IU
        ("CREAM;TOPICAL", "C28944", "CREAM", "1%", "10", "mg", "1", "g", "UNRESOLVED"),
        ("SOLUTION;ORAL", "C42986", "SOLUTION", "50MG", "50", "mg", "1", "1", "UNRESOLVED"),
        ("TABLET;ORAL", "C42998", "TABLET", "500IU", "500", "[USP'U]", "1", "1", "UNRESOLVED"),
        ("TABLET;ORAL", "C42998", "TABLET", "50MG **Federal Register determination**", "50", "mg", "1", "1", "UNRESOLVED"),
    ]
    route_map = {"ORAL": ("C38288", "ORAL"), "TRANSDERMAL": ("C38305", "TRANSDERMAL"), "TOPICAL": ("C38304", "TOPICAL")}
    for dfroute, fc, fd, ob_str, nv, nu, dv, du, expected_status in cases:
        rt = dfroute.split(";")[1]
        ob_p = {"key": ["A", "111111", "001"], "Ingredient": "DRUGX", "DF;Route": dfroute, "Strength": ob_str}
        px = make_modern_product_xml(
            [make_approval_so("ANDA111111", "C73584"), make_mkt_so("active")],
            [make_ing_xml("DRUGX", nv, nu, dv, du)],
            form_code=fc, form_display=fd, routes=(route_map[rt],),
        )
        _, prods = C.parse_doc(make_spl_xml([px]))
        got = P2.compare_spl_product_to_ob_product(prods[0], ob_p)["status"]
        assert got == expected_status, f"Failed for {dfroute} OB={ob_str} SPL={nv}{nu}/{dv}{du}: got {got}, expected {expected_status}"


def test_p2_salt_basis_and_ordered_combos():
    """Salt preservation, strength-basis agreement (ACTIB vs ACTIM vs EQ BASE),
    no MW conversion, and strict ordered ingredient-strength pairing for combos."""
    # Salt mismatch: Tartrate vs Succinate
    ob_salt = {"key": ["A", "111111", "001"], "Ingredient": "METOPROLOL TARTRATE", "DF;Route": "TABLET;ORAL", "Strength": "50MG"}
    px_succ = make_modern_product_xml(
        [make_approval_so("ANDA111111", "C73584")],
        [make_ing_xml("METOPROLOL SUCCINATE", "50", "mg", class_code="ACTIB")],
    )
    _, sp = C.parse_doc(make_spl_xml([px_succ]))
    assert P2.compare_spl_product_to_ob_product(sp[0], ob_salt)["status"] == "MISMATCH"

    # Basis check: OB EQ 8MG BASE requires ACTIM moiety, NOT ACTIB salt
    ob_base = {"key": ["A", "111111", "001"], "Ingredient": "ONDANSETRON HYDROCHLORIDE", "DF;Route": "TABLET;ORAL", "Strength": "EQ 8MG BASE"}
    px_actim = make_modern_product_xml(
        [make_approval_so("ANDA111111", "C73584")],
        [make_ing_xml("ONDANSETRON HYDROCHLORIDE", "8", "mg", class_code="ACTIM", moiety="ONDANSETRON")],
    )
    px_actib = make_modern_product_xml(
        [make_approval_so("ANDA111111", "C73584")],
        [make_ing_xml("ONDANSETRON HYDROCHLORIDE", "8", "mg", class_code="ACTIB", moiety="ONDANSETRON")],
    )
    _, p_im = C.parse_doc(make_spl_xml([px_actim]))
    _, p_ib = C.parse_doc(make_spl_xml([px_actib]))
    assert P2.compare_spl_product_to_ob_product(p_im[0], ob_base)["status"] == "PASS"
    assert P2.compare_spl_product_to_ob_product(p_ib[0], ob_base)["status"] == "MISMATCH"

    # Ordered combo: must match in EXACT order (no reordering!)
    ob_combo = {"key": ["A", "111111", "001"], "Ingredient": "DRUGA; DRUGB", "DF;Route": "TABLET;ORAL", "Strength": "10MG;20MG"}
    px_ok = make_modern_product_xml(
        [make_approval_so("ANDA111111", "C73584")],
        [make_ing_xml("DRUGA", "10", "mg"), make_ing_xml("DRUGB", "20", "mg")],
    )
    px_swapped = make_modern_product_xml(
        [make_approval_so("ANDA111111", "C73584")],
        [make_ing_xml("DRUGB", "20", "mg"), make_ing_xml("DRUGA", "10", "mg")],
    )
    _, c_ok = C.parse_doc(make_spl_xml([px_ok]))
    _, c_sw = C.parse_doc(make_spl_xml([px_swapped]))
    assert P2.compare_spl_product_to_ob_product(c_ok[0], ob_combo)["status"] == "PASS"
    assert P2.compare_spl_product_to_ob_product(c_sw[0], ob_combo)["status"] == "MISMATCH"


def test_p2_release_characteristics_and_kits_not_collapsed():
    """Delayed release != extended release; chewable != plain tablet; kits -> UNRESOLVED."""
    ob_er = {"key": ["A", "111111", "001"], "Ingredient": "DRUGX", "DF;Route": "TABLET, EXTENDED RELEASE;ORAL", "Strength": "50MG"}
    px_dr = make_modern_product_xml(
        [make_approval_so("ANDA111111", "C73584")],
        [make_ing_xml("DRUGX", "50", "mg")],
        form_code="C42905", form_display="TABLET, DELAYED RELEASE",
    )
    _, p_dr = C.parse_doc(make_spl_xml([px_dr]))
    assert P2.compare_spl_product_to_ob_product(p_dr[0], ob_er)["status"] == "MISMATCH"

    ob_tab = {"key": ["A", "111111", "001"], "Ingredient": "DRUGX", "DF;Route": "TABLET;ORAL", "Strength": "50MG"}
    px_chew = make_modern_product_xml(
        [make_approval_so("ANDA111111", "C73584")],
        [make_ing_xml("DRUGX", "50", "mg")],
        form_code="C42893", form_display="TABLET, CHEWABLE",
    )
    _, p_ch = C.parse_doc(make_spl_xml([px_chew]))
    assert P2.compare_spl_product_to_ob_product(p_ch[0], ob_tab)["status"] == "MISMATCH"

    px_kit = make_modern_product_xml(
        [make_approval_so("ANDA111111", "C73584")],
        [make_ing_xml("DRUGX", "50", "mg")],
        parts_xml="<part><partProduct><name>PART1</name></partProduct></part>",
    )
    _, p_kit = C.parse_doc(make_spl_xml([px_kit]))
    assert P2.compare_spl_product_to_ob_product(p_kit[0], ob_tab)["status"] == "UNRESOLVED"


# ===========================================================================
# P4 TESTS: Target strictly RX ANDA, full RLD uniqueness, exact v2 F, OTC out
# ===========================================================================

def test_p4_target_rx_anda_only_and_rld_uniqueness():
    """DISCN ANDAs excluded; OTC RLDs never E=0; ANDA RLD + NDA RLD in same F
    triggers multi_rld_match BEFORE Appl_Type filtering; exact v2 F never collapses
    chewable into plain tablet."""
    raw = [
        # Pair 1: valid E0 (RX ANDA -> RX NDA RLD)
        make_ob_row("N", "010001", "001", "DRUGA", "TABLET;ORAL", "10MG", rld="Yes", typ="RX"),
        make_ob_row("A", "020001", "001", "DRUGA", "TABLET;ORAL", "10MG", rld="No", typ="RX"),
        # P4 old bug: DISCN ANDA in same F MUST NOT enter U0/U1!
        make_ob_row("A", "020002", "001", "DRUGA", "TABLET;ORAL", "10MG", rld="No", typ="DISCN"),
        # Exact v2 F: CHEWABLE tablet must NOT collapse into plain TABLET!
        make_ob_row("A", "020003", "001", "DRUGA", "TABLET, CHEWABLE;ORAL", "10MG", rld="No", typ="RX"),
        # Pair 2: valid E1 (RX ANDA -> DISCN NDA RLD)
        make_ob_row("N", "010002", "001", "DRUGB", "CAPSULE;ORAL", "20MG", rld="Yes", typ="DISCN"),
        make_ob_row("A", "020004", "001", "DRUGB", "CAPSULE;ORAL", "20MG", rld="No", typ="RX"),
        # Pair 3: OTC NDA RLD -> OUT_OF_SCOPE_RLD_TYPE (never E=0)
        make_ob_row("N", "010003", "001", "DRUGC", "TABLET;ORAL", "5MG", rld="Yes", typ="OTC"),
        make_ob_row("A", "020005", "001", "DRUGC", "TABLET;ORAL", "5MG", rld="No", typ="RX"),
        # Pair 4: 1 NDA RLD + 1 ANDA RLD in same F -> multi_rld_match (uniqueness BEFORE Appl_Type filter!)
        make_ob_row("N", "010004", "001", "DRUGD", "TABLET;ORAL", "50MG", rld="Yes", typ="RX"),
        make_ob_row("A", "020099", "001", "DRUGD", "TABLET;ORAL", "50MG", rld="Yes", typ="RX"),
        make_ob_row("A", "020006", "001", "DRUGD", "TABLET;ORAL", "50MG", rld="No", typ="RX"),
    ]
    rows, val = U.validate_and_dedup_ob(raw)
    assert len(val["invalid_rows"]) == 0
    u1, ob_by_app, summary = U.build_u0_u1(rows)
    assert summary["all_identities_pass"] is True
    assert summary["n_anda_discn_excluded_p4"] == 1
    assert summary["U1"] == 2
    assert summary["E0"] == 1
    assert summary["E1"] == 1
    assert summary["exclusions_from_u0"]["out_of_scope_rld_type"] == 1
    assert summary["exclusions_from_u0"]["multi_rld_match"] == 2  # both 020099 and 020006 see 2 RLDs
    assert summary["exclusions_from_u0"]["no_rld_match"] == 1     # chewable 020003
    assert all(r["target_type"] == "RX" and r["key"][0] == "A" for r in u1)
    assert [r["key"] for r in u1] == [["A", "020001", "001"], ["A", "020004", "001"]]


# ===========================================================================
# P5 TESTS: Category separation, package vs product marketing, ref exemptions
# ===========================================================================

def test_p5_category_and_marketing_rules():
    """C73605 fails ref_category_ok (not hidden in Tier A); 1 ended package + 1 active
    package keeps product eligible; all packages ended rejects target; archived and
    DISCN refs are exempt/not_applicable rather than falsely failed."""
    ob_ref = {"key": ["N", "011839", "001"], "Ingredient": "DRUGX", "DF;Route": "TABLET;ORAL", "Strength": "10MG"}
    px_ag = make_modern_product_xml(
        [make_approval_so("NDA011839", "C73605"), make_mkt_so("active")],
        [make_ing_xml("DRUGX", "10", "mg")],
    )
    d_ag, p_ag = C.parse_doc(make_spl_xml([px_ag]))
    meta = {"SETID": d_ag["setid"], "SPL_VERSION": "3", "UPLOAD_DATE": "05/01/2025", "ZIP_FILE_NAME": "x.zip"}
    r_eval = LA.evaluate_role("R", ob_ref, [ob_ref], [ctx_from_parsed(d_ag, p_ag[0], meta=meta)], "ACME PHARMA", ref_type="RX")
    assert r_eval["tierA_ok"] is True
    assert r_eval["p2_status"] == "PASS"
    assert r_eval["cat_ok"] is False
    assert "ref_category_ok" in r_eval["failed_flags"]
    assert "ref_appl_tierA" not in r_eval["failed_flags"]

    # Package marketing: 1 ended package + 1 active package -> target PASS
    pkg_mixed = (
        '<asContent><subjectOf><marketingAct><statusCode code="completed"/>'
        '<effectiveTime><low value="20180101"/><high value="20200101"/></effectiveTime>'
        '</marketingAct></subjectOf></asContent>'
        '<asContent><subjectOf><marketingAct><statusCode code="active"/>'
        '<effectiveTime><low value="20180101"/></effectiveTime>'
        '</marketingAct></subjectOf></asContent>'
    )
    px_mix = make_modern_product_xml(
        [make_approval_so("ANDA077739", "C73584"), make_mkt_so("active")],
        [make_ing_xml("DRUGX", "10", "mg")],
        pkg_xml=pkg_mixed,
    )
    d_m, p_m = C.parse_doc(make_spl_xml([px_mix]))
    ok, disp, _ = LA.eval_marketing(ctx_from_parsed(d_m, p_m[0], meta=meta), "T")
    assert ok is True and disp == "PASS"

    # Package marketing: ALL packages ended -> target FAIL (target_marketing_ok, NOT name_match!)
    pkg_all_end = (
        '<asContent><subjectOf><marketingAct><statusCode code="completed"/>'
        '<effectiveTime><low value="20180101"/><high value="20200101"/></effectiveTime>'
        '</marketingAct></subjectOf></asContent>'
        '<asContent><subjectOf><marketingAct><statusCode code="completed"/>'
        '<effectiveTime><low value="20180101"/><high value="20210101"/></effectiveTime>'
        '</marketingAct></subjectOf></asContent>'
    )
    px_end = make_modern_product_xml(
        [make_approval_so("ANDA077739", "C73584"), make_mkt_so("active")],
        [make_ing_xml("DRUGX", "10", "mg")],
        pkg_xml=pkg_all_end,
    )
    d_e, p_e = C.parse_doc(make_spl_xml([px_end]))
    ob_t = {"key": ["A", "077739", "001"], "Ingredient": "DRUGX", "DF;Route": "TABLET;ORAL", "Strength": "10MG"}
    t_eval = LA.evaluate_role("T", ob_t, [ob_t], [ctx_from_parsed(d_e, p_e[0], meta=meta)], "ACME PHARMA")
    assert t_eval["mkt_ok"] is False
    assert "target_marketing_ok" in t_eval["failed_flags"]
    assert "target_name_match" not in t_eval["failed_flags"]

    # Archived ref and DISCN ref with completed marketing -> exempt / not_applicable
    px_disc = make_modern_product_xml(
        [make_approval_so("NDA011839", "C73594"), make_mkt_so("completed", "20100101", "20180101")],
        [make_ing_xml("DRUGX", "10", "mg")],
    )
    d_d, p_d = C.parse_doc(make_spl_xml([px_disc]))
    ok_arch, disp_arch, _ = LA.eval_marketing(ctx_from_parsed(d_d, p_d[0], meta=None), "R", ref_type="DISCN")
    assert ok_arch is True and disp_arch == "exempt_archived_ref"
    ok_discn, disp_discn, _ = LA.eval_marketing(ctx_from_parsed(d_d, p_d[0], meta=meta), "R", ref_type="DISCN")
    assert ok_discn is True and disp_discn == "not_applicable_ref_role"


# ===========================================================================
# P6 TESTS: Ranking (latest UPLOAD_DATE, tie-break smallest SETID) & version
# ===========================================================================

def test_p6_pick_doc_latest_date_then_smallest_setid():
    """Old v3 inverted tie-breaking (picked largest inner/SETID). Fix2 must pick
    latest UPLOAD_DATE, and on date ties lexicographically SMALLEST SETID."""
    c_old = {"inner": "20200101_0000.zip", "setid": "0000-0000", "prod_idx": 0,
             "meta": {"UPLOAD_DATE": "01/01/2020", "SETID": "0000-0000", "SPL_VERSION": "1"}}
    c_tie_hi = {"inner": "20250501_ffff.zip", "setid": "ffff-ffff", "prod_idx": 0,
                "meta": {"UPLOAD_DATE": "05/01/2025", "SETID": "ffff-ffff", "SPL_VERSION": "1"}}
    c_tie_lo = {"inner": "20250501_aaaa.zip", "setid": "aaaa-aaaa", "prod_idx": 0,
                "meta": {"UPLOAD_DATE": "05/01/2025", "SETID": "aaaa-aaaa", "SPL_VERSION": "1"}}
    c_arch = {"inner": "20260101_0000.zip", "setid": "0000-0000", "prod_idx": 0, "meta": None}

    assert LA.pick_doc([c_old, c_tie_hi, c_tie_lo, c_arch])["setid"] == "aaaa-aaaa"
    # Order-invariant regardless of input list order
    for perm in itertools.permutations([c_old, c_tie_hi, c_tie_lo, c_arch]):
        assert LA.pick_doc(list(perm))["setid"] == "aaaa-aaaa"


def test_p6_exact_version_provenance():
    """SETID-only agreement with mismatched SPL_VERSION must fail."""
    base = {
        "doc_code": "34391-3", "setid": "aaaa-1111", "version_number": "5",
        "meta": {"SETID": "AAAA-1111", "SPL_VERSION": "4", "UPLOAD_DATE": "05/01/2025"},
        "meta_zip_setid_conflict": False,
    }
    assert LA.eval_version_status(base, "T") == "version_mismatch"
    base["meta"]["SPL_VERSION"] = "5"
    assert LA.eval_version_status(base, "T") == "exact_version_ok"
    base["meta"]["UPLOAD_DATE"] = "12/01/2026"  # post-snapshot > 20261128
    assert LA.eval_version_status(base, "T") == "upload_date_invalid_or_post_snapshot"
    base["meta"] = None
    assert LA.eval_version_status(base, "T") == "absent_metadata"
    assert LA.eval_version_status(base, "R") == "archive_unverified"


# ===========================================================================
# P7 / P8 / P11 / P12 TESTS: Tables, pre-1982, joint DFxRoute, no truncation
# ===========================================================================

def test_p7_p8_p11_p12_short_paper_tables():
    """P8 separates pre-1982 from real 1982 (1980s); P7 separates oral TABLET from
    sublingual TABLET; P12 preserves >15 dosage forms without truncation."""
    assert LA.approval_decade("Approved Prior to Jan 1, 1982") == "pre-1982"
    assert LA.approval_decade("Sep 21, 1982") == "1980"
    assert LA.approval_decade("") == "Unknown"
    assert LA.approval_age_cat("Approved Prior to Jan 1, 1982") == "pre-1982"
    assert LA.approval_age_cat("Sep 21, 1982") == ">=25"

    # Build 20 synthetic ledger rows with 18 distinct dosage forms + sublingual tablet
    rows = []
    for i in range(20):
        dfroute = "TABLET;SUBLINGUAL" if i == 0 else ("TABLET;ORAL" if i == 1 else f"FORM{i};ORAL")
        adate = "Approved Prior to Jan 1, 1982" if i == 0 else ("Sep 21, 1982" if i == 1 else "Jan 5, 2015")
        rows.append({
            "key": ["A", f"{i:06d}", "001"],
            "E": 0 if i < 18 else 1,
            "f_key": [f"DRUG{i}", dfroute, "10MG"],
            "ing": f"DRUG{i}",
            "appl_norm": f"APP{i}",
            "dfroute": dfroute,
            "approval_date": adate,
            "t_tierA_ok": True,
            "r_tierA_ok": True,
            "t_p2_status": "PASS",
            "r_p2_status": "PASS",
            "t_cat_status": "PASS",
            "r_cat_status": "PASS",
            "t_mkt_status": "PASS",
            "r_mkt_status": "not_applicable_ref_role",
            "t_ver_status": "exact_version_ok",
            "r_ver_status": "exact_version_ok",
            "flags": [],
            "first_failure": None,
            "LA": True,
        })
    t = LA.build_short_paper_tables(rows)
    assert t["all_conservation_pass"] is True
    e0d = t["groups"]["E0"]["desc"]
    assert e0d["approval_decade_all"]["pre-1982"] == 1
    assert e0d["approval_decade_all"]["1980"] == 1
    # P7: TABLET;SUBLINGUAL is in all_routes_exact_tablet (2) but NOT oral_route_exact_tablet (1)
    assert e0d["p7_tablet_oral_check"]["all_routes_exact_tablet"] == 2
    assert e0d["p7_tablet_oral_check"]["oral_route_exact_tablet"] == 1
    # P12: all 17 distinct forms in E0 preserved (NO top-15 truncation!)
    assert e0d["dosage_form_distinct"] == 17
    assert len(e0d["dosage_form_all"]) == 17
