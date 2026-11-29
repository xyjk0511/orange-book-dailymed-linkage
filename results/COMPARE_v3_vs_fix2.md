# COMPARE_v3_vs_fix2 — 旧 v3 与统一纠正 fix2 逐项对比

说明：旧 `preseal/v3/` 原样保留作为历史记录；所有 `v3_fix2` 数值均由按冻结规范 `preseal/CORRECTION_SPEC_v3fix.md` 从原始 Orange Book 与 DailyMed SPL 全量重建得到。全程未读取任何标签安全或结局章节。

## 1. 队列与覆盖核心指标对比

| 指标 | 旧 v3 (E0) | fix2 (E0) | 旧 v3 (E1) | fix2 (E1) |
|---|---:|---:|---:|---:|
| U1 分母（产品数） | 13,912 | 9,671 | 2,190 | 1,067 |
| 目标侧非 RX ANDA（P4 误入） | 4,562 | 0 | 1,060 | 0 |
| Target Tier A (n) | 8,383 | 7,998 | 1,077 | 895 |
| Target Tier A (%) | 60.257% | 82.701% | 49.178% | 83.88% |
| Ref Tier A (n) | 12,035 | 9,116 | 1,180 | 772 |
| Ref Tier A (%) | 86.508% | 94.261% | 53.881% | 72.352% |
| Both Tier A (n) | 7,288 | 7,570 | 658 | 657 |
| Both Tier A (%) | 52.386% | 78.275% | 30.046% | 61.575% |
| L_A 产品数 (N_LA) | 1,232 | 580 | 51 | 26 |
| L_A 覆盖率 (%) | 8.856% | 5.997% | 2.329% | 2.437% |
| L_A 成分数 (≥30 门槛) | 213 | 97 | 13 | 7 |
| L_A 目标申请人数 (≥30 门槛) | 112 | 62 | 14 | 8 |
| F-family 总数 | 1,844 | 1,724 | 327 | 222 |
| F-family 覆盖数 | 490 | 214 | 27 | 19 |
| F-family 覆盖率 (%) | 26.573% | 12.413% | 8.257% | 8.559% |

## 2. 组差（E1 − E0）对比

- **旧 v3 L_A 覆盖率差（E1 − E0）**：`-6.527 pp`（E1 `2.329%` vs E0 `8.856%`）
- **fix2 L_A 覆盖率差（E1 − E0）**：`-3.56 pp`（E1 `2.437%` vs E0 `5.997%`）
- **旧 v3 U1 总数**：`16,102`（含 5,622 个 DISCN 目标 ANDA + 未登记的粗剂型/途径折叠）
- **fix2 U1 总数**：`10,738`（全部为 RX ANDA 目标；U0=`20,135`，精确 v2 `F` 与全量 `RLD=Yes` 唯一性匹配）

## 3. P2 完整 Presentation 四状态分布（fix2 新增，旧 v3 未核验）

| P2 状态 | E0 Target | E0 Ref | E1 Target | E1 Ref |
|---|---:|---:|---:|---:|
| PASS | 5,155 | 5,158 | 650 | 453 |
| MISMATCH | 1,253 | 1,363 | 86 | 76 |
| UNRESOLVED | 1,580 | 2,544 | 159 | 209 |
| CONFLICT | 10 | 51 | 0 | 34 |
| not_evaluated | 1,673 | 555 | 172 | 295 |

## 4. 首因失败分布（固定 CHECKLIST 顺序）

| Checklist 项目 | 旧 v3 E0 | fix2 E0 | 旧 v3 E1 | fix2 E1 |
|---|---:|---:|---:|---:|
| `target_appl_tierA` | 5,529 | 1,673 | 1,113 | 172 |
| `ref_appl_tierA` | 1,095 | 428 | 419 | 238 |
| `target_presentation_ok` | 0 | 2,695 | 0 | 143 |
| `ref_presentation_ok` | 0 | 874 | 0 | 147 |
| `target_category_ok` | 0 | 0 | 0 | 0 |
| `ref_category_ok` | 0 | 194 | 0 | 11 |
| `target_marketing_ok` | 0 | 18 | 0 | 2 |
| `ref_marketing_ok` | 0 | 0 | 0 | 0 |
| `target_name_match` | 4,251 | 2,124 | 404 | 205 |
| `ref_name_match` | 1,663 | 904 | 162 | 106 |
| `target_version_exact` | 68 | 88 | 4 | 9 |
| `ref_version_exact` | 74 | 93 | 37 | 8 |
| `target_retrieved` | 0 | 0 | 0 | 0 |
| `ref_retrieved` | 0 | 0 | 0 | 0 |

## 5. P8（pre-1982 单列）与 P7（口服片剂联合 vs 边际）对比

- **P8 `pre-1982`**：旧 `TABLES.md` 为 `0`（全部混入 1980s）；fix2 为 E0 `22`、E1 `4`。
- **P7 联合剂型/途径**：fix2 E0 `rt=='ORAL'` 总计 `7,510`，其中精确 `TABLET;ORAL` 为 `4,381`（全途径 `TABLET` 为 `4,440`）；E1 `rt=='ORAL'` 总计 `890`，精确 `TABLET;ORAL` 为 `340`（全途径 `TABLET` 为 `348`）。

## 6. 条件决策规则判定

- **旧 v3 G5**：`FAIL`（E0 213/112，E1 13/14）
- **fix2 G5（仅 30/30 门槛，未做第 4–5 步）**：`FAIL`（E0 97/62，E1 7/8）
- **落入条件决策规则**：**第 2 条**（`STOP_PRIMARY_OUTCOME_AUDIT_PENDING_INDEPENDENT_CHECK`）
- **依据**：Pending independent_check.py PASS: E1 ingredients=7<30; E1 target_applicants=8<30. Stop v3 primary outcome audit; do not relax definitions; corrected verified structural results may be used for structural short paper.
