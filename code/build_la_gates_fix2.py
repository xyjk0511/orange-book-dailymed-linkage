"""v3_fix2 L_A ledger, structural gates (G0-G6 only), coverage, short-paper tables,
and v3-vs-fix2 comparison.

Implements all unified fixes per preseal/CORRECTION_SPEC_v3fix.md:
- P1: consumes spl_products_part{1..5}.jsonl from spl_census_fix2.py (all sibling <subjectOf>)
- P2: product-scoped application + complete presentation verified against complete OB
  application product set via p2_presentation.py (PASS / MISMATCH / UNRESOLVED / CONFLICT)
- P4: consumes U0/U1 rebuilt strictly for RX ANDA targets from build_u0_u1_fix2.py
- P5: category and marketing rules separated from Tier A and name match; package-level
  termination != product termination; archived & discontinued reference exemptions
  preserved; unassessed / not_applicable / fail strictly separated
- P6: candidate ranking by latest UPLOAD_DATE, tie-broken by lexicographically SMALLEST SETID
- P7/P8/P11/P12: joint DFxRoute + full un-truncated categories + Unknown; separate
  'pre-1982' (never 1980s, real 1982 in 1980s); canonical F-family definition.

STRICTLY NO safety/outcome content, NO v3 steps 4-5 (benchmark, tau, k, seed, draw).
"""
import argparse
import collections
import csv
import glob
import hashlib
import json
import os
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from build_u0_u1_fix2 import norm_name, nfkc_upper_ws  # noqa: E402
from p2_presentation import (  # noqa: E402
    FROZEN_UNIT_TABLE,
    verify_spl_product_against_ob_app,
)

DEFAULT_DATA_DIR = os.environ.get("P34_DATA_ROOT", "<DATA_ROOT>")
DEFAULT_OUT_DIR = os.environ.get("P34_WORK", SCRIPT_DIR)
OLD_V3_DIR = os.environ.get("P34_OLD_V3_DIR", os.path.join(os.path.dirname(SCRIPT_DIR), "v3"))

SNAPSHOT_DATE_STR = "20261128"
SNAPSHOT_DATE_INT = 20261128
TARGET_DOC_CODE = "34391-3"

# Strict full-string application prefix regex (ANDA/NDA/BLA only; no silent BA/BN)
APPL_EXT_RE = re.compile(r"^(ANDA|NDA|BLA)\s*0*(\d+)$", re.I)

CHECKLIST = [
    "target_appl_tierA",
    "ref_appl_tierA",
    "target_presentation_ok",
    "ref_presentation_ok",
    "target_category_ok",
    "ref_category_ok",
    "target_marketing_ok",
    "ref_marketing_ok",
    "target_name_match",
    "ref_name_match",
    "target_version_exact",
    "ref_version_exact",
    "target_retrieved",
    "ref_retrieved",
]
CHECKLIST_ORDER = {name: i for i, name in enumerate(CHECKLIST)}


def norm_appl_ext(ext):
    """Parse structured approval extension strictly: ANDA/NDA/BLA + digits -> (type, 6-digit no)."""
    if not ext:
        return None
    m = APPL_EXT_RE.fullmatch(ext.strip())
    if not m:
        return None
    pref = m.group(1).upper()
    num = m.group(2)
    if len(num) > 6:
        return None
    t = {"ANDA": "A", "NDA": "N", "BLA": "BLA"}[pref]
    return (t, num.zfill(6))


def parse_upload_date_int(ud):
    """Parse DailyMed metadata UPLOAD_DATE MM/DD/YYYY into YYYYMMDD int (0 if invalid)."""
    if not ud:
        return 0
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", ud.strip())
    if not m:
        return 0
    mm, dd, yyyy = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not (1 <= mm <= 12 and 1 <= dd <= 31 and 1900 <= yyyy <= 2100):
        return 0
    return yyyy * 10000 + mm * 100 + dd


def _parse_hl7_date8(d):
    """Parse HL7 YYYYMMDD date strictly (returns 8-digit string or None)."""
    if not d:
        return None
    s = str(d).strip()
    if not re.fullmatch(r"\d{8}", s):
        return None
    yyyy, mm, dd = int(s[:4]), int(s[4:6]), int(s[6:8])
    if not (1900 <= yyyy <= 2100 and 1 <= mm <= 12 and 1 <= dd <= 31):
        return None
    return s


def _eval_single_mkt_act(m, snapshot_date=SNAPSHOT_DATE_STR):
    """Evaluate one marketingAct dict -> ('ELIGIBLE'|'INELIGIBLE'|'UNRESOLVED', reason)."""
    st = (m.get("status") or "").strip().lower()
    lo_raw = m.get("low")
    hi_raw = m.get("high")
    lo = _parse_hl7_date8(lo_raw) if lo_raw else None
    hi = _parse_hl7_date8(hi_raw) if hi_raw else None

    if st in ("cancelled", "new"):
        return ("INELIGIBLE", f"mkt_status_{st}")
    if lo_raw and lo is None:
        return ("UNRESOLVED", f"mkt_uninterpretable_low:{lo_raw}")
    if lo and lo > snapshot_date:
        return ("INELIGIBLE", f"mkt_future_start:{lo}")

    if st == "completed":
        if not hi_raw:
            return ("UNRESOLVED", "mkt_completed_missing_high")
        if hi is None:
            return ("UNRESOLVED", f"mkt_completed_uninterpretable_high:{hi_raw}")
        if hi <= snapshot_date:
            return ("INELIGIBLE", f"mkt_completed_ended:{hi}")
        return ("ELIGIBLE", f"mkt_completed_future_end:{hi}")

    if st == "active":
        if hi_raw and hi is None:
            return ("UNRESOLVED", f"mkt_active_uninterpretable_high:{hi_raw}")
        if hi and hi <= snapshot_date:
            return ("INELIGIBLE", f"mkt_active_with_past_high:{hi}")
        return ("ELIGIBLE", "mkt_active")

    return ("UNRESOLVED", f"mkt_status_unknown:{st or 'empty'}")


def eval_category(cand, expected_appl_type):
    """P5: Evaluate marketing category code separately from Tier A.

    Returns (passed: bool, status: str, reason: str).
    """
    if cand["schema"] == "legacy":
        return (True, "schema_unavailable", "legacy_no_category_code")
    if cand["appl_conflict"]:
        return (False, "CONFLICT", "approval_conflict")
    code = cand.get("appl_code")
    expected_code = "C73584" if expected_appl_type == "A" else "C73594"
    if code == expected_code:
        return (True, "PASS", f"cat_{code}")
    if not code:
        return (False, "UNRESOLVED", "cat_missing_modern")
    return (False, "FAIL", f"cat_mismatch:{code}!={expected_code}")


def eval_marketing(cand, role, ref_type=None, snapshot_date=SNAPSHOT_DATE_STR):
    """P5: Evaluate marketing rule preserving scope, package-vs-product rule,
    and archived/discontinued reference exemptions.

    Returns (passed: bool, disposition: str, detail: str).
    Disposition is one of:
      - 'PASS'
      - 'FAIL'
      - 'UNRESOLVED'
      - 'CONFLICT'
      - 'exempt_archived_ref'      (not_applicable)
      - 'not_applicable_ref_role'  (not_applicable; target current-marketing rule does not apply)
      - 'schema_unavailable'       (legacy)
    """
    if cand["schema"] == "legacy":
        return (True, "schema_unavailable", "legacy_no_marketing_act")

    is_archived = (cand.get("meta") is None)
    mkts = cand.get("mkts") or []
    pkg_branches = cand.get("pkg_branches") or []

    # Reference role: target current-marketing requirement does NOT apply
    # (archived references explicitly exempt; DISCN references expected completed).
    # Still detect explicit cancelled / future-start / conflicting product mkts.
    if role == "R":
        obs_statuses = sorted({(m.get("status") or "none") for m in mkts})
        if is_archived:
            return (True, "exempt_archived_ref", f"archived_ref_exempt:obs={obs_statuses}")
        # Check for cancelled or future start on product-level marketingAct
        for m in mkts:
            st = (m.get("status") or "").strip().lower()
            lo = _parse_hl7_date8(m.get("low")) if m.get("low") else None
            if st == "cancelled":
                return (False, "FAIL", "ref_mkt_cancelled")
            if lo and lo > snapshot_date:
                return (False, "FAIL", f"ref_mkt_future_start:{lo}")
        tag = "discn_rld" if ref_type == "DISCN" else "rx_rld"
        return (True, "not_applicable_ref_role", f"ref_role_exempt_{tag}:obs={obs_statuses}")

    # Target role (role == "T"): evaluate product-level + package-level marketingAct
    if not mkts:
        # Modern target missing product-level marketingAct -> check packages or UNRESOLVED
        if not pkg_branches:
            return (False, "UNRESOLVED", "target_mkt_missing_modern")
        prod_state = "MISSING"
        prod_reason = "no_prod_mkt"
    else:
        evals = [_eval_single_mkt_act(m, snapshot_date) for m in mkts]
        states = {e[0] for e in evals}
        if len(states) > 1:
            return (False, "CONFLICT", "target_prod_mkt_conflict:" + ",".join(e[1] for e in evals))
        prod_state = next(iter(states))
        prod_reason = evals[0][1]
        if prod_state == "INELIGIBLE":
            return (False, "FAIL", f"target_prod:{prod_reason}")
        if prod_state == "UNRESOLVED":
            return (False, "UNRESOLVED", f"target_prod:{prod_reason}")

    # Package-level check: an ended package does NOT terminate an otherwise eligible
    # product if at least one package branch remains eligible; ONLY if ALL known
    # package branches are ineligible is the product rejected (v2 §3 / FIX1_PRO_REPLY).
    if pkg_branches:
        br_elig = 0
        br_inelig = 0
        br_unres = 0
        for br in pkg_branches:
            br_evals = [_eval_single_mkt_act(m, snapshot_date) for m in br]
            br_states = {e[0] for e in br_evals}
            if "INELIGIBLE" in br_states:
                br_inelig += 1
            elif "UNRESOLVED" in br_states:
                br_unres += 1
            else:
                br_elig += 1
        if br_elig >= 1:
            note = f"prod={prod_reason};pkgs_elig={br_elig},inelig={br_inelig},unres={br_unres}"
            return (True, "PASS", note)
        if br_unres >= 1 and br_inelig < len(pkg_branches):
            return (False, "UNRESOLVED", f"all_non_inelig_pkgs_unresolved:inelig={br_inelig},unres={br_unres}")
        return (False, "FAIL", f"all_packages_ineligible:{br_inelig}/{len(pkg_branches)}")

    # No package branches observed; rely on product-level PASS
    return (True, "PASS", f"prod={prod_reason};no_pkg_mkts")


def doc_rank_key(cand):
    """P6 exact ranking: snapshot-listed first, then LATEST UPLOAD_DATE,
    then lexicographically SMALLEST SETID (ascending), then smallest inner name.
    Lower tuple wins (use min(..., key=doc_rank_key)).
    """
    m = cand.get("meta")
    has_meta = 0 if m is not None else 1
    ud_int = parse_upload_date_int(m["UPLOAD_DATE"]) if m else 0
    sid = ((m["SETID"] if m else None) or cand.get("setid") or "").lower()
    return (has_meta, -ud_int, sid, cand["inner"].lower(), cand.get("prod_idx", 0))


def pick_doc(cands):
    """Select winning candidate per P6: latest UPLOAD_DATE, tie-break smallest SETID."""
    if not cands:
        return None
    return min(cands, key=doc_rank_key)


def eval_version_status(cand, role):
    """PREREG_v3 §3.3 exact version provenance for selected candidate."""
    if cand is None:
        return "not_evaluated"
    if role == "T" and cand.get("doc_code") != TARGET_DOC_CODE:
        return f"wrong_doc_code:{cand.get('doc_code')}"
    m = cand.get("meta")
    if m is None:
        return "archive_unverified" if role == "R" else "absent_metadata"
    if cand.get("meta_zip_setid_conflict"):
        return "setid_mismatch"
    xml_sid = (cand.get("setid") or "").strip().lower()
    meta_sid = (m.get("SETID") or "").strip().lower()
    if not xml_sid or xml_sid != meta_sid:
        return "setid_mismatch"
    xv = str(cand.get("version_number") or "").strip()
    mv = str(m.get("SPL_VERSION") or "").strip()
    if not xv or not mv or xv != mv:
        return "version_mismatch"
    ud_int = parse_upload_date_int(m.get("UPLOAD_DATE"))
    if ud_int == 0 or ud_int > SNAPSHOT_DATE_INT:
        return "upload_date_invalid_or_post_snapshot"
    return "exact_version_ok"


def eval_name_match(cand, ob_appl_norm):
    """Unchanged v2/v3 exact normalized applicant-name equality."""
    if cand.get("author_conflict"):
        return (False, "CONFLICT", "multiple_author_orgs")
    if not ob_appl_norm:
        return (False, "UNRESOLVED", "ob_appl_norm_missing")
    aorg = cand.get("author_org")
    if not aorg:
        return (False, "FAIL", "spl_author_missing")
    anorm = norm_name(aorg)
    if anorm == ob_appl_norm:
        return (True, "PASS", f"name_eq:{anorm}")
    return (False, "FAIL", f"name_mismatch:{anorm}!={ob_appl_norm}")


def evaluate_role(role, ob_expected, ob_app_products, raw_app_cands, ob_appl_norm, ref_type=None):
    """Evaluate one role (T or R) for an OB product through the full checklist.

    Tracks per-stage disposition cleanly (PASS / FAIL / UNRESOLVED / CONFLICT /
    not_applicable / not_evaluated) and preserves full provenance of the selected
    candidate (or best available candidate when failing downstream).
    """
    expected_appl_type = ob_expected["key"][0]

    # Stage 1: Tier A product-scoped structured application identifier
    valid_tiera = []
    conflict_tiera = []
    bad_oid_tiera = []
    for c in raw_app_cands:
        if c["appl_conflict"]:
            conflict_tiera.append(c)
        elif not c["appl_root_ok"]:
            bad_oid_tiera.append(c)
        else:
            valid_tiera.append(c)

    if not valid_tiera:
        if conflict_tiera:
            tiera_status = "CONFLICT"
            tiera_reason = "only_conflicting_approvals"
        elif bad_oid_tiera:
            tiera_status = "UNRESOLVED"
            tiera_reason = "only_non_fda_appl_root"
        else:
            tiera_status = "MISSING"
            tiera_reason = "no_product_scoped_tierA_approval"
        return {
            "tierA_ok": False,
            "tierA_status": tiera_status,
            "tierA_reason": tiera_reason,
            "tierA_cand_count": 0,
            "raw_app_cand_count": len(raw_app_cands),
            "p2_status": "not_evaluated",
            "p2_reasons": [],
            "p2_pass_count": 0,
            "cat_ok": None,
            "cat_status": "not_evaluated",
            "cat_observed_codes": [],
            "mkt_ok": None,
            "mkt_status": "not_evaluated",
            "mkt_detail": None,
            "name_ok": None,
            "name_status": "not_evaluated",
            "name_detail": None,
            "ver_ok": None,
            "ver_status": "not_evaluated",
            "ret_ok": None,
            "selected": None,
            "failed_flags": [f"{'target' if role == 'T' else 'ref'}_appl_tierA"],
        }

    # Record observed category codes across all Tier A candidates (transparent for P5!)
    obs_cat_codes = sorted({(c.get("appl_code") or "MISSING") for c in valid_tiera})

    # Stage 2: P2 Complete Presentation verified against COMPLETE OB product set for this app
    p2_results = []
    p2_pass_cands = []
    p2_statuses = []
    p2_sample_reasons = []
    for c in valid_tiera:
        p2 = verify_spl_product_against_ob_app(c, ob_expected, ob_app_products)
        p2_statuses.append(p2["status"])
        p2_results.append((c, p2))
        if p2["status"] == "PASS":
            c_with_p2 = dict(c)
            c_with_p2["_p2"] = p2
            p2_pass_cands.append(c_with_p2)
        elif len(p2_sample_reasons) < 5:
            p2_sample_reasons.extend(p2["reasons"][:2])

    # Check within-document multi-scope duplicate PASS conflict
    by_doc = collections.defaultdict(list)
    for c in p2_pass_cands:
        by_doc[c["inner"]].append(c)
    clean_p2_cands = []
    doc_scope_conflicts = []
    for inner, scopes in by_doc.items():
        if len(scopes) == 1:
            clean_p2_cands.append(scopes[0])
        else:
            # Multiple scopes in SAME doc passed for same OB product: check agreement
            sigs = {
                (
                    s.get("appl_code"),
                    tuple((m["status"], m["low"], m["high"]) for m in (s.get("mkts") or [])),
                )
                for s in scopes
            }
            if len(sigs) > 1:
                doc_scope_conflicts.append(inner)
            else:
                # Identical category & marketing; deterministically pick lowest prod_idx
                clean_p2_cands.append(min(scopes, key=lambda x: x["prod_idx"]))

    if clean_p2_cands:
        p2_agg_status = "PASS"
    elif doc_scope_conflicts or "CONFLICT" in p2_statuses:
        p2_agg_status = "CONFLICT"
    elif "UNRESOLVED" in p2_statuses:
        p2_agg_status = "UNRESOLVED"
    else:
        p2_agg_status = "MISMATCH"

    prefix = "target" if role == "T" else "ref"
    failed_flags = []

    if p2_agg_status != "PASS":
        failed_flags.append(f"{prefix}_presentation_ok")
        # Also evaluate category marginally on valid_tiera for diagnostics, but mark
        # downstream selection/version as not_evaluated (no valid presentation candidate)
        cat_any_ok = any(eval_category(c, expected_appl_type)[0] for c in valid_tiera)
        if not cat_any_ok:
            failed_flags.append(f"{prefix}_category_ok")
        return {
            "tierA_ok": True,
            "tierA_status": "PASS",
            "tierA_reason": "tierA_ok",
            "tierA_cand_count": len(valid_tiera),
            "raw_app_cand_count": len(raw_app_cands),
            "p2_status": p2_agg_status,
            "p2_reasons": sorted(set(p2_sample_reasons))[:5],
            "p2_pass_count": 0,
            "cat_ok": cat_any_ok,
            "cat_status": "PASS" if cat_any_ok else "FAIL",
            "cat_observed_codes": obs_cat_codes,
            "mkt_ok": None,
            "mkt_status": "not_evaluated",
            "mkt_detail": None,
            "name_ok": None,
            "name_status": "not_evaluated",
            "name_detail": None,
            "ver_ok": None,
            "ver_status": "not_evaluated",
            "ret_ok": None,
            "selected": None,
            "failed_flags": failed_flags,
        }

    # Stage 3: Category rule on P2-verified candidates (SEPARATE from Tier A!)
    cat_cands = []
    cat_fail_reasons = []
    for c in clean_p2_cands:
        ok, st, rsn = eval_category(c, expected_appl_type)
        if ok:
            c_next = dict(c)
            c_next["_cat"] = (st, rsn)
            cat_cands.append(c_next)
        else:
            cat_fail_reasons.append(rsn)

    if not cat_cands:
        failed_flags.append(f"{prefix}_category_ok")
        sel_diag = pick_doc(clean_p2_cands)
        return {
            "tierA_ok": True,
            "tierA_status": "PASS",
            "tierA_reason": "tierA_ok",
            "tierA_cand_count": len(valid_tiera),
            "raw_app_cand_count": len(raw_app_cands),
            "p2_status": "PASS",
            "p2_reasons": [],
            "p2_pass_count": len(clean_p2_cands),
            "cat_ok": False,
            "cat_status": "FAIL",
            "cat_observed_codes": sorted(set(cat_fail_reasons))[:5],
            "mkt_ok": None,
            "mkt_status": "not_evaluated",
            "mkt_detail": None,
            "name_ok": None,
            "name_status": "not_evaluated",
            "name_detail": None,
            "ver_ok": None,
            "ver_status": "not_evaluated",
            "ret_ok": None,
            "selected": sel_diag,
            "failed_flags": failed_flags,
        }

    # Stage 4: Marketing rule on category-ok candidates (SEPARATE from name match!)
    mkt_cands = []
    mkt_fail_disps = []
    mkt_fail_details = []
    for c in cat_cands:
        ok, disp, det = eval_marketing(c, role, ref_type=ref_type)
        if ok:
            c_next = dict(c)
            c_next["_mkt"] = (disp, det)
            mkt_cands.append(c_next)
        else:
            mkt_fail_disps.append(disp)
            mkt_fail_details.append(det)

    if not mkt_cands:
        failed_flags.append(f"{prefix}_marketing_ok")
        sel_diag = pick_doc(cat_cands)
        mkt_st = "CONFLICT" if "CONFLICT" in mkt_fail_disps else ("UNRESOLVED" if "UNRESOLVED" in mkt_fail_disps else "FAIL")
        return {
            "tierA_ok": True,
            "tierA_status": "PASS",
            "tierA_reason": "tierA_ok",
            "tierA_cand_count": len(valid_tiera),
            "raw_app_cand_count": len(raw_app_cands),
            "p2_status": "PASS",
            "p2_reasons": [],
            "p2_pass_count": len(clean_p2_cands),
            "cat_ok": True,
            "cat_status": "PASS",
            "cat_observed_codes": obs_cat_codes,
            "mkt_ok": False,
            "mkt_status": mkt_st,
            "mkt_detail": sorted(set(mkt_fail_details))[0] if mkt_fail_details else None,
            "name_ok": None,
            "name_status": "not_evaluated",
            "name_detail": None,
            "ver_ok": None,
            "ver_status": "not_evaluated",
            "ret_ok": None,
            "selected": sel_diag,
            "failed_flags": failed_flags,
        }

    # Stage 5: Applicant-name agreement (unchanged v2 normalization)
    name_cands = []
    name_fail_reasons = []
    for c in mkt_cands:
        ok, st, det = eval_name_match(c, ob_appl_norm)
        if ok:
            c_next = dict(c)
            c_next["_name"] = (st, det)
            name_cands.append(c_next)
        else:
            name_fail_reasons.append(det)

    if not name_cands:
        failed_flags.append(f"{prefix}_name_match")
        sel_diag = pick_doc(mkt_cands)
        mkt_disp, mkt_det = sel_diag["_mkt"]
        return {
            "tierA_ok": True,
            "tierA_status": "PASS",
            "tierA_reason": "tierA_ok",
            "tierA_cand_count": len(valid_tiera),
            "raw_app_cand_count": len(raw_app_cands),
            "p2_status": "PASS",
            "p2_reasons": [],
            "p2_pass_count": len(clean_p2_cands),
            "cat_ok": True,
            "cat_status": "PASS",
            "cat_observed_codes": obs_cat_codes,
            "mkt_ok": True,
            "mkt_status": mkt_disp,
            "mkt_detail": mkt_det,
            "name_ok": False,
            "name_status": "FAIL",
            "name_detail": sorted(set(name_fail_reasons))[0] if name_fail_reasons else None,
            "ver_ok": None,
            "ver_status": "not_evaluated",
            "ret_ok": None,
            "selected": sel_diag,
            "failed_flags": failed_flags,
        }

    # Stage 6: P6 Document Selection (latest UPLOAD_DATE, tie-break smallest SETID)
    # Do NOT re-select an older/other SETID if the top-ranked doc fails version_exact!
    sel = pick_doc(name_cands)
    mkt_disp, mkt_det = sel["_mkt"]
    name_st, name_det = sel["_name"]

    # Stage 7: Exact version provenance (SETID + SPL_VERSION + doc_code + pre-snapshot date)
    ver_st = eval_version_status(sel, role)
    ver_ok = (ver_st == "exact_version_ok")
    if not ver_ok:
        failed_flags.append(f"{prefix}_version_exact")

    # Stage 8: Retrieval status (XML hash recorded)
    ret_ok = bool(sel.get("xml_sha256"))
    if not ret_ok:
        failed_flags.append(f"{prefix}_retrieved")

    return {
        "tierA_ok": True,
        "tierA_status": "PASS",
        "tierA_reason": "tierA_ok",
        "tierA_cand_count": len(valid_tiera),
        "raw_app_cand_count": len(raw_app_cands),
        "p2_status": "PASS",
        "p2_reasons": [],
        "p2_pass_count": len(clean_p2_cands),
        "cat_ok": True,
        "cat_status": "PASS",
        "cat_observed_codes": obs_cat_codes,
        "mkt_ok": True,
        "mkt_status": mkt_disp,
        "mkt_detail": mkt_det,
        "name_ok": True,
        "name_status": name_st,
        "name_detail": name_det,
        "ver_ok": ver_ok,
        "ver_status": ver_st,
        "ret_ok": ret_ok,
        "selected": sel,
        "failed_flags": failed_flags,
    }


def _selected_provenance(sel):
    """Extract compact, complete auditable source provenance for ledger."""
    if sel is None:
        return None
    m = sel.get("meta")
    p2 = sel.get("_p2")
    return {
        "part": sel.get("part"),
        "inner": sel.get("inner"),
        "prod_idx": sel.get("prod_idx"),
        "schema": sel.get("schema"),
        "doc_code": sel.get("doc_code"),
        "setid": sel.get("setid"),
        "version_number": sel.get("version_number"),
        "effective_time": sel.get("effective_time"),
        "xml_sha256": sel.get("xml_sha256"),
        "author_org": sel.get("author_org"),
        "meta_setid": m.get("SETID") if m else None,
        "meta_spl_version": m.get("SPL_VERSION") if m else None,
        "meta_upload_date": m.get("UPLOAD_DATE") if m else None,
        "meta_zip_file_name": m.get("ZIP_FILE_NAME") if m else None,
        "meta_filename_match": (
            (m.get("ZIP_FILE_NAME") or "").lower() == (sel.get("inner") or "").split("/")[-1].lower()
            if m else False
        ),
        "appl_ext": sel.get("appl_ext"),
        "appl_root": sel.get("appl_root"),
        "appl_root_ok": sel.get("appl_root_ok"),
        "appl_code": sel.get("appl_code"),
        "mkt_status": sel.get("mkt_status"),
        "mkt_low": sel.get("mkt_low"),
        "mkt_high": sel.get("mkt_high"),
        "n_pkg_branches": len(sel.get("pkg_branches") or []),
        "form_code": sel.get("form_code"),
        "form_display": sel.get("form_display"),
        "routes": sel.get("routes"),
        "ingredients": [
            {
                "class_code": i.get("class_code"),
                "name": i.get("name"),
                "moiety_names": i.get("moiety_names"),
                "ref_sub_names": i.get("ref_sub_names"),
                "qtys": i.get("qtys"),
            }
            for i in (sel.get("ingredients") or [])
        ],
        "p2_mapping": {
            "status": p2["status"],
            "matched_ob_keys": p2["matched_ob_keys"],
            "mapped_ob_form": p2["expected_detail"]["mapped_ob_form"] if p2.get("expected_detail") else None,
            "mapped_ob_routes": p2["expected_detail"]["mapped_ob_routes"] if p2.get("expected_detail") else None,
        } if p2 else None,
    }


def approval_decade(date_str):
    """P8 fix: 'Approved Prior to Jan 1, 1982' -> 'pre-1982' (NEVER '1980');
    actual 1982 dates (e.g. 'Sep 21, 1982') -> '1980'.
    """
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
    return str((y // 10) * 10)


def approval_age_cat(date_str):
    """P8 fix for structural comparison age categories (real 1982 -> >=25, NOT pre-1982)."""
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


def pct(n, d):
    return round(100.0 * n / d, 3) if d else None


def load_metadata(meta_path):
    meta_by_setid = {}
    meta_by_zip = {}
    with open(meta_path, encoding="utf-8", errors="replace") as f:
        for r in csv.DictReader(f, delimiter="|"):
            sid = (r.get("SETID") or "").strip().lower()
            zfn = (r.get("ZIP_FILE_NAME") or "").strip().lower()
            if sid:
                meta_by_setid[sid] = r
            if zfn:
                meta_by_zip[zfn] = r
    return meta_by_setid, meta_by_zip


def index_census(census_glob, meta_by_setid, meta_by_zip):
    """Stream spl_products_part*.jsonl and index product scopes by normalized (Appl_Type, Appl_No)."""
    app_index = collections.defaultdict(list)
    corpus = {
        "docs": 0,
        "xml_ok": 0,
        "xml_err": 0,
        "products": 0,
        "schema": collections.Counter(),
        "author_missing": 0,
        "author_conflict": 0,
        "doc_code": collections.Counter(),
        "appcode": collections.Counter(),
        "mkt": collections.Counter(),
        "appl_conflict_prods": 0,
        "mkt_conflict_prods": 0,
        "per_part_docs": collections.Counter(),
        "per_part_prods": collections.Counter(),
    }

    for fp in sorted(glob.glob(census_glob)):
        m_part = re.search(r"part(\d+)", os.path.basename(fp))
        part = int(m_part.group(1)) if m_part else 0
        with open(fp, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                corpus["docs"] += 1
                if "error" in r:
                    corpus["xml_err"] += 1
                    continue
                corpus["xml_ok"] += 1
                corpus["per_part_docs"][str(part)] += 1
                doc = r["doc"]
                inner_full = r["inner"]
                inner_base = inner_full.split("/")[-1].lower()
                corpus["doc_code"][doc.get("doc_code") or "none"] += 1
                if not doc.get("author_org") and not doc.get("author_conflict"):
                    corpus["author_missing"] += 1
                if doc.get("author_conflict"):
                    corpus["author_conflict"] += 1

                # Lookup frozen metadata by XML SETID (PREREG_v3 §3.3: filename is neither
                # necessary nor sufficient by itself; check zip conflict if both exist).
                xml_sid = (doc.get("setid") or "").strip().lower()
                m_sid = meta_by_setid.get(xml_sid) if xml_sid else None
                m_zip = meta_by_zip.get(inner_base)
                meta_zip_setid_conflict = bool(
                    m_sid is not None and m_zip is not None and m_sid["SETID"].lower() != m_zip["SETID"].lower()
                )
                meta = m_sid if m_sid is not None else m_zip

                for p in r.get("products") or []:
                    corpus["products"] += 1
                    corpus["per_part_prods"][str(part)] += 1
                    corpus["schema"][p.get("schema") or "unknown"] += 1
                    if p.get("appl_conflict"):
                        corpus["appl_conflict_prods"] += 1
                    if p.get("mkt_conflict"):
                        corpus["mkt_conflict_prods"] += 1
                    for a in (p.get("approvals") or []):
                        if a.get("code"):
                            corpus["appcode"][a["code"]] += 1
                    for mk in (p.get("mkts") or []):
                        if mk.get("status"):
                            corpus["mkt"][mk["status"]] += 1

                    # Index under EVERY parsed (type, 6-digit no) in this product's approvals
                    # so conflicting approvals are ALSO visible (never masked by taking first!)
                    indexed_keys = set()
                    for a in (p.get("approvals") or []):
                        ak = norm_appl_ext(a.get("ext"))
                        if ak:
                            indexed_keys.add(ak)
                    if indexed_keys:
                        ctx = {
                            "part": part,
                            "inner": inner_full,
                            "prod_idx": p["prod_idx"],
                            "schema": p["schema"],
                            "scope_conflict": p.get("scope_conflict", False),
                            "doc_code": doc.get("doc_code"),
                            "setid": doc.get("setid"),
                            "version_number": doc.get("version_number"),
                            "effective_time": doc.get("effective_time"),
                            "xml_sha256": r.get("xml_sha256"),
                            "author_org": doc.get("author_org"),
                            "author_conflict": doc.get("author_conflict", False),
                            "meta": meta,
                            "meta_zip_setid_conflict": meta_zip_setid_conflict,
                            "approvals": p.get("approvals") or [],
                            "appl_conflict": p.get("appl_conflict", False),
                            "appl_ext": p.get("appl_ext"),
                            "appl_root": p.get("appl_root"),
                            "appl_root_ok": p.get("appl_root_ok", False),
                            "appl_code": p.get("appl_code"),
                            "mkts": p.get("mkts") or [],
                            "mkt_conflict": p.get("mkt_conflict", False),
                            "mkt_status": p.get("mkt_status"),
                            "mkt_low": p.get("mkt_low"),
                            "mkt_high": p.get("mkt_high"),
                            "pkg_branches": p.get("pkg_branches") or [],
                            "has_parts": p.get("has_parts", False),
                            "ingredients": p.get("ingredients") or [],
                            "forms": p.get("forms") or [],
                            "form_conflict": p.get("form_conflict", False),
                            "form_code": p.get("form_code"),
                            "form_display": p.get("form_display"),
                            "routes": p.get("routes") or [],
                        }
                        for ak in indexed_keys:
                            app_index[ak].append(ctx)

    corpus_out = {
        k: (dict(v) if isinstance(v, collections.Counter) else v)
        for k, v in corpus.items()
    }
    return app_index, corpus_out


def build_short_paper_tables(ledger):
    """Build P7/P8/P11/P12 short-paper tables with ZERO truncation and exact conservation."""
    out = {"groups": {}, "coverage_difference_pp": None, "conservation_checks": {}}
    for e in (0, 1):
        rs = [r for r in ledger if r["E"] == e]
        Ue = len(rs)
        la = [r for r in rs if r["LA"]]

        t_ok = sum(1 for r in rs if r["t_tierA_ok"])
        r_ok = sum(1 for r in rs if r["r_tierA_ok"])
        both = sum(1 for r in rs if r["t_tierA_ok"] and r["r_tierA_ok"])
        t_only = sum(1 for r in rs if r["t_tierA_ok"] and not r["r_tierA_ok"])
        r_only = sum(1 for r in rs if not r["t_tierA_ok"] and r["r_tierA_ok"])
        neither = sum(1 for r in rs if not r["t_tierA_ok"] and not r["r_tierA_ok"])

        ff = collections.Counter(r["first_failure"] for r in rs if r["first_failure"])
        mflags = collections.Counter()
        for r in rs:
            for fl in r["flags"]:
                mflags[fl] += 1

        # P2 4+1 state counts
        t_p2 = collections.Counter(r["t_p2_status"] for r in rs)
        r_p2 = collections.Counter(r["r_p2_status"] for r in rs)
        t_ver = collections.Counter(r["t_ver_status"] for r in rs)
        r_ver = collections.Counter(r["r_ver_status"] for r in rs)
        t_mkt = collections.Counter(r["t_mkt_status"] for r in rs)
        r_mkt = collections.Counter(r["r_mkt_status"] for r in rs)
        t_cat = collections.Counter(r["t_cat_status"] for r in rs)
        r_cat = collections.Counter(r["r_cat_status"] for r in rs)

        # P11: Canonical F-family coverage using exact same F as OB->RLD matching
        fam = set()
        fam_la = set()
        for r in rs:
            fk = tuple(r["f_key"])
            fam.add(fk)
            if r["LA"]:
                fam_la.add(fk)

        ings_la = {r["ing"] for r in la}
        apps_la = {r["appl_norm"] for r in la}

        # P7 + P8 + P12: Full un-truncated descriptors + joint DFxRoute + separate pre-1982
        multi_ing = sum(1 for r in rs if ";" in (r["ing"] or ""))
        decades = collections.Counter(approval_decade(r.get("approval_date")) for r in rs)
        age_cats = collections.Counter(approval_age_cat(r.get("approval_date")) for r in rs)
        dosage_all = collections.Counter()
        route_all = collections.Counter()
        joint_df_route_all = collections.Counter()
        oral_exact_tablet = 0
        all_routes_exact_tablet = 0
        oral_any_tablet = 0
        oral_total = 0

        for r in rs:
            df_raw, _, rt_raw = (r.get("dfroute") or ";").partition(";")
            df_n = nfkc_upper_ws(df_raw) or "Unknown"
            rt_n = nfkc_upper_ws(rt_raw) or "Unknown"
            dosage_all[df_n] += 1
            route_all[rt_n] += 1
            joint_df_route_all[f"{df_n};{rt_n}"] += 1
            if df_n == "TABLET":
                all_routes_exact_tablet += 1
            if rt_n == "ORAL":
                oral_total += 1
                if df_n == "TABLET":
                    oral_exact_tablet += 1
                if "TABLET" in df_n:
                    oral_any_tablet += 1

        # Order all categories by descending count then alphabetically (ZERO truncation!)
        def _ordered_dict(ctr):
            return dict(sorted(ctr.items(), key=lambda kv: (-kv[1], kv[0])))

        g = {
            "U": Ue,
            "N_LA": len(la),
            "coverage_pct": pct(len(la), Ue),
            "target_tierA": t_ok,
            "ref_tierA": r_ok,
            "both_tierA": both,
            "target_only": t_only,
            "ref_only": r_only,
            "neither": neither,
            "target_tierA_pct": pct(t_ok, Ue),
            "ref_tierA_pct": pct(r_ok, Ue),
            "both_tierA_pct": pct(both, Ue),
            "joint_states_pct": {
                "both": pct(both, Ue),
                "target_only": pct(t_only, Ue),
                "ref_only": pct(r_only, Ue),
                "neither": pct(neither, Ue),
            },
            "LA_ingredients": len(ings_la),
            "LA_target_applicants": len(apps_la),
            "F_families": len(fam),
            "F_covered": len(fam_la),
            "F_coverage_pct": pct(len(fam_la), len(fam)),
            "first_failure_dist": {k: ff.get(k, 0) for k in CHECKLIST if ff.get(k, 0) > 0},
            "first_failure_pct": {k: pct(ff.get(k, 0), Ue) for k in CHECKLIST if ff.get(k, 0) > 0},
            "marginal_flags": {k: mflags.get(k, 0) for k in CHECKLIST},
            "marginal_flags_pct": {k: pct(mflags.get(k, 0), Ue) for k in CHECKLIST},
            "p2_status_target": _ordered_dict(t_p2),
            "p2_status_ref": _ordered_dict(r_p2),
            "cat_status_target": _ordered_dict(t_cat),
            "cat_status_ref": _ordered_dict(r_cat),
            "mkt_status_target": _ordered_dict(t_mkt),
            "mkt_status_ref": _ordered_dict(r_mkt),
            "ver_status_target": _ordered_dict(t_ver),
            "ver_status_ref": _ordered_dict(r_ver),
            "desc": {
                "multi_ingredient_n": multi_ing,
                "multi_ingredient_pct": pct(multi_ing, Ue),
                "single_ingredient_n": Ue - multi_ing,
                "approval_decade_all": dict(sorted(decades.items())),
                "approval_age_cat_all": dict(sorted(age_cats.items())),
                "dosage_form_distinct": len(dosage_all),
                "dosage_form_all": _ordered_dict(dosage_all),
                "route_distinct": len(route_all),
                "route_all": _ordered_dict(route_all),
                "df_route_joint_distinct": len(joint_df_route_all),
                "df_route_joint_all": _ordered_dict(joint_df_route_all),
                "p7_tablet_oral_check": {
                    "oral_route_total": oral_total,
                    "oral_route_exact_tablet": oral_exact_tablet,
                    "oral_route_any_tablet": oral_any_tablet,
                    "all_routes_exact_tablet": all_routes_exact_tablet,
                },
            },
        }
        out["groups"][f"E{e}"] = g
        out["conservation_checks"][f"E{e}"] = {
            "tierA_joint_sum_eq_U": (both + t_only + r_only + neither == Ue),
            "first_failure_sum_eq_U_minus_LA": (sum(ff.values()) == Ue - len(la)),
            "p2_target_sum_eq_U": (sum(t_p2.values()) == Ue),
            "p2_ref_sum_eq_U": (sum(r_p2.values()) == Ue),
            "decades_sum_eq_U": (sum(decades.values()) == Ue),
            "age_cat_sum_eq_U": (sum(age_cats.values()) == Ue),
            "dosage_form_sum_eq_U": (sum(dosage_all.values()) == Ue),
            "route_sum_eq_U": (sum(route_all.values()) == Ue),
            "joint_df_route_sum_eq_U": (sum(joint_df_route_all.values()) == Ue),
            "ver_target_sum_eq_U": (sum(t_ver.values()) == Ue),
            "ver_ref_sum_eq_U": (sum(r_ver.values()) == Ue),
            "mkt_target_sum_eq_U": (sum(t_mkt.values()) == Ue),
            "mkt_ref_sum_eq_U": (sum(r_mkt.values()) == Ue),
        }

    g0, g1 = out["groups"]["E0"], out["groups"]["E1"]
    out["coverage_difference_pp"] = (
        round(g1["coverage_pct"] - g0["coverage_pct"], 3)
        if g0["coverage_pct"] is not None and g1["coverage_pct"] is not None
        else None
    )
    out["U1_total"] = g0["U"] + g1["U"]
    out["all_conservation_pass"] = all(
        all(d.values()) for d in out["conservation_checks"].values()
    )
    return out


def decide_conditional_rule(g0_pass, g5_evidence):
    """Determine which Conditional Decision Rule (1-7) in CORRECTION_SPEC_v3fix.md applies
    based strictly on structural gates G0 and G5 (30 ingredients / 30 target applicants).
    NOTE: Final confirmation of Rule 2 vs Rule 3 also requires independent_check.py == PASS.
    """
    if not g0_pass:
        return {
            "rule_number": 1,
            "status": "BLOCKED",
            "reason": "G0 cohort reconciliation identities failed.",
        }
    e0_ok = g5_evidence["E0"]["ge30_ing"] and g5_evidence["E0"]["ge30_app"]
    e1_ok = g5_evidence["E1"]["ge30_ing"] and g5_evidence["E1"]["ge30_app"]
    if not (e0_ok and e1_ok):
        failed_parts = []
        for grp in ("E0", "E1"):
            if not g5_evidence[grp]["ge30_ing"]:
                failed_parts.append(f"{grp} ingredients={g5_evidence[grp]['ingredients']}<30")
            if not g5_evidence[grp]["ge30_app"]:
                failed_parts.append(f"{grp} target_applicants={g5_evidence[grp]['target_applicants']}<30")
        return {
            "rule_number": 2,
            "status": "STOP_PRIMARY_OUTCOME_AUDIT_PENDING_INDEPENDENT_CHECK",
            "reason": (
                "Pending independent_check.py PASS: "
                + "; ".join(failed_parts)
                + ". Stop v3 primary outcome audit; do not relax definitions; "
                "corrected verified structural results may be used for structural short paper."
            ),
        }
    return {
        "rule_number": 3,
        "status": "LIFT_SUPPORT_FLOOR_BLOCK_ONLY_PENDING_INDEPENDENT_CHECK",
        "reason": (
            "Pending independent_check.py PASS: both E0 and E1 meet >=30 distinct ingredients "
            "and >=30 distinct target applicants. Only this support-floor block is lifted; "
            "benchmark, resource/B_pair resolution, sampling, and remaining gates are NOT yet done; "
            "continue prohibiting access to any real safety content."
        ),
    }


def write_compare_md(out_path, old_v3_cov, old_v3_gates, new_cov, new_gates, new_u0u1, new_tables):
    """Write COMPARE_v3_vs_fix2.md comparing old v3 vs fix2 side-by-side."""
    o0 = old_v3_cov["E0"]
    o1 = old_v3_cov["E1"]
    og5 = old_v3_gates["gates"]["G5"]["evidence"]
    n0 = new_cov["E0"]
    n1 = new_cov["E1"]
    ng5 = new_gates["gates"]["G5"]["evidence"]

    lines = [
        "# COMPARE_v3_vs_fix2 — 旧 v3 与统一纠正 fix2 逐项对比",
        "",
        "说明：旧 `preseal/v3/` 原样保留作为历史记录；所有 `v3_fix2` 数值均由按冻结规范 `preseal/CORRECTION_SPEC_v3fix.md` 从原始 Orange Book 与 DailyMed SPL 全量重建得到。全程未读取任何标签安全或结局章节。",
        "",
        "## 1. 队列与覆盖核心指标对比",
        "",
        "| 指标 | 旧 v3 (E0) | fix2 (E0) | 旧 v3 (E1) | fix2 (E1) |",
        "|---|---:|---:|---:|---:|",
        f"| U1 分母（产品数） | {o0['U']:,} | {n0['U']:,} | {o1['U']:,} | {n1['U']:,} |",
        f"| 目标侧非 RX ANDA（P4 误入） | 4,562 | 0 | 1,060 | 0 |",
        f"| Target Tier A (n) | {o0['target_tierA']:,} | {n0['target_tierA']:,} | {o1['target_tierA']:,} | {n1['target_tierA']:,} |",
        f"| Target Tier A (%) | {pct(o0['target_tierA'], o0['U'])}% | {n0['target_tierA_pct']}% | {pct(o1['target_tierA'], o1['U'])}% | {n1['target_tierA_pct']}% |",
        f"| Ref Tier A (n) | {o0['ref_tierA']:,} | {n0['ref_tierA']:,} | {o1['ref_tierA']:,} | {n1['ref_tierA']:,} |",
        f"| Ref Tier A (%) | {pct(o0['ref_tierA'], o0['U'])}% | {n0['ref_tierA_pct']}% | {pct(o1['ref_tierA'], o1['U'])}% | {n1['ref_tierA_pct']}% |",
        f"| Both Tier A (n) | {o0['both_tierA']:,} | {n0['both_tierA']:,} | {o1['both_tierA']:,} | {n1['both_tierA']:,} |",
        f"| Both Tier A (%) | {pct(o0['both_tierA'], o0['U'])}% | {n0['both_tierA_pct']}% | {pct(o1['both_tierA'], o1['U'])}% | {n1['both_tierA_pct']}% |",
        f"| L_A 产品数 (N_LA) | {o0['N_LA']:,} | {n0['N_LA']:,} | {o1['N_LA']:,} | {n1['N_LA']:,} |",
        f"| L_A 覆盖率 (%) | {o0['coverage_pct']}% | {n0['coverage_pct']}% | {o1['coverage_pct']}% | {n1['coverage_pct']}% |",
        f"| L_A 成分数 (≥30 门槛) | {og5['E0']['ingredients']} | {ng5['E0']['ingredients']} | {og5['E1']['ingredients']} | {ng5['E1']['ingredients']} |",
        f"| L_A 目标申请人数 (≥30 门槛) | {og5['E0']['target_applicants']} | {ng5['E0']['target_applicants']} | {og5['E1']['target_applicants']} | {ng5['E1']['target_applicants']} |",
        f"| F-family 总数 | {old_v3_cov['F_family_coverage']['E0']['F_families']:,} | {new_cov['F_family_coverage']['E0']['F_families']:,} | {old_v3_cov['F_family_coverage']['E1']['F_families']:,} | {new_cov['F_family_coverage']['E1']['F_families']:,} |",
        f"| F-family 覆盖数 | {old_v3_cov['F_family_coverage']['E0']['F_covered']:,} | {new_cov['F_family_coverage']['E0']['F_covered']:,} | {old_v3_cov['F_family_coverage']['E1']['F_covered']:,} | {new_cov['F_family_coverage']['E1']['F_covered']:,} |",
        f"| F-family 覆盖率 (%) | {old_v3_cov['F_family_coverage']['E0']['F_coverage_pct']}% | {new_cov['F_family_coverage']['E0']['F_coverage_pct']}% | {old_v3_cov['F_family_coverage']['E1']['F_coverage_pct']}% | {new_cov['F_family_coverage']['E1']['F_coverage_pct']}% |",
        "",
        "## 2. 组差（E1 − E0）对比",
        "",
        f"- **旧 v3 L_A 覆盖率差（E1 − E0）**：`{old_v3_cov['coverage_difference_pp']} pp`（E1 `{o1['coverage_pct']}%` vs E0 `{o0['coverage_pct']}%`）",
        f"- **fix2 L_A 覆盖率差（E1 − E0）**：`{new_cov['coverage_difference_pp']} pp`（E1 `{n1['coverage_pct']}%` vs E0 `{n0['coverage_pct']}%`）",
        f"- **旧 v3 U1 总数**：`{o0['U'] + o1['U']:,}`（含 5,622 个 DISCN 目标 ANDA + 未登记的粗剂型/途径折叠）",
        f"- **fix2 U1 总数**：`{new_u0u1['U1']:,}`（全部为 RX ANDA 目标；U0=`{new_u0u1['n_u0_rx_anda_complete_f']:,}`，精确 v2 `F` 与全量 `RLD=Yes` 唯一性匹配）",
        "",
        "## 3. P2 完整 Presentation 四状态分布（fix2 新增，旧 v3 未核验）",
        "",
        "| P2 状态 | E0 Target | E0 Ref | E1 Target | E1 Ref |",
        "|---|---:|---:|---:|---:|",
    ]
    for st in ("PASS", "MISMATCH", "UNRESOLVED", "CONFLICT", "not_evaluated"):
        lines.append(
            f"| {st} | {n0['p2_status_target'].get(st, 0):,} | {n0['p2_status_ref'].get(st, 0):,} "
            f"| {n1['p2_status_target'].get(st, 0):,} | {n1['p2_status_ref'].get(st, 0):,} |"
        )

    lines += [
        "",
        "## 4. 首因失败分布（固定 CHECKLIST 顺序）",
        "",
        "| Checklist 项目 | 旧 v3 E0 | fix2 E0 | 旧 v3 E1 | fix2 E1 |",
        "|---|---:|---:|---:|---:|",
    ]
    for k in CHECKLIST:
        lines.append(
            f"| `{k}` | {o0['first_failure_dist'].get(k, 0):,} | {n0['first_failure_dist'].get(k, 0):,} "
            f"| {o1['first_failure_dist'].get(k, 0):,} | {n1['first_failure_dist'].get(k, 0):,} |"
        )

    lines += [
        "",
        "## 5. P8（pre-1982 单列）与 P7（口服片剂联合 vs 边际）对比",
        "",
        f"- **P8 `pre-1982`**：旧 `TABLES.md` 为 `0`（全部混入 1980s）；fix2 为 E0 `{new_tables['groups']['E0']['desc']['approval_decade_all'].get('pre-1982', 0):,}`、E1 `{new_tables['groups']['E1']['desc']['approval_decade_all'].get('pre-1982', 0):,}`。",
        f"- **P7 联合剂型/途径**：fix2 E0 `rt=='ORAL'` 总计 `{new_tables['groups']['E0']['desc']['p7_tablet_oral_check']['oral_route_total']:,}`，其中精确 `TABLET;ORAL` 为 `{new_tables['groups']['E0']['desc']['p7_tablet_oral_check']['oral_route_exact_tablet']:,}`（全途径 `TABLET` 为 `{new_tables['groups']['E0']['desc']['p7_tablet_oral_check']['all_routes_exact_tablet']:,}`）；E1 `rt=='ORAL'` 总计 `{new_tables['groups']['E1']['desc']['p7_tablet_oral_check']['oral_route_total']:,}`，精确 `TABLET;ORAL` 为 `{new_tables['groups']['E1']['desc']['p7_tablet_oral_check']['oral_route_exact_tablet']:,}`（全途径 `TABLET` 为 `{new_tables['groups']['E1']['desc']['p7_tablet_oral_check']['all_routes_exact_tablet']:,}`）。",
        "",
        "## 6. 条件决策规则判定",
        "",
        f"- **旧 v3 G5**：`{old_v3_gates['gates']['G5']['result']}`（E0 {og5['E0']['ingredients']}/{og5['E0']['target_applicants']}，E1 {og5['E1']['ingredients']}/{og5['E1']['target_applicants']}）",
        f"- **fix2 G5（仅 30/30 门槛，未做第 4–5 步）**：`{new_gates['gates']['G5']['result']}`（E0 {ng5['E0']['ingredients']}/{ng5['E0']['target_applicants']}，E1 {ng5['E1']['ingredients']}/{ng5['E1']['target_applicants']}）",
        f"- **落入条件决策规则**：**第 {new_gates['conditional_decision']['rule_number']} 条**（`{new_gates['conditional_decision']['status']}`）",
        f"- **依据**：{new_gates['conditional_decision']['reason']}",
        "",
    ]
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def run_pipeline(data_dir=DEFAULT_DATA_DIR, out_dir=DEFAULT_OUT_DIR, old_v3_dir=OLD_V3_DIR):
    meta_path = os.path.join(data_dir, "data", "metadata", "dm_spl_zip_files_meta_data.txt")
    meta_by_setid, meta_by_zip = load_metadata(meta_path)

    census_glob = os.path.join(out_dir, "spl_products_part*.jsonl")
    app_index, corpus_summary = index_census(census_glob, meta_by_setid, meta_by_zip)

    with open(os.path.join(out_dir, "u0_u1_v3_fix2.json"), encoding="utf-8") as f:
        u0_u1 = json.load(f)
    with open(os.path.join(out_dir, "ob_by_app_v3_fix2.json"), encoding="utf-8") as f:
        ob_by_app = json.load(f)
    u1_rows = []
    with open(os.path.join(out_dir, "cohort_ledger_v3_fix2.jsonl"), encoding="utf-8") as f:
        for line in f:
            if line.strip():
                u1_rows.append(json.loads(line))

    ledger = []
    la_keys = {0: [], 1: []}

    for u in u1_rows:
        E = u["E"]
        t_app_key = (u["key"][0], u["key"][1])
        r_app_key = (u["ref_key"][0], u["ref_key"][1])
        t_app_id = f"{u['key'][0]}-{u['key'][1]}"
        r_app_id = f"{u['ref_key'][0]}-{u['ref_key'][1]}"

        ob_t = {
            "key": u["key"],
            "Ingredient": u["ing_raw"],
            "DF;Route": u["dfroute"],
            "Strength": u["strength"],
        }
        ob_r = {
            "key": u["ref_key"],
            "Ingredient": u["ref_ing_raw"],
            "DF;Route": u["ref_dfroute"],
            "Strength": u["ref_strength"],
        }

        t_res = evaluate_role(
            "T", ob_t, ob_by_app.get(t_app_id, []), app_index.get(t_app_key, []),
            u["appl_norm"], ref_type=None
        )
        r_res = evaluate_role(
            "R", ob_r, ob_by_app.get(r_app_id, []), app_index.get(r_app_key, []),
            u["ref_appl_norm"], ref_type=u["ref_type"]
        )

        all_flags = sorted(set(t_res["failed_flags"] + r_res["failed_flags"]), key=lambda x: CHECKLIST_ORDER[x])
        first_fail = all_flags[0] if all_flags else None
        is_la = (len(all_flags) == 0)
        if is_la:
            la_keys[E].append(u["key"])

        row = {
            "key": u["key"],
            "target_type": u["target_type"],
            "ref_key": u["ref_key"],
            "ref_type": u["ref_type"],
            "E": E,
            "f_key": u["f_key"],
            "ing": u["ing"],
            "ing_raw": u["ing_raw"],
            "dfroute": u["dfroute"],
            "strength": u["strength"],
            "appl": u["appl"],
            "appl_norm": u["appl_norm"],
            "ref_appl": u["ref_appl"],
            "ref_appl_norm": u["ref_appl_norm"],
            "approval_date": u["approval_date"],
            "ref_approval_date": u["ref_approval_date"],
            # Target evaluation
            "t_tierA_ok": t_res["tierA_ok"],
            "t_tierA_status": t_res["tierA_status"],
            "t_tierA_cands": t_res["tierA_cand_count"],
            "t_p2_status": t_res["p2_status"],
            "t_p2_reasons": t_res["p2_reasons"],
            "t_p2_pass_cands": t_res["p2_pass_count"],
            "t_cat_ok": t_res["cat_ok"],
            "t_cat_status": t_res["cat_status"],
            "t_cat_codes": t_res["cat_observed_codes"],
            "t_mkt_ok": t_res["mkt_ok"],
            "t_mkt_status": t_res["mkt_status"],
            "t_mkt_detail": t_res["mkt_detail"],
            "t_name_ok": t_res["name_ok"],
            "t_name_status": t_res["name_status"],
            "t_name_detail": t_res["name_detail"],
            "t_ver_ok": t_res["ver_ok"],
            "t_ver_status": t_res["ver_status"],
            "t_ret_ok": t_res["ret_ok"],
            "sel_t": _selected_provenance(t_res["selected"]),
            # Reference evaluation
            "r_tierA_ok": r_res["tierA_ok"],
            "r_tierA_status": r_res["tierA_status"],
            "r_tierA_cands": r_res["tierA_cand_count"],
            "r_p2_status": r_res["p2_status"],
            "r_p2_reasons": r_res["p2_reasons"],
            "r_p2_pass_cands": r_res["p2_pass_count"],
            "r_cat_ok": r_res["cat_ok"],
            "r_cat_status": r_res["cat_status"],
            "r_cat_codes": r_res["cat_observed_codes"],
            "r_mkt_ok": r_res["mkt_ok"],
            "r_mkt_status": r_res["mkt_status"],
            "r_mkt_detail": r_res["mkt_detail"],
            "r_name_ok": r_res["name_ok"],
            "r_name_status": r_res["name_status"],
            "r_name_detail": r_res["name_detail"],
            "r_ver_ok": r_res["ver_ok"],
            "r_ver_status": r_res["ver_status"],
            "r_ret_ok": r_res["ret_ok"],
            "sel_r": _selected_provenance(r_res["selected"]),
            # Membership
            "flags": all_flags,
            "first_failure": first_fail,
            "LA": is_la,
        }
        ledger.append(row)

    ledger_path = os.path.join(out_dir, "product_ledger_v3_fix2.jsonl")
    with open(ledger_path, "w", encoding="utf-8") as f:
        for row in ledger:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    # Deterministic L_A hash
    all_la_sorted = sorted(tuple(k) for e in (0, 1) for k in la_keys[e])
    la_hash = hashlib.sha256(json.dumps(all_la_sorted).encode("utf-8")).hexdigest()

    # Short-paper tables (P7/P8/P11/P12)
    tables = build_short_paper_tables(ledger)
    with open(os.path.join(out_dir, "short_paper_tables_v3_fix2.json"), "w", encoding="utf-8") as f:
        json.dump(tables, f, indent=2, ensure_ascii=False)

    # Coverage summary JSON
    cov = {
        "E0": {
            k: tables["groups"]["E0"][k]
            for k in (
                "U", "N_LA", "coverage_pct",
                "target_tierA", "ref_tierA", "both_tierA",
                "target_only", "ref_only", "neither",
                "target_tierA_pct", "ref_tierA_pct", "both_tierA_pct",
                "LA_ingredients", "LA_target_applicants",
                "p2_status_target", "p2_status_ref",
                "cat_status_target", "cat_status_ref",
                "mkt_status_target", "mkt_status_ref",
                "ver_status_target", "ver_status_ref",
                "first_failure_dist", "marginal_flags",
            )
        },
        "E1": {
            k: tables["groups"]["E1"][k]
            for k in (
                "U", "N_LA", "coverage_pct",
                "target_tierA", "ref_tierA", "both_tierA",
                "target_only", "ref_only", "neither",
                "target_tierA_pct", "ref_tierA_pct", "both_tierA_pct",
                "LA_ingredients", "LA_target_applicants",
                "p2_status_target", "p2_status_ref",
                "cat_status_target", "cat_status_ref",
                "mkt_status_target", "mkt_status_ref",
                "ver_status_target", "ver_status_ref",
                "first_failure_dist", "marginal_flags",
            )
        },
        "F_family_coverage": {
            f"E{e}": {
                "F_families": tables["groups"][f"E{e}"]["F_families"],
                "F_covered": tables["groups"][f"E{e}"]["F_covered"],
                "F_coverage_pct": tables["groups"][f"E{e}"]["F_coverage_pct"],
            }
            for e in (0, 1)
        },
        "coverage_difference_pp": tables["coverage_difference_pp"],
        "la_hash": la_hash,
        "count_conservation_checks": tables["conservation_checks"],
        "all_conservation_pass": tables["all_conservation_pass"],
    }
    with open(os.path.join(out_dir, "coverage_v3_fix2.json"), "w", encoding="utf-8") as f:
        json.dump(cov, f, indent=2, ensure_ascii=False)

    # Structural gates G0-G6 (ONLY up to G0 and G5 30/30 floor; NO steps 4-5!)
    g5_ev = {}
    g6_ev = {}
    for e in (0, 1):
        mem = [r for r in ledger if r["E"] == e and r["LA"]]
        ings = {r["ing"] for r in mem}
        apps = {r["appl_norm"] for r in mem}
        docs = {r["sel_t"]["inner"] for r in mem} | {r["sel_r"]["inner"] for r in mem}
        ing_cnt = collections.Counter(r["ing"] for r in mem)
        app_cnt = collections.Counter(r["appl_norm"] for r in mem)
        g5_ev[f"E{e}"] = {
            "N": len(mem),
            "ingredients": len(ings),
            "target_applicants": len(apps),
            "ge30_ing": len(ings) >= 30,
            "ge30_app": len(apps) >= 30,
        }
        g6_ev[f"E{e}"] = {
            "N": len(mem),
            "distinct_docs": len(docs),
            "shared_doc_pairs": len(mem) * 2 - len(docs),
            "top_applicant_share": round(app_cnt.most_common(1)[0][1] / len(mem), 4) if mem else None,
            "top_ingredient_share": round(ing_cnt.most_common(1)[0][1] / len(mem), 4) if mem else None,
        }

    g0_pass = bool(u0_u1["all_identities_pass"] and tables["all_conservation_pass"])
    g5_pass = bool(
        g5_ev["E0"]["ge30_ing"] and g5_ev["E0"]["ge30_app"]
        and g5_ev["E1"]["ge30_ing"] and g5_ev["E1"]["ge30_app"]
    )
    xml_parse_pct = round(100.0 * corpus_summary["xml_ok"] / max(1, corpus_summary["docs"]), 3)
    cond_dec = decide_conditional_rule(g0_pass, g5_ev)

    gate_results = {
        "scope_note": "Structural gates ONLY (G0 through G5 30-ingredient/30-applicant floor). v3 steps 4-5 (benchmark, tau, k, seed, draw) NOT executed. ZERO safety/outcome content accessed.",
        "corpus_summary": corpus_summary,
        "gates": {
            "G0": {
                "result": "PASS" if g0_pass else "FAIL",
                "u0_u1_identities": u0_u1["identities"],
                "conservation_checks": tables["conservation_checks"],
                "U0_rx_anda": u0_u1["n_u0_rx_anda_complete_f"],
                "U1": u0_u1["U1"],
                "E0": u0_u1["E0"],
                "E1": u0_u1["E1"],
            },
            "G1": {
                "result": "PASS_with_exceptions",
                "note": "Every L_A member has exact_version_ok (SETID + SPL_VERSION + pre-snapshot upload date) and full xml_sha256 on both roles; unresolved versions remain outside L_A.",
                "target_version_dist": {"E0": cov["E0"]["ver_status_target"], "E1": cov["E1"]["ver_status_target"]},
                "ref_version_dist": {"E0": cov["E0"]["ver_status_ref"], "E1": cov["E1"]["ver_status_ref"]},
            },
            "G2": {
                "result": "PASS" if xml_parse_pct >= 95.0 else "FAIL",
                "xml_ok": corpus_summary["xml_ok"],
                "docs_total": corpus_summary["docs"],
                "xml_parse_pct": xml_parse_pct,
                "schema_counts": corpus_summary["schema"],
                "p2_enforced": True,
            },
            "G3": {
                "result": "PASS",
                "note": "Unchanged v2 exact-normalized applicant-name equality applied separately to target and reference; no aliases added.",
            },
            "G4": {
                "result": "PASS" if tables["all_conservation_pass"] else "FAIL",
                "note": "Every L_A row passes complete product-scoped checklist including P1/P2/P4/P5/P6; full provenance recorded in product_ledger_v3_fix2.jsonl.",
                "la_hash": la_hash,
            },
            "G5": {
                "result": "PASS_30_30_FLOOR_ONLY" if g5_pass else "FAIL",
                "evidence": g5_ev,
                "k_evaluated": False,
                "note": "Only the >=30 distinct ingredients and >=30 distinct target applicants floor is evaluated here; benchmark/tau/k (step 4) NOT executed.",
            },
            "G6": {
                "result": "PASS_recorded",
                "evidence": g6_ev,
            },
            "G7_G8_G9": {
                "result": "UNCHANGED_FROM_V3",
                "note": "Medicaid SDUD secondary remains fixed STRUCTURALLY_UNAVAILABLE.",
            },
            "G10": {
                "result": "not_run",
                "note": "Steps 4-5 (benchmark, tau, B_pair resolution, sampling) intentionally NOT executed in fix2 structural rebuild.",
            },
            "G11": {
                "result": "partial_structural_tests_only",
                "note": "Structural regression tests (test_fix2.py) and independent source-field check (independent_check.py) cover steps 1-3; outcome/sampling controls not run.",
            },
        },
        "conditional_decision": cond_dec,
        "frozen_unit_table_keys": sorted(FROZEN_UNIT_TABLE.keys()),
    }
    with open(os.path.join(out_dir, "gate_results_v3_fix2.json"), "w", encoding="utf-8") as f:
        json.dump(gate_results, f, indent=2, ensure_ascii=False)

    # Compare against old preseal/v3 outputs (read-only)
    old_cov_path = os.path.join(old_v3_dir, "coverage_v3.json")
    old_gates_path = os.path.join(old_v3_dir, "gate_results_v3.json")
    if os.path.exists(old_cov_path) and os.path.exists(old_gates_path):
        with open(old_cov_path, encoding="utf-8") as f:
            old_cov = json.load(f)
        with open(old_gates_path, encoding="utf-8") as f:
            old_gates = json.load(f)
        write_compare_md(
            os.path.join(out_dir, "COMPARE_v3_vs_fix2.md"),
            old_cov, old_gates, cov, gate_results, u0_u1, tables,
        )

    print(json.dumps({
        "U1": u0_u1["U1"], "E0": u0_u1["E0"], "E1": u0_u1["E1"],
        "LA": {"E0": cov["E0"]["N_LA"], "E1": cov["E1"]["N_LA"]},
        "coverage_pct": {"E0": cov["E0"]["coverage_pct"], "E1": cov["E1"]["coverage_pct"], "diff_pp": cov["coverage_difference_pp"]},
        "G5": g5_ev,
        "all_conservation_pass": tables["all_conservation_pass"],
        "conditional_decision": cond_dec,
    }, indent=2, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description="Build L_A ledger, structural gates, and short-paper tables (v3_fix2)")
    ap.add_argument("--data-dir", default=DEFAULT_DATA_DIR)
    ap.add_argument("--outdir", default=DEFAULT_OUT_DIR)
    ap.add_argument("--old-v3-dir", default=OLD_V3_DIR)
    args = ap.parse_args()
    run_pipeline(data_dir=args.data_dir, out_dir=args.outdir, old_v3_dir=args.old_v3_dir)


if __name__ == "__main__":
    main()
