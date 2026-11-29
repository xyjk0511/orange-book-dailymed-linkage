"""struct_paper/test_compute_tables_v2.py — compute_tables_v2 一致性测试。

Run: python -m pytest struct_paper/test_compute_tables_v2.py -p no:cacheprovider
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compute_tables_v2 as ct

ROWS = ct.load_rows()
T = ct.compute(ROWS)
G0, G1 = T["groups"]["E0"], T["groups"]["E1"]


def test_total_conservation():
    """E0 + E1 must equal U1 = 10,738 and equal the ledger row count."""
    assert len(ROWS) == 10738
    assert G0["U"] + G1["U"] == 10738
    assert T["identity_checks"]["U1_eq_E0_plus_E1"] == 10738
    assert set(r["E"] for r in ROWS) == {0, 1}
    # all targets are RX ANDA (P4: DISCN targets removed)
    assert all(r["target_type"] == "RX" for r in ROWS)


def test_first_failure_sum_equals_non_la():
    for e in ("E0", "E1"):
        g = T["groups"][e]
        assert sum(g["first_failure_dist"].values()) == g["U"] - g["N_LA"]
        rs = [r for r in ROWS if r["E"] == int(e[1])]
        assert all((r["first_failure"] is None) == r["LA"] for r in rs)


def test_pro_main_table_exact():
    """fix2 corrected numbers: 580/26 products, 97/62 and 7/8 support,
    5.997%/2.437% coverage, -3.560 pp difference."""
    assert G0["U"] == 9671 and G0["N_LA"] == 580
    assert G1["U"] == 1067 and G1["N_LA"] == 26
    assert G0["LA_ingredients"] == 97 and G0["LA_target_applicants"] == 62
    assert G1["LA_ingredients"] == 7 and G1["LA_target_applicants"] == 8
    assert G0["coverage_pct"] == round(100 * 580 / 9671, 3) == 5.997
    assert G1["coverage_pct"] == round(100 * 26 / 1067, 3) == 2.437
    assert T["coverage_difference_pp"] == round(2.437 - 5.997, 3) == -3.56
    assert G0["both_tierA"] == 7570 and G1["both_tierA"] == 657
    assert G0["both_tierA_pct"] == 78.275 and G1["both_tierA_pct"] == 61.575


def test_first_vs_marginal_distinct():
    """E0 reference presentation: first-failure 874 vs marginal 3,958."""
    assert G0["first_failure_dist"]["ref_presentation_ok"] == 874
    assert G0["marginal_flags"]["ref_presentation_ok"] == 3958
    # E0 target presentation: first-failure 2,695 vs marginal 2,843
    assert G0["first_failure_dist"]["target_presentation_ok"] == 2695
    assert G0["marginal_flags"]["target_presentation_ok"] == 2843


def test_f_family_definition():
    """F_coverage = families with >=1 L_A member / total families."""
    assert (G0["F_covered"], G0["F_families"]) == (214, 1724)
    assert (G1["F_covered"], G1["F_families"]) == (19, 222)
    assert G0["F_coverage_pct"] == round(100 * 214 / 1724, 3) == 12.413


def test_joint_states_partition():
    for e in ("E0", "E1"):
        g = T["groups"][e]
        assert g["both_tierA"] + g["target_only"] + g["ref_only"] + g["neither"] == g["U"]


def test_pre1982_separate():
    """P8: 'Approved Prior to Jan 1, 1982' reported separately, not in 1980s."""
    assert G0["desc"]["approval_decade_all"]["pre-1982"] == 22
    assert G1["desc"]["approval_decade_all"]["pre-1982"] == 4
    assert ct.approval_age_cat("Approved Prior to Jan 1, 1982") == "pre-1982"
    assert ct.approval_age_cat("Sep 21, 1982") == ">=25"


def test_p7_joint_not_marginal():
    """P7: joint DF;Route counts, not univariate marginals."""
    p7_0 = G0["desc"]["p7_tablet_oral_check"]
    p7_1 = G1["desc"]["p7_tablet_oral_check"]
    assert p7_0["oral_route_total"] == 7510
    assert p7_0["oral_route_exact_tablet"] == 4381
    assert p7_0["all_routes_exact_tablet"] == 4440
    assert p7_1["oral_route_total"] == 890
    assert p7_1["oral_route_exact_tablet"] == 340
    assert p7_1["all_routes_exact_tablet"] == 348


def test_p2_four_states():
    """P2 complete-presentation: PASS/MISMATCH/UNRESOLVED/CONFLICT/not_evaluated."""
    assert G0["p2_status_target"]["PASS"] == 5155
    assert G0["p2_status_target"]["MISMATCH"] == 1253
    assert G0["p2_status_target"]["UNRESOLVED"] == 1580
    assert G0["p2_status_target"]["CONFLICT"] == 10
    assert G0["p2_status_target"]["not_evaluated"] == 1673
    assert G1["p2_status_ref"]["CONFLICT"] == 34


def test_cross_check_clean():
    t = ct.cross_check(ct.compute(ROWS))
    assert t["cross_check_notes"] == []
