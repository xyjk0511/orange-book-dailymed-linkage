"""SPL structural census (v3_fix2): P1/P2/P5 structural metadata extraction ONLY.

Strictly non-safety:
- Reads ONLY document header (code, setId, id, versionNumber, effectiveTime,
  author representedOrganization) and product-scoped metadata (manufacturedProduct /
  manufacturedMedicine, ALL sibling <subjectOf> approvals and marketingActs,
  package-level marketingAct branches, formCode, routeCode, active ingredients
  in XML order with classCode/moiety/definingSubstance/quantity, has_parts, NDCs).
- NEVER reads <section>, <text>, <title> (clinical), or any LOINC safety-section
  codes (Boxed Warning, Warnings and Precautions, Adverse Reactions, Contraindications).
- Order-invariant across sibling <subjectOf> nodes, <routeCode> nodes, <formCode>
  nodes, and package branches via deterministic canonical sorting; preserves XML
  order of active ingredients for ordered combo pairing (P2).
"""
import argparse
import hashlib
import io
import json
import os
import sys
import time
import zipfile
from multiprocessing import Pool
import xml.etree.ElementTree as ET

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

H = "{urn:hl7-org:v3}"
XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"
NDC_CS = "2.16.840.1.113883.6.69"
APPL_ROOT = "2.16.840.1.113883.3.150"

DEFAULT_DATA_DIR = os.environ.get("P34_DATA_ROOT", "<DATA_ROOT>")
DEFAULT_OUT_DIR = os.environ.get("P34_WORK", os.path.dirname(os.path.abspath(__file__)))


def _set_low_priority():
    try:
        if os.name == "nt":
            import ctypes
            BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
            h = ctypes.windll.kernel32.GetCurrentProcess()
            ctypes.windll.kernel32.SetPriorityClass(h, BELOW_NORMAL_PRIORITY_CLASS)
        else:
            os.nice(10)
    except Exception:
        pass


def _txt(el):
    if el is None:
        return None
    s = "".join(el.itertext()).strip()
    return s if s else None


def _parse_qty_element(q):
    """Extract numerator and denominator raw structural attributes from a <quantity>."""
    if q is None:
        return None

    def _vu(e):
        if e is None:
            return None
        out = {
            "v": e.get("value"),
            "u": e.get("unit"),
            "nf": e.get("nullFlavor"),
            "xsi_type": e.get(XSI_TYPE),
        }
        trs = []
        for tr in e.findall(H + "translation"):
            trs.append({
                "code": tr.get("code"),
                "cs": tr.get("codeSystem"),
                "td": tr.get("displayName"),
            })
        if trs:
            trs.sort(key=lambda x: (x["code"] or "", x["cs"] or "", x["td"] or ""))
            out["translations"] = trs
            out["td"] = trs[0]["td"]
            out["tc"] = trs[0]["code"]
        return out

    nums = q.findall(H + "numerator")
    dens = q.findall(H + "denominator")
    return {
        "num": _vu(nums[0]) if len(nums) == 1 else None,
        "den": _vu(dens[0]) if len(dens) == 1 else None,
        "num_count": len(nums),
        "den_count": len(dens),
    }


def _extract_mkt(mk):
    sc = mk.find(H + "statusCode")
    et = mk.find(H + "effectiveTime")
    lo = et.find(H + "low") if et is not None else None
    hi = et.find(H + "high") if et is not None else None
    return {
        "status": sc.get("code") if sc is not None else None,
        "low": lo.get("value") if lo is not None else None,
        "high": hi.get("value") if hi is not None else None,
    }


def _dedup_sort_dicts(items, key_fn):
    seen = {}
    for it in items:
        k = key_fn(it)
        if k not in seen:
            seen[k] = it
    return [seen[k] for k in sorted(seen.keys())]


def parse_doc(xml_bytes):
    """Parse structural document and product metadata only. No clinical/safety sections."""
    root = ET.fromstring(xml_bytes)

    code_el = root.find(H + "code")
    sid_el = root.find(H + "setId")
    id_el = root.find(H + "id")
    vn_el = root.find(H + "versionNumber")
    et_el = root.find(H + "effectiveTime")

    # Document-level author -> representedOrganization/name (check all authors for conflict)
    author_orgs = []
    author_assignedorg_present = False
    for a in root.findall(H + "author"):
        ae = a.find(H + "assignedEntity")
        if ae is None:
            continue
        if ae.find(H + "assignedOrganization") is not None:
            author_assignedorg_present = True
        for ro in ae.findall(H + "representedOrganization"):
            for nm in ro.findall(H + "name"):
                t = _txt(nm)
                if t is not None and t not in author_orgs:
                    author_orgs.append(t)
    author_orgs_sorted = sorted(author_orgs)

    doc_rec = {
        "doc_code": code_el.get("code") if code_el is not None else None,
        "setid": sid_el.get("root") if sid_el is not None else None,
        "doc_id": id_el.get("root") if id_el is not None else None,
        "version_number": vn_el.get("value") if vn_el is not None else None,
        "effective_time": et_el.get("value") if et_el is not None else None,
        "author_orgs": author_orgs_sorted,
        "author_org": author_orgs_sorted[0] if len(author_orgs_sorted) == 1 else None,
        "author_conflict": len(author_orgs_sorted) > 1,
        "author_assignedorg_present": author_assignedorg_present,
    }

    prods = []
    for outer in root.iter(H + "manufacturedProduct"):
        inner = outer.find(H + "manufacturedProduct")
        mm = outer.find(H + "manufacturedMedicine")
        if inner is not None and mm is not None:
            # Mixed modern + legacy inside same outer scope -> flag conflict
            rec = {
                "prod_idx": len(prods),
                "schema": "mixed_conflict",
                "scope_conflict": True,
                "approvals": [],
                "appl_conflict": False,
                "mkts": [],
                "mkt_conflict": False,
                "pkg_branches": [],
                "has_parts": False,
                "ingredients": [],
                "forms": [],
                "form_conflict": False,
                "routes": [],
                "ndcs": [],
            }
            prods.append(rec)
            continue
        elif inner is not None:
            schema = "modern"
            M = inner
        elif mm is not None:
            schema = "legacy"
            M = mm
        else:
            continue

        # P1: Iterate ALL sibling <subjectOf> children of outer (never stop at first)
        apprs_raw = []
        mkts_raw = []
        for so in outer.findall(H + "subjectOf"):
            for appr in so.findall(H + "approval"):
                ide = appr.find(H + "id")
                ce = appr.find(H + "code")
                root_val = ide.get("root") if ide is not None else None
                apprs_raw.append({
                    "ext": ide.get("extension") if ide is not None else None,
                    "root": root_val,
                    "root_ok": (root_val == APPL_ROOT),
                    "code": ce.get("code") if ce is not None else None,
                })
            for mk in so.findall(H + "marketingAct"):
                mkts_raw.append(_extract_mkt(mk))

        apprs = _dedup_sort_dicts(
            apprs_raw,
            lambda x: (x["ext"] or "", x["root"] or "", x["code"] or ""),
        )
        mkts = _dedup_sort_dicts(
            mkts_raw,
            lambda x: (x["status"] or "", x["low"] or "", x["high"] or ""),
        )

        # Package-level marketingAct grouped by direct <asContent> branch under M
        # so an ended package branch does NOT automatically invalidate an active sibling package.
        pkg_branches = []
        for top_ac in M.findall(H + "asContent"):
            branch_mkts_raw = []
            for ac in top_ac.iter(H + "asContent"):
                for pso in ac.findall(H + "subjectOf"):
                    for pmk in pso.findall(H + "marketingAct"):
                        branch_mkts_raw.append(_extract_mkt(pmk))
            if branch_mkts_raw:
                branch_mkts = _dedup_sort_dicts(
                    branch_mkts_raw,
                    lambda x: (x["status"] or "", x["low"] or "", x["high"] or ""),
                )
                pkg_branches.append(branch_mkts)
        pkg_branches.sort(
            key=lambda br: tuple((m["status"] or "", m["low"] or "", m["high"] or "") for m in br)
        )

        # Product-level code (NDC) and name
        pcode_el = M.find(H + "code")
        prod_code = pcode_el.get("code") if pcode_el is not None else None
        prod_code_cs = pcode_el.get("codeSystem") if pcode_el is not None else None
        prod_name = _txt(M.find(H + "name"))

        # Kit / part detection
        has_parts = bool(M.findall(H + "part"))

        # Active ingredients in exact XML document order (NEVER reordered!)
        ings = []
        if schema == "modern":
            for ing in M.findall(H + "ingredient"):
                cc = ing.get("classCode")
                if cc in ("IACT", "CNTM"):
                    continue
                sub = ing.find(H + "ingredientSubstance")
                nm = _txt(sub.find(H + "name")) if sub is not None else None
                ce = sub.find(H + "code") if sub is not None else None
                moieties = []
                ref_subs = []
                if sub is not None:
                    for am in sub.findall(H + "activeMoiety/" + H + "activeMoiety/" + H + "name"):
                        t = _txt(am)
                        if t is not None and t not in moieties:
                            moieties.append(t)
                    for rs in sub.findall(H + "asEquivalentSubstance/" + H + "definingSubstance/" + H + "name"):
                        t = _txt(rs)
                        if t is not None and t not in ref_subs:
                            ref_subs.append(t)
                qtys = [_parse_qty_element(q) for q in ing.findall(H + "quantity")]
                ings.append({
                    "class_code": cc,
                    "name": nm,
                    "code": ce.get("code") if ce is not None else None,
                    "moiety_names": sorted(moieties),
                    "ref_sub_names": sorted(ref_subs),
                    "qtys": qtys,
                })
        else:
            for ing in M.findall(H + "activeIngredient"):
                sub = ing.find(H + "activeIngredientSubstance")
                nm = _txt(sub.find(H + "name")) if sub is not None else None
                ce = sub.find(H + "code") if sub is not None else None
                moieties = []
                if sub is not None:
                    for am in sub.findall(H + "activeMoiety/" + H + "activeMoiety/" + H + "name"):
                        t = _txt(am)
                        if t is not None and t not in moieties:
                            moieties.append(t)
                qtys = [_parse_qty_element(q) for q in ing.findall(H + "quantity")]
                ings.append({
                    "class_code": "LEGACY_ACT",
                    "name": nm,
                    "code": ce.get("code") if ce is not None else None,
                    "moiety_names": sorted(moieties),
                    "ref_sub_names": [],
                    "qtys": qtys,
                })

        # Forms (all formCode children of M, deduplicated & sorted)
        forms_raw = []
        for fc in M.findall(H + "formCode"):
            forms_raw.append({
                "code": fc.get("code"),
                "cs": fc.get("codeSystem"),
                "display": fc.get("displayName"),
            })
        forms = _dedup_sort_dicts(
            forms_raw,
            lambda x: (x["code"] or "", x["cs"] or "", x["display"] or ""),
        )

        # Routes (all outer/consumedIn/substanceAdministration/routeCode, deduped & sorted)
        routes_raw = []
        for ci in outer.findall(H + "consumedIn"):
            for sa in ci.findall(H + "substanceAdministration"):
                for rc in sa.findall(H + "routeCode"):
                    routes_raw.append({
                        "code": rc.get("code"),
                        "cs": rc.get("codeSystem"),
                        "display": rc.get("displayName"),
                    })
        routes = _dedup_sort_dicts(
            routes_raw,
            lambda x: (x["code"] or "", x["cs"] or "", x["display"] or ""),
        )

        # Package NDCs under M
        ndcs = set()
        for cont in M.iter():
            if cont.tag in (H + "containerPackagedProduct", H + "containerPackagedMedicine"):
                ce = cont.find(H + "code")
                if ce is not None and ce.get("codeSystem") == NDC_CS and ce.get("code"):
                    ndcs.add(ce.get("code"))

        rec = {
            "prod_idx": len(prods),
            "schema": schema,
            "scope_conflict": False,
            "prod_code": prod_code,
            "prod_code_cs": prod_code_cs,
            "prod_name": prod_name,
            "approvals": apprs,
            "appl_conflict": len(apprs) > 1,
            "appl_ext": apprs[0]["ext"] if len(apprs) == 1 else None,
            "appl_root": apprs[0]["root"] if len(apprs) == 1 else None,
            "appl_root_ok": apprs[0]["root_ok"] if len(apprs) == 1 else False,
            "appl_code": apprs[0]["code"] if len(apprs) == 1 else None,
            "mkts": mkts,
            "mkt_conflict": len(mkts) > 1,
            "mkt_status": mkts[0]["status"] if len(mkts) == 1 else None,
            "mkt_low": mkts[0]["low"] if len(mkts) == 1 else None,
            "mkt_high": mkts[0]["high"] if len(mkts) == 1 else None,
            "pkg_branches": pkg_branches,
            "has_parts": has_parts,
            "ingredients": ings,
            "forms": forms,
            "form_conflict": len(forms) > 1,
            "form_code": forms[0]["code"] if len(forms) == 1 else None,
            "form_display": forms[0]["display"] if len(forms) == 1 else None,
            "routes": routes,
            "ndcs": sorted(ndcs),
        }
        prods.append(rec)

    return doc_rec, prods


def process_inner(args):
    if len(args) == 4:
        return {"part": args[0], "inner": args[1], "error": "zipread:" + args[3]}
    part, inner_name, blob = args
    out = {"part": part, "inner": inner_name}
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as iz:
            xn = [x for x in iz.namelist() if x.lower().endswith(".xml")]
            if not xn:
                out["error"] = "no_xml"
                return out
            xml_bytes = iz.read(xn[0])
        out["xml_name"] = xn[0]
        out["xml_sha256"] = hashlib.sha256(xml_bytes).hexdigest()
        doc_rec, prods = parse_doc(xml_bytes)
        out["doc"] = doc_rec
        out["products"] = prods
    except Exception as e:
        out["error"] = f"{type(e).__name__}:{str(e)[:120]}"
    return out


def run_part(part, zpath, outdir, pool):
    os.makedirs(outdir, exist_ok=True)
    with zipfile.ZipFile(zpath) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".zip")]
        outp = os.path.join(outdir, f"spl_products_part{part}.jsonl")
        n_ok = n_err = 0
        t0 = time.time()
        with open(outp, "w", encoding="utf-8") as fo:
            def gen():
                for nm in names:
                    try:
                        blob = z.read(nm)
                    except Exception as e:
                        yield (part, nm, None, str(e)[:80])
                        continue
                    yield (part, nm, blob)

            for rec in pool.imap_unordered(process_inner, gen(), chunksize=16):
                if "error" in rec:
                    n_err += 1
                else:
                    n_ok += 1
                fo.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"part{part}: ok={n_ok} err={n_err} {time.time()-t0:.1f}s -> {outp}", flush=True)
    return {"part": part, "ok": n_ok, "err": n_err, "out": outp}


def main():
    ap = argparse.ArgumentParser(description="SPL structural census (v3_fix2)")
    ap.add_argument("parts", nargs="*", type=int, help="Part numbers 1..5 (default: all)")
    ap.add_argument("--data-dir", default=DEFAULT_DATA_DIR)
    ap.add_argument("--outdir", default=DEFAULT_OUT_DIR)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--no-low-priority", action="store_true", default=False)
    args = ap.parse_args()

    if not args.no_low_priority:
        _set_low_priority()

    parts = {}
    p1 = os.path.join(args.data_dir, "data", "dm_spl_release_human_rx_part1.zip")
    if os.path.exists(p1):
        parts[1] = p1
    for p in (2, 3, 4, 5):
        fp = os.path.join(args.data_dir, "preseal", "data", f"dm_spl_release_human_rx_part{p}.zip")
        if os.path.exists(fp):
            parts[p] = fp

    only = args.parts or sorted(parts)
    init = None if args.no_low_priority else _set_low_priority
    summary = []
    with Pool(processes=args.workers, initializer=init) as pool:
        for p in only:
            if p in parts:
                summary.append(run_part(p, parts[p], args.outdir, pool))
            else:
                print(f"part{p} missing, skipped", flush=True)
    with open(os.path.join(args.outdir, "census_summary_fix2.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)


if __name__ == "__main__":
    main()
