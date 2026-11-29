"""P2 Product-Scoped Complete Presentation Verification (v3_fix2).

Implements CORRECTION_SPEC_v3fix.md P2 rules and FIX1_PRO_REPLY.md §3 verbatim:
- All approval, category, ingredient, strength, form, route evidence comes from
  the SAME SPL product scope (no cross-product splicing).
- Complete presentation must uniquely identify the Orange Book product key within
  the COMPLETE OB product set for that (Appl_Type, Appl_No) (never pre-filtering
  to the expected OB product).
- Salt identity preserved; strength compared on identical entity and strength basis;
  no molecular-weight salt/base conversion.
- Ordered ingredient-strength pairing preserved for multi-ingredient combos
  (no independent sorting, no unordered set matching).
- Exact Decimal/Fraction arithmetic only; ZERO tolerance, ZERO rounding equality,
  ZERO nearest-strength matching.
- Frozen same-dimension same-basis exact unit conversion table (constant below).
- Concentrations preserve numerator & denominator units and semantics
  (e.g., 100 mg/5 mL == 20 mg/mL under same basis; per mL != per tablet != per hr).
- Bare %, ambiguous basis, delivered dose, reconstitution, OB ** footnotes -> UNRESOLVED.
- Missing strength or strength basis -> UNRESOLVED (never imputed from OB or sibling).
- Frozen FDA NCIt -> OB dosage form and route mappings preserving dosage form and
  release characteristics (coarse categories NEVER used for identity).
- Four explicit result states: PASS / MISMATCH / UNRESOLVED / CONFLICT.
"""
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import re
import unicodedata

# =============================================================================
# FROZEN EXACT UNIT CONVERSION TABLE (same physical dimension, exact rational)
# Each entry: unit_token -> (dimension, canonical_base_unit, Fraction_to_base)
# =============================================================================
FROZEN_UNIT_TABLE = {
    # Mass (canonical base: mg)
    "kg": ("MASS", "mg", Fraction(1_000_000, 1)),
    "KG": ("MASS", "mg", Fraction(1_000_000, 1)),
    "g": ("MASS", "mg", Fraction(1_000, 1)),
    "G": ("MASS", "mg", Fraction(1_000, 1)),
    "gm": ("MASS", "mg", Fraction(1_000, 1)),
    "GM": ("MASS", "mg", Fraction(1_000, 1)),
    "mg": ("MASS", "mg", Fraction(1, 1)),
    "MG": ("MASS", "mg", Fraction(1, 1)),
    "ug": ("MASS", "mg", Fraction(1, 1_000)),
    "UG": ("MASS", "mg", Fraction(1, 1_000)),
    "mcg": ("MASS", "mg", Fraction(1, 1_000)),
    "MCG": ("MASS", "mg", Fraction(1, 1_000)),
    "\u00b5g": ("MASS", "mg", Fraction(1, 1_000)),
    "\u03bcg": ("MASS", "mg", Fraction(1, 1_000)),
    "ng": ("MASS", "mg", Fraction(1, 1_000_000)),
    "NG": ("MASS", "mg", Fraction(1, 1_000_000)),
    # Volume (canonical base: mL)
    "L": ("VOLUME", "mL", Fraction(1_000, 1)),
    "l": ("VOLUME", "mL", Fraction(1_000, 1)),
    "mL": ("VOLUME", "mL", Fraction(1, 1)),
    "ml": ("VOLUME", "mL", Fraction(1, 1)),
    "ML": ("VOLUME", "mL", Fraction(1, 1)),
    "uL": ("VOLUME", "mL", Fraction(1, 1_000)),
    "ul": ("VOLUME", "mL", Fraction(1, 1_000)),
    "UL": ("VOLUME", "mL", Fraction(1, 1_000)),
    "mcL": ("VOLUME", "mL", Fraction(1, 1_000)),
    "mcl": ("VOLUME", "mL", Fraction(1, 1_000)),
    "MCL": ("VOLUME", "mL", Fraction(1, 1_000)),
    "\u00b5L": ("VOLUME", "mL", Fraction(1, 1_000)),
    "\u03bcL": ("VOLUME", "mL", Fraction(1, 1_000)),
    # Amount of substance (canonical base: mmol; NEVER converted to mass or meq)
    "mol": ("MOLAR", "mmol", Fraction(1_000, 1)),
    "MOL": ("MOLAR", "mmol", Fraction(1_000, 1)),
    "mmol": ("MOLAR", "mmol", Fraction(1, 1)),
    "MMOL": ("MOLAR", "mmol", Fraction(1, 1)),
    "umol": ("MOLAR", "mmol", Fraction(1, 1_000)),
    "UMOL": ("MOLAR", "mmol", Fraction(1, 1_000)),
    "mcmol": ("MOLAR", "mmol", Fraction(1, 1_000)),
    "MCMOL": ("MOLAR", "mmol", Fraction(1, 1_000)),
    # Milliequivalents (canonical base: meq; NEVER converted to mmol or mg)
    "meq": ("MEQ", "meq", Fraction(1, 1)),
    "mEq": ("MEQ", "meq", Fraction(1, 1)),
    "MEQ": ("MEQ", "meq", Fraction(1, 1)),
    # International Units (canonical base: IU; NEVER equated with [USP'U] or generic UNITS)
    "[iU]": ("IU", "IU", Fraction(1, 1)),
    "IU": ("IU", "IU", Fraction(1, 1)),
    # Time (denominator only, e.g. mg/24HR == mg/d; canonical base: h)
    "h": ("TIME", "h", Fraction(1, 1)),
    "hr": ("TIME", "h", Fraction(1, 1)),
    "HR": ("TIME", "h", Fraction(1, 1)),
    "HRS": ("TIME", "h", Fraction(1, 1)),
    "d": ("TIME", "h", Fraction(24, 1)),
    "day": ("TIME", "h", Fraction(24, 1)),
    "DAY": ("TIME", "h", Fraction(24, 1)),
    "DAYS": ("TIME", "h", Fraction(24, 1)),
    "min": ("TIME", "h", Fraction(1, 60)),
    "MIN": ("TIME", "h", Fraction(1, 60)),
}

# =============================================================================
# FROZEN DISCRETE SINGLE-UNIT DOSAGE FORMS (FDA Orange Book / FDA SPL IG)
# Un-denominated OB strengths (e.g., "50MG") map to UNIT_DOSE denominator (1/1)
# ONLY when the dosage form is in this explicitly documented discrete-unit set.
# Solutions, suspensions, creams, ointments, injectables, powders, sprays,
# aerosols, syrups, elixirs, patches are EXCLUDED.
# =============================================================================
DISCRETE_UNIT_DOSAGE_FORMS = frozenset({
    "TABLET",
    "TABLET, CHEWABLE",
    "TABLET, COATED PARTICLES",
    "TABLET, DELAYED RELEASE",
    "TABLET, DISPERSIBLE",
    "TABLET, EFFERVESCENT",
    "TABLET, EXTENDED RELEASE",
    "TABLET, EXTENDED RELEASE, CHEWABLE",
    "TABLET, FOR SUSPENSION",
    "TABLET, ORALLY DISINTEGRATING",
    "TABLET, ORALLY DISINTEGRATING, DELAYED RELEASE",
    "TABLET, ORALLY DISINTEGRATING, EXTENDED RELEASE",
    "CAPSULE",
    "CAPSULE, COATED PELLETS",
    "CAPSULE, DELAYED REL PELLETS",
    "CAPSULE, DELAYED RELEASE",
    "CAPSULE, EXTENDED RELEASE",
    "CAPSULE, PELLET",
    "CAPSULE, PELLETS",
    "SUPPOSITORY",
    "TROCHE/LOZENGE",
    "GUM, CHEWING",
    "IMPLANT",
    "INSERT",
    "INSERT, EXTENDED RELEASE",
    "FILM",
    "FILM, EXTENDED RELEASE",
    "PELLET",
    "PASTILLE",
    "RING",
    "SPONGE",
    "TAMPON",
})

DISCRETE_UNIT_DEN_TRANSLATIONS = frozenset({
    "TABLET", "CAPSULE", "SUPPOSITORY", "LOZENGE", "TROCHE",
    "FILM", "GUM", "IMPLANT", "INSERT", "PELLET", "WAFER",
    "PASTILLE", "RING", "SPONGE", "TAMPON", "UNIT", "EACH",
})

# =============================================================================
# FROZEN FDA NCIt (2.16.840.1.113883.3.26.1.1) -> ORANGE BOOK DOSAGE FORM MAP
# Locally verified against FDA SPL XML formCode/@code & @displayName.
# Preserves physical dosage form AND release characteristics strictly:
# - NEVER merges immediate/extended/delayed release
# - NEVER merges chewable/ODT/effervescent/for-suspension into plain TABLET
# - NEVER merges liposomal/augmented forms into plain forms
# - Coating/liquid-fill subtypes of immediate-release TABLET/CAPSULE and
#   extended-release TABLET/CAPSULE map to their exact FDA OB parent term
#   (OB contains no "TABLET, FILM COATED" or "CAPSULE, LIQUID FILLED" terms).
# =============================================================================
NCIT_CS = "2.16.840.1.113883.3.26.1.1"

FROZEN_SPL_FORM_CODE_TO_OB = {
    # Immediate-release tablets (coating subtypes -> OB TABLET)
    "C42998": "TABLET",                                   # TABLET
    "C42931": "TABLET",                                   # TABLET, FILM COATED
    "C42897": "TABLET",                                   # TABLET, COATED
    "C42992": "TABLET",                                   # TABLET, SUGAR COATED
    # Extended-release tablets (coating subtypes -> OB TABLET, EXTENDED RELEASE)
    "C42927": "TABLET, EXTENDED RELEASE",                 # TABLET, EXTENDED RELEASE
    "C42930": "TABLET, EXTENDED RELEASE",                 # TABLET, FILM COATED, EXTENDED RELEASE
    # Delayed-release / specialized tablets (strictly distinct)
    "C42905": "TABLET, DELAYED RELEASE",                  # TABLET, DELAYED RELEASE
    "C42893": "TABLET, CHEWABLE",                         # TABLET, CHEWABLE
    "C42999": "TABLET, ORALLY DISINTEGRATING",            # TABLET, ORALLY DISINTEGRATING
    "C61006": "TABLET, ORALLY DISINTEGRATING, DELAYED RELEASE",
    # Immediate-release capsules (coating/fill subtypes -> OB CAPSULE)
    "C25158": "CAPSULE",                                  # CAPSULE
    "C42954": "CAPSULE",                                  # CAPSULE, LIQUID FILLED
    "C42936": "CAPSULE",                                  # CAPSULE, GELATIN COATED
    "C42895": "CAPSULE",                                  # CAPSULE, COATED
    # Extended/delayed-release capsules (strictly distinct)
    "C42916": "CAPSULE, EXTENDED RELEASE",                # CAPSULE, EXTENDED RELEASE
    "C42917": "CAPSULE, EXTENDED RELEASE",                # CAPSULE, COATED, EXTENDED RELEASE
    "C42902": "CAPSULE, DELAYED RELEASE",                 # CAPSULE, DELAYED RELEASE
    "C42904": "CAPSULE, DELAYED REL PELLETS",             # CAPSULE, DELAYED RELEASE PELLETS
    # Exact 1-to-1 liquids / semi-solids / aerosols / others
    "C42986": "SOLUTION",                                 # SOLUTION
    "C60992": "SOLUTION/DROPS",                           # SOLUTION/ DROPS
    "C42994": "SUSPENSION",                               # SUSPENSION
    "C60995": "SUSPENSION/DROPS",                         # SUSPENSION/ DROPS
    "C42996": "SYRUP",                                    # SYRUP
    "C42912": "ELIXIR",                                   # ELIXIR
    "C42953": "LIQUID",                                   # LIQUID
    "C42913": "EMULSION",                                 # EMULSION
    "C60891": "CONCENTRATE",                              # CONCENTRATE
    "C28944": "CREAM",                                    # CREAM
    "C42966": "OINTMENT",                                 # OINTMENT
    "C42934": "GEL",                                      # GEL
    "C29167": "LOTION",                                   # LOTION
    "C42981": "SHAMPOO",                                  # SHAMPOO
    "C42967": "PASTE",                                    # PASTE
    "C42948": "JELLY",                                    # JELLY
    "C42993": "SUPPOSITORY",                              # SUPPOSITORY
    "C42989": "SPRAY",                                    # SPRAY
    "C42962": "SPRAY, METERED",                           # SPRAY, METERED
    "C42888": "AEROSOL, FOAM",                            # AEROSOL, FOAM
    "C42960": "AEROSOL, METERED",                         # AEROSOL, METERED
    "C42933": "GAS",                                      # GAS
    "C42972": "POWDER",                                   # POWDER
    "C42968": "PATCH",                                    # PATCH
    "C42922": "INSERT, EXTENDED RELEASE",                 # INSERT, EXTENDED RELEASE
    "C42944": "INHALANT",                                 # INHALANT
    "C42950": "INJECTABLE, LIPID COMPLEX",                # INJECTION, LIPID COMPLEX
    "C42995": "INJECTABLE, SUSPENSION",                   # INJECTION, SUSPENSION
}

# Exact OB dosage forms permitted for 1-to-1 NCIt displayName identity match
# (only when formCode codeSystem == NCIT_CS and displayName == OB term verbatim)
EXACT_OB_DOSAGE_FORMS = frozenset({
    "AEROSOL", "AEROSOL, FOAM", "AEROSOL, METERED", "BAR, CHEWABLE",
    "CAPSULE", "CAPSULE, COATED PELLETS", "CAPSULE, DELAYED REL PELLETS",
    "CAPSULE, DELAYED RELEASE", "CAPSULE, EXTENDED RELEASE", "CAPSULE, PELLET",
    "CAPSULE, PELLETS", "CLOTH", "CONCENTRATE", "CREAM", "CREAM, AUGMENTED",
    "DISC", "DRESSING", "ELIXIR", "EMULSION", "ENEMA", "FIBER, EXTENDED RELEASE",
    "FILM", "FILM, EXTENDED RELEASE", "FOAM", "FOR SOLUTION", "FOR SUSPENSION",
    "FOR SUSPENSION, DELAYED RELEASE", "FOR SUSPENSION, EXTENDED RELEASE",
    "GAS", "GEL", "GEL, AUGMENTED", "GEL, METERED", "GRANULE",
    "GRANULE, DELAYED RELEASE", "GRANULE, EFFERVESCENT", "GRANULE, EXTENDED RELEASE",
    "GUM, CHEWING", "IMPLANT", "INHALANT", "INJECTABLE", "INJECTABLE, LIPID COMPLEX",
    "INJECTABLE, LIPOSOMAL", "INJECTABLE, SUSPENSION", "INSERT",
    "INSERT, EXTENDED RELEASE", "INTRAUTERINE DEVICE", "JELLY", "LIQUID",
    "LOTION", "LOTION, AUGMENTED", "OIL", "OIL/DROPS", "OINTMENT",
    "OINTMENT, AUGMENTED", "PASTE", "PASTILLE", "PATCH", "PELLET", "PELLETS",
    "POWDER", "POWDER, EXTENDED RELEASE", "POWDER, METERED", "RING", "SHAMPOO",
    "SOAP", "SOLUTION", "SOLUTION, EXTENDED RELEASE", "SOLUTION, GEL FORMING/DROPS",
    "SOLUTION, METERED", "SOLUTION/DROPS", "SPONGE", "SPRAY", "SPRAY, METERED",
    "SUPPOSITORY", "SUSPENSION", "SUSPENSION, EXTENDED RELEASE",
    "SUSPENSION, LIPOSOMAL", "SUSPENSION/DROPS", "SWAB", "SYRUP", "SYSTEM",
    "SYSTEM, EXTENDED RELEASE", "TABLET", "TABLET, CHEWABLE",
    "TABLET, COATED PARTICLES", "TABLET, DELAYED RELEASE", "TABLET, DISPERSIBLE",
    "TABLET, EFFERVESCENT", "TABLET, EXTENDED RELEASE",
    "TABLET, EXTENDED RELEASE, CHEWABLE", "TABLET, FOR SUSPENSION",
    "TABLET, ORALLY DISINTEGRATING", "TABLET, ORALLY DISINTEGRATING, DELAYED RELEASE",
    "TABLET, ORALLY DISINTEGRATING, EXTENDED RELEASE", "TAMPON", "TAPE",
    "TROCHE/LOZENGE",
})

# =============================================================================
# FROZEN FDA NCIt -> ORANGE BOOK ROUTE OF ADMINISTRATION MAP
# Locally verified against FDA SPL XML routeCode/@code & @displayName.
# =============================================================================
FROZEN_SPL_ROUTE_CODE_TO_OB = {
    "C38288": "ORAL",
    "C38276": "INTRAVENOUS",
    "C28161": "INTRAMUSCULAR",
    "C38299": "SUBCUTANEOUS",
    "C38304": "TOPICAL",
    "C38287": "OPHTHALMIC",
    "C38192": "OTIC",         # AURICULAR (OTIC)
    "C38216": "INHALATION",   # RESPIRATORY (INHALATION)
    "C38284": "NASAL",
    "C38300": "SUBLINGUAL",
    "C38313": "VAGINAL",
    "C38295": "RECTAL",
    "C38193": "BUCCAL",
    "C38305": "TRANSDERMAL",
    "C38197": "DENTAL",
    "C38267": "INTRATHECAL",
    "C38210": "EPIDURAL",
    "C38278": "INTRAVESICAL",
    "C38281": "IRRIGATION",
    "C38283": "TRANSMUCOSAL",
    "C38255": "INTRAOCULAR",
    "C38231": "INTRACAVITARY",
    "C38250": "INTRALESIONAL",
    "C38238": "INTRADERMAL",
}

EXACT_OB_SINGLE_ROUTES = frozenset({
    "ORAL", "INTRAVENOUS", "INTRAMUSCULAR", "SUBCUTANEOUS", "TOPICAL",
    "OPHTHALMIC", "OTIC", "INHALATION", "NASAL", "SUBLINGUAL", "VAGINAL",
    "RECTAL", "BUCCAL", "TRANSDERMAL", "DENTAL", "INTRATHECAL", "EPIDURAL",
    "INTRAVESICAL", "IRRIGATION", "TRANSMUCOSAL", "INTRAOCULAR", "INTRACAVITARY",
    "INTRALESIONAL", "INTRADERMAL", "INTRA-ARTERIAL", "INTRAPERITONEAL",
    "INTRAPLEURAL", "INTRATRACHEAL", "INTRAUTERINE", "INTRAVITREAL", "URETHRAL",
    "PERIARTICULAR", "INTRA-ANAL", "IMPLANTATION", "SPINAL", "INTRASYNOVIAL",
    "PERINEURAL", "INFILTRATION", "SUBMUCOSAL", "SOFT TISSUE", "PERIODONTAL",
    "ENDOTRACHEAL", "INTRACARDIAC",
})

# Non-specific / regimen OB routes that cannot be proven equal to specific NCIt routes
UNSUPPORTED_OB_ROUTES = frozenset({
    "INJECTION", "ORAL-21", "ORAL-28", "IM-IV", "N/A", "FOR RX COMPOUNDING",
})


def nfkc_upper_ws(s):
    if s is None:
        return ""
    s = unicodedata.normalize("NFKC", str(s)).strip().upper()
    return re.sub(r"\s+", " ", s)


def parse_exact_positive_fraction(val_str):
    """Parse exact positive decimal string into Fraction (no floats, no tolerance)."""
    if val_str is None:
        return None
    s = str(val_str).strip()
    if not s or not re.fullmatch(r"\d+(?:\.\d+)?|\.\d+", s):
        return None
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    if not d.is_finite() or d <= 0:
        return None
    return Fraction(d)


def _convert_unit(unit_str):
    if not unit_str:
        return None
    u = str(unit_str).strip()
    return FROZEN_UNIT_TABLE.get(u)


def map_spl_form(spl_prod):
    """Map SPL formCode list to canonical OB dosage form.

    Returns (status, mapped_ob_form_or_None, reason).
    """
    forms = spl_prod.get("forms") or []
    if len(forms) > 1 or spl_prod.get("form_conflict"):
        return ("CONFLICT", None, "spl_multiple_form_codes")
    if len(forms) == 0:
        return ("UNRESOLVED", None, "spl_form_missing")
    fc = forms[0]
    code = (fc.get("code") or "").strip()
    cs = (fc.get("cs") or "").strip()
    disp = nfkc_upper_ws(fc.get("display") or "")
    if code in FROZEN_SPL_FORM_CODE_TO_OB:
        return ("OK", FROZEN_SPL_FORM_CODE_TO_OB[code], f"ncit_code:{code}")
    if (not cs or cs == NCIT_CS) and disp in EXACT_OB_DOSAGE_FORMS:
        return ("OK", disp, f"ncit_exact_display:{disp}")
    return ("UNRESOLVED", None, f"spl_form_unmapped:{code or disp or 'empty'}")


def map_spl_routes(spl_prod):
    """Map SPL routeCode list to a set of canonical OB single route tokens.

    Returns (status, frozenset_or_None, reason).
    """
    routes = spl_prod.get("routes") or []
    if not routes:
        return ("UNRESOLVED", None, "spl_route_missing")
    mapped = set()
    unmapped = []
    for r in routes:
        code = (r.get("code") or "").strip()
        cs = (r.get("cs") or "").strip()
        disp = nfkc_upper_ws(r.get("display") or "")
        if code in FROZEN_SPL_ROUTE_CODE_TO_OB:
            mapped.add(FROZEN_SPL_ROUTE_CODE_TO_OB[code])
        elif (not cs or cs == NCIT_CS) and disp in EXACT_OB_SINGLE_ROUTES:
            mapped.add(disp)
        else:
            unmapped.append(code or disp or "empty")
    if unmapped:
        return ("UNRESOLVED", None, "spl_route_unmapped:" + ",".join(unmapped))
    return ("OK", frozenset(mapped), "ncit_routes_ok")


def parse_ob_routes(ob_route_str):
    """Parse OB Route string into exact set of canonical route tokens or UNRESOLVED."""
    rt = nfkc_upper_ws(ob_route_str)
    if not rt:
        return ("UNRESOLVED", None, "ob_route_missing")
    parts = [p.strip() for p in rt.split(",") if p.strip()]
    if not parts:
        return ("UNRESOLVED", None, "ob_route_missing")
    for p in parts:
        if p in UNSUPPORTED_OB_ROUTES:
            return ("UNRESOLVED", None, f"ob_route_unsupported:{p}")
        if p not in EXACT_OB_SINGLE_ROUTES:
            return ("UNRESOLVED", None, f"ob_route_unknown:{p}")
    return ("OK", frozenset(parts), "ob_routes_ok")


# Regex for simple numeric + unit token, e.g. "50MG", "0.5 GM", "1,000IU", "20MG/5ML"
_NUM_UNIT_RE = re.compile(
    r"^(?P<num>\d+(?:,\d{3})*(?:\.\d+)?|\.\d+)\s*(?P<unit>[A-Za-z\u00b5\u03bc\[\]']+)$"
)
_DEN_RE = re.compile(
    r"^(?:(?P<dnum>\d+(?:,\d{3})*(?:\.\d+)?|\.\d+)\s*)?(?P<dunit>[A-Za-z\u00b5\u03bc\[\]']+)$"
)


def _parse_ob_single_ratio(expr, ob_df_norm):
    """Parse one OB strength expression (without parentheticals) into:
       (basis_kind, basis_entity, num_dim, num_base, den_dim, den_base, exact_ratio_Fraction)
    or ("UNRESOLVED", reason).
    """
    s = nfkc_upper_ws(expr)
    if not s:
        return None, "ob_strength_empty"
    if "**" in s:
        return None, "ob_strength_footnote_unsupported"
    if "%" in s:
        return None, "ob_bare_percent_unsupported"
    if "," in s:
        # Reject multi-phase comma lists like "50MG,75MG,125MG" (allow numeric commas only inside digits? wait: strip digit commas only if \d,\d{3}!)
        if not re.fullmatch(r"(?:[^,]*\d,\d{3}[^,]*)+", s):
            return None, "ob_multi_phase_comma_unsupported"
    if any(kw in s for kw in ("DELIVERED", "RECONSTITUT", "N/A")):
        return None, "ob_delivered_or_reconstitution_unsupported"

    # Handle EQ prefix
    basis_kind = "SUBSTANCE"
    basis_entity = None
    body = s
    if s.startswith("EQ "):
        rest = s[3:].strip()
        # Split optional denominator after "/"
        if "/" in rest:
            left, _, right = rest.partition("/")
            if "/" in right:
                return None, "ob_multiple_slashes_unsupported"
            den_part = right.strip()
        else:
            left = rest
            den_part = None
        # left must be "<num><unit> <basis_entity>" e.g. "8MG BASE" or "100MG VALPROIC ACID"
        m = re.match(
            r"^(?P<num>\d+(?:,\d{3})*(?:\.\d+)?|\.\d+)\s*(?P<unit>[A-Za-z\u00b5\u03bc\[\]']+)\s+(?P<ent>.+)$",
            left.strip(),
        )
        if not m:
            return None, f"ob_eq_syntax_unsupported:{s}"
        num_str = m.group("num").replace(",", "")
        unit_str = m.group("unit")
        ent = m.group("ent").strip()
        if ent == "BASE":
            basis_kind = "BASE"
            basis_entity = "BASE"
        else:
            basis_kind = "EXACT_ENTITY"
            basis_entity = ent
    else:
        if "/" in body:
            left, _, right = body.partition("/")
            if "/" in right:
                return None, "ob_multiple_slashes_unsupported"
            den_part = right.strip()
        else:
            left = body
            den_part = None
        m = _NUM_UNIT_RE.fullmatch(left.strip())
        if not m:
            return None, f"ob_strength_syntax_unsupported:{s}"
        num_str = m.group("num").replace(",", "")
        unit_str = m.group("unit")

    num_frac = parse_exact_positive_fraction(num_str)
    if num_frac is None:
        return None, f"ob_invalid_number:{num_str}"
    num_u = _convert_unit(unit_str)
    if num_u is None:
        return None, f"ob_unit_unsupported:{unit_str}"
    num_dim, num_base, num_mult = num_u
    num_canonical = num_frac * num_mult

    # Denominator
    if den_part is None:
        if ob_df_norm in DISCRETE_UNIT_DOSAGE_FORMS:
            den_dim, den_base, den_canonical = "UNIT_DOSE", "UNIT_DOSE", Fraction(1, 1)
        else:
            return None, f"ob_implicit_denominator_non_discrete_form:{ob_df_norm}"
    else:
        md = _DEN_RE.fullmatch(den_part)
        if not md:
            return None, f"ob_denominator_syntax_unsupported:{den_part}"
        dnum_str = (md.group("dnum") or "1").replace(",", "")
        dunit_str = md.group("dunit")
        dnum_frac = parse_exact_positive_fraction(dnum_str)
        if dnum_frac is None:
            return None, f"ob_invalid_den_number:{dnum_str}"
        den_u = _convert_unit(dunit_str)
        if den_u is None:
            return None, f"ob_denominator_unit_unsupported:{dunit_str}"
        den_dim, den_base, den_mult = den_u
        den_canonical = dnum_frac * den_mult

    ratio = num_canonical / den_canonical
    return {
        "basis_kind": basis_kind,
        "basis_entity": basis_entity,
        "num_dim": num_dim,
        "num_base": num_base,
        "den_dim": den_dim,
        "den_base": den_base,
        "ratio": ratio,
        "raw": s,
    }, None


def parse_ob_strength_component(comp, ob_df_norm):
    """Parse one OB strength component (supporting verified parenthetical ratio like
    '100MG/5ML (20MG/ML)' ONLY when both sides parse cleanly and have identical
    basis, dimensions, and exact rational ratio).
    """
    s = nfkc_upper_ws(comp)
    if not s:
        return None, "ob_strength_empty"
    if "**" in s:
        return None, "ob_strength_footnote_unsupported"
    if "%" in s:
        return None, "ob_bare_percent_unsupported"

    m_par = re.fullmatch(r"^(?P<main>[^()]+?)\s*\((?P<paren>[^()]+)\)$", s)
    if m_par:
        p1, err1 = _parse_ob_single_ratio(m_par.group("main"), ob_df_norm)
        p2, err2 = _parse_ob_single_ratio(m_par.group("paren"), ob_df_norm)
        if err1 or err2:
            return None, f"ob_paren_unsupported:{err1 or err2}"
        # Both sides must agree on basis, dimensions, and exact rational value!
        if (
            p1["basis_kind"] != p2["basis_kind"]
            or p1["basis_entity"] != p2["basis_entity"]
            or p1["num_dim"] != p2["num_dim"]
            or p1["den_dim"] != p2["den_dim"]
            or p1["ratio"] != p2["ratio"]
        ):
            return None, "ob_paren_ratio_or_basis_mismatch"
        p1["has_paren"] = True
        p1["paren_raw"] = m_par.group("paren").strip()
        return p1, None

    return _parse_ob_single_ratio(s, ob_df_norm)


def parse_spl_quantity(ing, spl_ob_form):
    """Parse SPL ingredient's quantity list into exact rational ratio.

    Returns (status, parsed_dict_or_None, reason) where status in
    {'OK', 'UNRESOLVED', 'CONFLICT'}.
    """
    qtys = ing.get("qtys") or []
    if len(qtys) > 1:
        return ("CONFLICT", None, "spl_multiple_quantities")
    if len(qtys) == 0 or qtys[0] is None:
        return ("UNRESOLVED", None, "spl_quantity_missing")
    q = qtys[0]
    if q.get("num_count", 0) > 1 or q.get("den_count", 0) > 1:
        return ("CONFLICT", None, "spl_multiple_num_or_den")
    num = q.get("num")
    den = q.get("den")
    if num is None or den is None:
        return ("UNRESOLVED", None, "spl_num_or_den_missing")
    if num.get("nf") or den.get("nf"):
        return ("UNRESOLVED", None, "spl_quantity_null_flavor")

    num_frac = parse_exact_positive_fraction(num.get("v"))
    if num_frac is None:
        return ("UNRESOLVED", None, f"spl_invalid_num_value:{num.get('v')}")
    num_u_raw = num.get("u")
    if num_u_raw == "%":
        return ("UNRESOLVED", None, "spl_bare_percent_unsupported")
    num_u = _convert_unit(num_u_raw)
    if num_u is None:
        return ("UNRESOLVED", None, f"spl_num_unit_unsupported:{num_u_raw}")
    num_dim, num_base, num_mult = num_u
    num_canonical = num_frac * num_mult

    den_frac = parse_exact_positive_fraction(den.get("v"))
    if den_frac is None:
        return ("UNRESOLVED", None, f"spl_invalid_den_value:{den.get('v')}")
    den_u_raw = (den.get("u") or "").strip()
    den_td = nfkc_upper_ws(den.get("td") or "")

    if den_u_raw in ("1", ""):
        # Unit-dose denominator allowed ONLY for discrete dosage forms!
        if spl_ob_form in DISCRETE_UNIT_DOSAGE_FORMS:
            if den_u_raw == "1" and (not den_td or den_td in DISCRETE_UNIT_DEN_TRANSLATIONS):
                den_dim, den_base, den_canonical = "UNIT_DOSE", "UNIT_DOSE", den_frac
            elif den_u_raw == "" and den_td in DISCRETE_UNIT_DEN_TRANSLATIONS:
                den_dim, den_base, den_canonical = "UNIT_DOSE", "UNIT_DOSE", den_frac
            else:
                return ("UNRESOLVED", None, f"spl_den_translation_unsupported:{den_u_raw}/{den_td}")
        else:
            return ("UNRESOLVED", None, f"spl_unit1_den_on_non_discrete_form:{spl_ob_form}")
    else:
        den_u = _convert_unit(den_u_raw)
        if den_u is None:
            return ("UNRESOLVED", None, f"spl_den_unit_unsupported:{den_u_raw}")
        den_dim, den_base, den_canonical = den_u[0], den_u[1], den_frac * den_u[2]

    ratio = num_canonical / den_canonical
    return ("OK", {
        "num_dim": num_dim,
        "num_base": num_base,
        "den_dim": den_dim,
        "den_base": den_base,
        "ratio": ratio,
        "num_raw": num,
        "den_raw": den,
    }, "spl_qty_ok")


def _compare_one_ingredient_pair(spl_ing, ob_ing_norm, ob_str_comp, ob_df_norm, spl_ob_form, spl_schema):
    """Compare one ordered (SPL active ingredient, OB ingredient + strength) pair.

    Returns (status, reason) where status in {'PASS', 'MISMATCH', 'UNRESOLVED', 'CONFLICT'}.
    """
    # 1. Substance identity (salt preserved!)
    spl_name = nfkc_upper_ws(spl_ing.get("name") or "")
    if not spl_name:
        return ("UNRESOLVED", "spl_ingredient_name_missing")
    if spl_name != ob_ing_norm:
        return ("MISMATCH", f"ingredient_mismatch:{spl_name}!={ob_ing_norm}")

    # 2. Parse OB strength
    ob_parsed, ob_err = parse_ob_strength_component(ob_str_comp, ob_df_norm)
    if ob_err:
        return ("UNRESOLVED", ob_err)

    # 3. Parse SPL strength basis (classCode)
    cc = spl_ing.get("class_code")
    if spl_schema == "legacy" or cc == "LEGACY_ACT":
        return ("UNRESOLVED", "legacy_missing_strength_basis")
    if cc not in ("ACTIB", "ACTIM", "ACTIR"):
        return ("UNRESOLVED", f"spl_unsupported_class_code:{cc}")

    moieties = [nfkc_upper_ws(m) for m in (spl_ing.get("moiety_names") or []) if nfkc_upper_ws(m)]
    ref_subs = [nfkc_upper_ws(r) for r in (spl_ing.get("ref_sub_names") or []) if nfkc_upper_ws(r)]

    # Verify strength basis agreement (same entity, same basis; NO MW conversion)
    ob_bk = ob_parsed["basis_kind"]
    ob_be = ob_parsed["basis_entity"]
    basis_status = None
    basis_reason = None

    if ob_bk == "SUBSTANCE":
        if cc == "ACTIB":
            basis_status, basis_reason = "PASS", "basis_substance_actib"
        elif cc == "ACTIM":
            if len(moieties) > 1:
                basis_status, basis_reason = "CONFLICT", "spl_multiple_moieties"
            elif len(moieties) == 0:
                basis_status, basis_reason = "UNRESOLVED", "spl_actim_missing_moiety"
            elif moieties[0] == ob_ing_norm:
                basis_status, basis_reason = "PASS", "basis_substance_equals_moiety"
            else:
                basis_status, basis_reason = "MISMATCH", f"basis_mismatch_ob_salt_vs_spl_moiety:{ob_ing_norm}!={moieties[0]}"
        elif cc == "ACTIR":
            if len(ref_subs) > 1:
                basis_status, basis_reason = "CONFLICT", "spl_multiple_ref_subs"
            elif len(ref_subs) == 1 and ref_subs[0] == ob_ing_norm:
                basis_status, basis_reason = "PASS", "basis_substance_equals_ref_sub"
            else:
                basis_status, basis_reason = "UNRESOLVED", "basis_actir_vs_ob_substance_unverified"
    elif ob_bk == "BASE":
        if cc == "ACTIM":
            if len(moieties) > 1:
                basis_status, basis_reason = "CONFLICT", "spl_multiple_moieties"
            elif len(moieties) == 0:
                basis_status, basis_reason = "UNRESOLVED", "spl_actim_missing_moiety"
            else:
                basis_status, basis_reason = "PASS", f"basis_eq_base_actim:{moieties[0]}"
        elif cc == "ACTIB":
            # Only matches if the substance itself IS the active moiety (no salt difference)
            if len(moieties) == 1 and moieties[0] == ob_ing_norm:
                basis_status, basis_reason = "PASS", "basis_eq_base_actib_free_base"
            else:
                basis_status, basis_reason = "MISMATCH", "basis_mismatch_ob_eq_base_vs_spl_actib_salt"
        elif cc == "ACTIR":
            if len(ref_subs) > 1:
                basis_status, basis_reason = "CONFLICT", "spl_multiple_ref_subs"
            elif len(ref_subs) == 1 and len(moieties) == 1 and ref_subs[0] == moieties[0]:
                basis_status, basis_reason = "PASS", "basis_eq_base_actir_equals_moiety"
            else:
                basis_status, basis_reason = "UNRESOLVED", "basis_actir_vs_ob_eq_base_unverified"
    elif ob_bk == "EXACT_ENTITY":
        # OB wrote "EQ <qty> <EXACT_NAME>" (not BASE) -> accept ONLY exact character match
        if cc == "ACTIM" and len(moieties) == 1 and moieties[0] == ob_be:
            basis_status, basis_reason = "PASS", f"basis_exact_entity_actim:{ob_be}"
        elif cc == "ACTIR" and len(ref_subs) == 1 and ref_subs[0] == ob_be:
            basis_status, basis_reason = "PASS", f"basis_exact_entity_actir:{ob_be}"
        elif cc == "ACTIB" and spl_name == ob_be:
            basis_status, basis_reason = "PASS", f"basis_exact_entity_actib:{ob_be}"
        else:
            basis_status, basis_reason = "UNRESOLVED", f"ob_eq_non_base_unverified:{ob_be}"

    if basis_status != "PASS":
        return (basis_status, basis_reason)

    # 4. Parse SPL quantity
    q_st, spl_parsed, q_reason = parse_spl_quantity(spl_ing, spl_ob_form)
    if q_st != "OK":
        return (q_st, q_reason)

    # 5. Exact dimension + denominator + rational ratio comparison (ZERO tolerance!)
    if spl_parsed["num_dim"] != ob_parsed["num_dim"]:
        return ("MISMATCH", f"num_dim_mismatch:{spl_parsed['num_dim']}!={ob_parsed['num_dim']}")
    if spl_parsed["den_dim"] != ob_parsed["den_dim"]:
        return ("MISMATCH", f"den_dim_mismatch:{spl_parsed['den_dim']}!={ob_parsed['den_dim']}")
    if spl_parsed["ratio"] != ob_parsed["ratio"]:
        return (
            "MISMATCH",
            f"strength_ratio_mismatch:{spl_parsed['ratio']}({spl_parsed['num_base']}/{spl_parsed['den_base']})"
            f"!={ob_parsed['ratio']}({ob_parsed['num_base']}/{ob_parsed['den_base']})",
        )
    return (
        "PASS",
        f"exact_match:{spl_parsed['ratio']} {spl_parsed['num_base']}/{spl_parsed['den_base']} ({basis_reason})",
    )


def _combine_statuses(statuses):
    """Combine component statuses with strict precedence:
       CONFLICT > MISMATCH > UNRESOLVED > PASS.
    """
    if "CONFLICT" in statuses:
        return "CONFLICT"
    if "MISMATCH" in statuses:
        return "MISMATCH"
    if "UNRESOLVED" in statuses:
        return "UNRESOLVED"
    return "PASS"


def compare_spl_product_to_ob_product(spl_prod, ob_prod):
    """Compare one SPL product scope against one Orange Book product record.

    Returns dict with keys: status ('PASS'|'MISMATCH'|'UNRESOLVED'|'CONFLICT'),
    reasons (list[str]), form_status, route_status, ingredient_status,
    mapped_ob_form, mapped_ob_routes.
    """
    reasons = []

    # Scope-level hard checks
    if spl_prod.get("scope_conflict"):
        return {
            "status": "CONFLICT",
            "reasons": ["spl_scope_mixed_modern_legacy"],
            "form_status": "CONFLICT",
            "route_status": "CONFLICT",
            "ingredient_status": "CONFLICT",
            "mapped_ob_form": None,
            "mapped_ob_routes": None,
        }
    if spl_prod.get("has_parts"):
        return {
            "status": "UNRESOLVED",
            "reasons": ["spl_kit_has_parts_unsupported"],
            "form_status": "UNRESOLVED",
            "route_status": "UNRESOLVED",
            "ingredient_status": "UNRESOLVED",
            "mapped_ob_form": None,
            "mapped_ob_routes": None,
        }

    # Parse OB DF;Route
    df_raw, _, rt_raw = (ob_prod.get("DF;Route") or "").partition(";")
    ob_df_norm = nfkc_upper_ws(df_raw)

    # 1. Dosage form & release
    f_st, spl_ob_form, f_reason = map_spl_form(spl_prod)
    if f_st == "CONFLICT":
        form_status = "CONFLICT"
        reasons.append(f_reason)
    elif f_st == "UNRESOLVED":
        form_status = "UNRESOLVED"
        reasons.append(f_reason)
    else:
        if not ob_df_norm:
            form_status = "UNRESOLVED"
            reasons.append("ob_form_missing")
        elif spl_ob_form == ob_df_norm:
            form_status = "PASS"
        else:
            form_status = "MISMATCH"
            reasons.append(f"form_mismatch:{spl_ob_form}!={ob_df_norm}")

    # 2. Route
    r_spl_st, spl_routes_set, r_spl_reason = map_spl_routes(spl_prod)
    r_ob_st, ob_routes_set, r_ob_reason = parse_ob_routes(rt_raw)
    if r_spl_st != "OK":
        route_status = r_spl_st
        reasons.append(r_spl_reason)
    elif r_ob_st != "OK":
        route_status = r_ob_st
        reasons.append(r_ob_reason)
    elif spl_routes_set == ob_routes_set:
        route_status = "PASS"
    else:
        route_status = "MISMATCH"
        reasons.append(f"route_mismatch:{sorted(spl_routes_set)}!={sorted(ob_routes_set)}")

    # 3. Ordered active ingredients + strength + basis
    ob_ings = [nfkc_upper_ws(x) for x in (ob_prod.get("Ingredient") or "").split(";") if nfkc_upper_ws(x)]
    ob_strs = [x.strip() for x in (ob_prod.get("Strength") or "").split(";")]
    spl_ings = spl_prod.get("ingredients") or []
    spl_schema = spl_prod.get("schema")

    if not ob_ings or not ob_strs or len(ob_ings) != len(ob_strs):
        ing_status = "UNRESOLVED"
        reasons.append(f"ob_ing_str_count_invalid:{len(ob_ings)}vs{len(ob_strs)}")
    elif not spl_ings:
        ing_status = "UNRESOLVED"
        reasons.append("spl_active_ingredients_missing")
    elif len(spl_ings) != len(ob_ings):
        ing_status = "MISMATCH"
        reasons.append(f"ingredient_count_mismatch:{len(spl_ings)}!={len(ob_ings)}")
    else:
        pair_statuses = []
        for idx, (s_ing, o_ing, o_str) in enumerate(zip(spl_ings, ob_ings, ob_strs)):
            pst, preason = _compare_one_ingredient_pair(
                s_ing, o_ing, o_str, ob_df_norm, spl_ob_form, spl_schema
            )
            pair_statuses.append(pst)
            if pst != "PASS":
                reasons.append(f"ing[{idx}]:{preason}")
        ing_status = _combine_statuses(pair_statuses)

    overall = _combine_statuses([form_status, route_status, ing_status])
    return {
        "status": overall,
        "reasons": reasons,
        "form_status": form_status,
        "route_status": route_status,
        "ingredient_status": ing_status,
        "mapped_ob_form": spl_ob_form,
        "mapped_ob_routes": sorted(spl_routes_set) if spl_routes_set is not None else None,
    }


def verify_spl_product_against_ob_app(spl_prod, ob_expected, ob_app_products):
    """Verify an SPL product scope against the COMPLETE OB product set for that
    application (never pre-filtering to ob_expected).

    Rules (CORRECTION_SPEC_v3fix.md & FIX1_PRO_REPLY.md §3):
    - Approval conflict inside spl_prod -> CONFLICT.
    - Compare spl_prod against EVERY OB product in ob_app_products.
    - Expected OB product must PASS, AND no other OB product in the same
      application may PASS (else CONFLICT: non-unique product key) or remain
      UNRESOLVED (else UNRESOLVED: cannot prove uniqueness against sibling).
    """
    if spl_prod.get("appl_conflict"):
        return {
            "status": "CONFLICT",
            "reasons": ["spl_approval_conflict"],
            "expected_detail": None,
            "matched_ob_keys": [],
            "unresolved_ob_keys": [],
        }

    exp_key = tuple(ob_expected["key"])
    exp_detail = None
    matched_keys = []
    unresolved_other_keys = []
    conflict_other_keys = []

    for obp in ob_app_products:
        k = tuple(obp["key"])
        res = compare_spl_product_to_ob_product(spl_prod, obp)
        if k == exp_key:
            exp_detail = res
        if res["status"] == "PASS":
            matched_keys.append(list(k))
        elif k != exp_key and res["status"] == "UNRESOLVED":
            unresolved_other_keys.append(list(k))
        elif k != exp_key and res["status"] == "CONFLICT":
            conflict_other_keys.append(list(k))

    if exp_detail is None:
        return {
            "status": "UNRESOLVED",
            "reasons": ["expected_ob_key_not_in_app_products"],
            "expected_detail": None,
            "matched_ob_keys": matched_keys,
            "unresolved_ob_keys": unresolved_other_keys,
        }

    if exp_detail["status"] != "PASS":
        return {
            "status": exp_detail["status"],
            "reasons": list(exp_detail["reasons"]),
            "expected_detail": exp_detail,
            "matched_ob_keys": matched_keys,
            "unresolved_ob_keys": unresolved_other_keys,
        }

    # Expected product PASSED; now enforce uniqueness across the FULL OB app product set!
    other_passes = [k for k in matched_keys if tuple(k) != exp_key]
    if other_passes or conflict_other_keys:
        return {
            "status": "CONFLICT",
            "reasons": [f"non_unique_ob_product_match:{other_passes or conflict_other_keys}"],
            "expected_detail": exp_detail,
            "matched_ob_keys": matched_keys,
            "unresolved_ob_keys": unresolved_other_keys,
        }
    if unresolved_other_keys:
        return {
            "status": "UNRESOLVED",
            "reasons": [f"ob_sibling_unresolved_blocks_uniqueness:{unresolved_other_keys}"],
            "expected_detail": exp_detail,
            "matched_ob_keys": matched_keys,
            "unresolved_ob_keys": unresolved_other_keys,
        }

    return {
        "status": "PASS",
        "reasons": [],
        "expected_detail": exp_detail,
        "matched_ob_keys": matched_keys,
        "unresolved_ob_keys": [],
    }
