# Release: Cross-sectional audit of boxed-warning section availability in applicant-linked DailyMed generic drug labels

## One-line summary

A cross-sectional audit estimating whether whole-section absence of the boxed-warning section in ANDA generic-drug labels is more frequent when the matched reference listed drug (RLD) is discontinued (DISCN) than when it is marketed (RX), using only structurally verifiable label identity and version evidence — no clinical safety or outcome content was accessed or analyzed.

## Directory layout

```
p34-release/
  README.md                this file
  LICENSE                  MIT license for code
  verify_release.py        release-directory sanity checker (see below)
  code/
    CODE_FREEZE.json       freeze record: sha256 of all frozen code & spec files
    spl_census_fix2.py     SPL census: scan all DailyMed SPL ZIP parts, collect structural product records
    build_u0_u1_fix2.py    build U0 (all prescription products) and U1 (eligible ANDA products)
    p2_presentation.py     presentation matching (strength, dosage form, route) between SPL and Orange Book
    build_la_gates_fix2.py build L_A (joint Tier-A subset) and run all v3 gates
    independent_check.py   independent replay of key gate logic from INDEPENDENT_SAMPLE.json
    INDEPENDENT_SAMPLE.json  pre-sealed sample of products for independent_check.py
    test_fix2.py           synthetic regression & unit tests (no raw data required)
    compute_tables_v2.py   computes frozen tables from product_ledger_v3_fix2.jsonl
    test_compute_tables_v2.py  tests for compute_tables_v2.py
    verify_draft_v2.py     checks that every number quoted in the paper draft matches TABLES_v2.json
  spec/
    CORRECTION_SPEC_v3fix.md    frozen correction spec (what the code must do)
    CORRECTION_SPEC_v3fix.sha256  sha256 of the frozen spec (for integrity verification)
    PREREG_v3.md           v3 protocol document (not yet registered; see "Registration status")
  results/
    product_ledger_v3_fix2.jsonl  one JSON record per product; structural fields only
    coverage_v3_fix2.json    pipeline coverage summary
    gate_results_v3_fix2.json  all v3 gate outcomes
    short_paper_tables_v3_fix2.json  frozen short-paper tables
    u0_u1_v3_fix2.json      U0/U1 counts
    COMPARE_v3_vs_fix2.md    human-readable comparison between v3 and v3_fix2 runs
    INDEPENDENT_CHECK.json   output of independent_check.py on the sealed sample
    TABLES_v2.json / TABLES_v2.md  frozen struct_paper tables
```

## Reproduction

**Requirements:** Python 3.12+ (tested on 3.12.10). No third-party packages beyond the standard library are needed for the pipeline itself; `pytest` is needed only for tests.

**Step 0 — download source data.** Download the following files and verify each SHA-256. Store them under `<DATA_ROOT>/data/` (Orange Book, SDUD, RxNorm metadata, SPL ZIP metadata) and `<DATA_ROOT>/preseal/data/` (SPL part ZIPs, parts 2–5) or `<DATA_ROOT>/data/` (part 1), matching the paths used by the code:

| File | URL | Bytes | SHA-256 |
|---|---|---|---|
| `dm_spl_release_human_rx_part1.zip` | `https://dailymed-data.nlm.nih.gov/public-release-files/dm_spl_release_human_rx_part1.zip` | 3 220 985 225 | `6735BC06957023262B3A7DCB70F4A5663270D654784912C8EE1A322B39746EF5` |
| `dm_spl_release_human_rx_part2.zip` | `https://dailymed-data.nlm.nih.gov/public-release-files/dm_spl_release_human_rx_part2.zip` | 3 221 024 785 | `EBB19DE43A0B8F2EE4692FAF4BC75414A4BFB2767689DB23787BD10AC5ABCF56` |
| `dm_spl_release_human_rx_part3.zip` | `https://dailymed-data.nlm.nih.gov/public-release-files/dm_spl_release_human_rx_part3.zip` | 3 220 910 406 | `59D7E92EE6B4CD4C2DC60FCE1431E64577BE584AEA6D72C661775A30F09704D2` |
| `dm_spl_release_human_rx_part4.zip` | `https://dailymed-data.nlm.nih.gov/public-release-files/dm_spl_release_human_rx_part4.zip` | 3 220 707 929 | `ACD45EF6234408A4C682CB334C7A93E35932DA1DF0354CB47C4573451349F152` |
| `dm_spl_release_human_rx_part5.zip` | `https://dailymed-data.nlm.nih.gov/public-release-files/dm_spl_release_human_rx_part5.zip` | 3 221 154 955 | `B84F91915D0E7167D4E03F674640A7AC7A70FCEBC8584B1800072C8288DF3F3A` |
| `orangebook.zip` | `https://www.fda.gov/drugs/drug-approvals-and-databases/orange-book-data-files` | 1 104 034 | `D4DBC9D85DF4FBD78C5E448F130A55B05054F529D2054A46DF10735437792241` |
| `dm_spl_zip_files_meta_data.zip` | `https://dailymed-data.nlm.nih.gov/public-release-files/dm_spl_zip_files_meta_data.zip` | 7 649 176 | `5D342F6730D422A5FE3BC87C605C3B86E604DA12FE505138F9AA6FECD0988FA9` |
| `sdud2024.csv` | CMS State Drug Utilization Data (see `spec/PREREG_v3.md` §references) | 508 793 987 | `D3F1091EED853583A7D5D5568E3116904089A0BA2390F7C3E778897328BA3A38` |
| `rxnorm_mappings.zip` | `https://www.nlm.nih.gov/research/umls/rxnorm/` (RxNorm full monthly release) | 7 159 766 | `7022947830A2D0796458BEA582384A2369EBAA07E6539B607E24723E890D17AD` |

**Step 1 — environment variables.** Set two variables to point to your data root and desired work directory:

```bash
export P34_DATA_ROOT=<DATA_ROOT>   # directory containing the downloaded ZIP/CSV files
export P34_WORK=<WORK>             # directory where intermediate JSON outputs are written
```

(Windows PowerShell: `$env:P34_DATA_ROOT="<DATA_ROOT>"; $env:P34_WORK="<WORK>"`.)

**Step 2 — run the pipeline in order.** All commands are run from the `code/` directory.

```bash
# 1. Census: scan all 5 SPL ZIP parts (~13 GB compressed total)
python spl_census_fix2.py --data-dir $P34_DATA_ROOT --outdir $P34_WORK

# 2. Build U0 and U1 product sets
python build_u0_u1_fix2.py --data-dir $P34_DATA_ROOT --outdir $P34_WORK

# 3. Build L_A (joint Tier-A subset) and run all v3 gates
python build_la_gates_fix2.py --data-dir $P34_DATA_ROOT --outdir $P34_WORK

# 4. Independent check on the pre-sealed sample (optional, self-contained)
python independent_check.py --data-dir $P34_DATA_ROOT --outdir $P34_WORK

# 5. Compute frozen tables
python compute_tables_v2.py
```

**Step 3 — run the test suite.** The tests use only synthetic fixtures; no raw data is needed.

```bash
python -m pytest -p no:cacheprovider code -q
# Expected: 23 passed
```

## Correction history

| Date (PST) | Event |
|---|---|
| 2026-11-29 07:44 | Correction spec `CORRECTION_SPEC_v3fix.md` frozen (sha256 in `spec/`) |
| 2026-11-29 08:06 | Code frozen after pre-freeze test suite pass (`CODE_FREEZE.json`) |
| 2026-11-29 08:06+ | Full pipeline run on real data (all 5 SPL parts, Orange Book) |
| 2026-11-29 | `product_ledger_v3_fix2.jsonl` and all gate results written |

The initial v3 implementation contained defects in SPL product-scoped presentation matching and Orange Book reference-drug selection. The v3_fix2 correction spec was written and frozen *before* any results were computed; the frozen code was then run on the full corpus. No post-hoc changes were made to the spec or code after results were observed.

## Release changes

Four files were edited *only* to replace hard-coded local paths with environment-variable defaults. The pipeline logic is unchanged; all tests still pass. Original frozen SHA-256 values are recorded in `code/CODE_FREEZE.json`.

| File | Original frozen SHA-256 (first 12) | Change |
|---|---|---|
| `code/spl_census_fix2.py` | `8759896b4ab9` | `DEFAULT_DATA_DIR`, `DEFAULT_OUT_DIR` → `os.environ.get("P34_DATA_ROOT"/"P34_WORK", …)` |
| `code/build_u0_u1_fix2.py` | `98c0bdfb99a9` | same |
| `code/build_la_gates_fix2.py` | `d54755456499` | same; `OLD_V3_DIR` → `P34_OLD_V3_DIR` env var |
| `code/independent_check.py` | `5c24249fdbc0` | same |
| `code/compute_tables_v2.py` | *(not in freeze)* | `FIX2` path now checks `results/` first (release layout), falls back to `preseal/v3_fix2/` (source-tree layout) |

## Registration status

This study has **not been publicly registered**. `spec/PREREG_v3.md` is the pre-analysis protocol document; it was finalized before the pipeline was run but has not been submitted to any public registry (e.g., OSF, ClinicalTrials.gov).

## License

- Code (`code/`): MIT License. See `LICENSE`.
- Derived results (`results/`): CC BY 4.0.
- `spec/` and `README.md`: CC BY 4.0.
