# PREREG.md — M01 / 34-orphan-generic-labels (v3)

## 0. Version, status, and prior access

中文注释：本版按 Pro 的 REFRAME 决定把研究收窄为「身份与版本可核实的标签子集审计」；只有完成封存前核验并留下不可变记录后，才能标记为已经封存。

**Version:** 3.0, prepared 2026-11-29, America/Los_Angeles. **Status:** complete revised protocol; not yet sealed or registered.

**Working title:** Boxed-warning section availability in applicant-linked DailyMed generic drug labels with discontinued versus marketed reference listed drugs: a cross-sectional audit of an identity- and version-verifiable label subset.

The study is conducted by one author without funding. Substantive data must be publicly downloadable without payment, a DUA, access-approval registration, SSN, or proprietary database. Analysis must run on an ordinary CPU computer or available school HPC.

**Scope of this version.** The earlier plan relied on high U1 coverage to support a broad interpretation; that plan is formally withdrawn. The only retained primary route is: correct the cohort and version accounting → keep the v2 applicant-matching rules → restrict to the joint subset L_A in which both the selected target and the selected reference satisfy Tier A → draw a stratified random sample within L_A by E → make finite-frame design-based inference for the frozen subset. If the minimum acceptable aim must be inference to all of U1, all generic drugs, or the FDA orphan-designated population, this study should stop; the structural evidence does not support those aims.

“Orphan” survives only as the project identifier (34-orphan-generic-labels / M01). No FDA orphan-drug designation population, eligibility rule or inference is defined by this protocol.

**Prior access.** No outcome comparison or individual safety-omission adjudication has been reported. Previously exposed information includes the feasibility sample's section-code counts (7/50 for boxed warnings, 12/50 for contraindications) and the structural probes disclosed below. These do not establish omission rates. No further real safety-section presence, content, reference-positive denominator, or effect may be inspected before sealing.

This study measures **electronic reference-label discordance**, primarily whole-section absence. DailyMed's submitted in-use labeling can differ from FDA-approved or product-distributed labeling [R3]. The study does not adjudicate regulatory violations, complete semantic safety-information omissions, patient harm, or a causal effect of discontinuation [R3].

## 1. Research question and estimands

中文注释：主估计量改为冻结子集 L_A 上的产品等权比例差，采用抽样设计推断；两个次要问题保留。

**Primary question.** Within the frozen subset L_A — prescription ANDA products with a unique presentation-matched NDA RLD whose selected target and selected reference labels both satisfy the Tier A identity and version rules — among products whose selected reference label contains a substantive boxed-warning section, is whole-section absence in the target more frequent when the matched RLD is DISCN than when it is RX?

| Component | Prespecified definition |
|---|---|
| Population | L_A: application–product pairs satisfying Sections 3.1–3.4; one selected target SPL and one selected reference SPL per pair. |
| Exposure | E=1: the unique matched NDA RLD has Type=DISCN in the preserved Orange Book file. E=0: Type=RX. Any other type is out of scope, never E=0. |
| Outcome | Y=1: confirmed absence of a recoverable substantive boxed-warning section in the target when the reference has one; Y=0: present; otherwise unknown. |
| Label window | The DailyMed metadata snapshot downloaded 2026-11-28, plus the fixed archive-selection rule below. |
| Exposure window | The status represented by the preserved Orange Book file, whose reported publication date is 2026-08-18. |
| Summary measure | Design-based risk difference within L_A: Delta_L = p_1 − p_0 (Section 6). |

The directional hypothesis is Delta_L>0. Section 6 defines support using a two-sided 95% design-based interval. A separate investigator-selected magnitude threshold is **5 percentage points**; it is neither a clinical safety threshold nor a promised detectable effect.

There are exactly **two secondary questions**:

1. Among products with a selected reference containing an explicit contraindication, what is the analogous difference in absence of a recoverable contraindications section? Evaluated within the same sampled frame.
2. What fraction of observable, uniquely linked 2024 reported Medicaid prescription volume maps to products with the primary later-snapshot discordance? Status: **STRUCTURALLY_UNAVAILABLE** (Section 7).

Explicit target text stating “None” is a present contraindications section, reported separately. Electronic label discordance remains distinct from regulatory noncompliance, complete semantic safety-information omission, patient harm and a causal effect of discontinuation [R3].

## 2. Frozen sources and corrected feasibility evidence

中文注释：现有报告保留为 v2 的证据，但计数矛盾、分母单位和精确版本必须在新封存前重新核实。

Sources are unchanged from v2: preserved Orange Book extract, DailyMed ZIP metadata, five dm_spl_release_human_rx parts, preserved DailyMed history/application responses, and sdud2024.csv. The four preserved SHA-256 values are:

    orangebook.zip
    D4DBC9D85DF4FBD78C5E448F130A55B05054F529D2054A46DF10735437792241
    dm_spl_zip_files_meta_data.zip
    5D342F6730D422A5FE3BC87C605C3B86E604DA12FE505138F9AA6FECD0988FA9
    dm_spl_release_human_rx_part1.zip
    6735BC06957023262B3A7DCB70F4A5663270D654784912C8EE1A322B39746EF5
    sdud2024.csv
    D3F1091EED853583A7D5D5568E3116904089A0BA2390F7C3E778897328BA3A38

Preserve STRUCTURE_REPORT_34.md and the investigator-reported byte-identical rerun. Reproducibility of its output does not establish semantic compliance with the protocol. Before constructing L_A, reconcile:

- U1=16,288 versus 13,912+2,190=16,102;
- the use of 14,098 as an E0 coverage denominator;
- the disposition of the 186 OTC-reference products;
- whether each reference coverage statistic uses products or F families;
- the exact population underlying every reported cluster count;
- the version evidence for 2,680 SETID-only matches and 792 metadata-absent documents.

Do not correct a denominator while retaining an unverified numerator. The report establishes that all five SPL containers were acquired and that damaged transport segments were repaired and rehashed; preserve that provenance. Full manifest hashes and selected-document hashes must still be available to the v3 validator; abbreviated hashes in the narrative are insufficient.

The old v2 coverage percentages remain historical results. None is a substitute for the new joint-frame counts.

## 3. Cohort, corrected exposure frame, linkage, and L_A

中文注释：先按固定规则选定标签，再取双侧 Tier A 交集，不能为进入子集而改选更老或其他发布者的标签。

### 3.1 Corrected exposure frame

Retain the v2 product key, string normalization and presentation definition F. For each eligible RX ANDA product:

1. Search the full preserved Orange Book for presentation-matched RLD=Yes products.
2. Assess uniqueness before removing inconvenient RLD types.
3. Require exactly one distinct RLD product key.
4. Require that RLD to have Appl_Type=N.
5. Assign exposure only by the following exact rule:

       RLD.Type == "RX"     -> E=0
       RLD.Type == "DISCN"  -> E=1
       otherwise           -> OUT_OF_SCOPE_RLD_TYPE; no E

OTC is never treated as E0. “Not DISCN” is not an exposure definition. All normalization beyond the v2 string rules must be supported by the frozen presentation map. Preserve release characteristics, route, ingredient–strength pairing, salts and strength basis. An undocumented normalization that changes reference uniqueness blocks frame finalization.

### 3.2 Select labels before restricting the frame

Apply the v2 candidate-discovery, presentation, applicant-name, marketing and version-ranking rules without accessing safety information. Freeze one selected target and one selected reference per product where selection is possible. Preserve unresolved selection attempts in the ledger.

Then define L_A by requiring, for both selected roles:

- a product-scoped structured application identifier meeting Tier A;
- agreement with the corresponding Orange Book application and complete presentation;
- the relevant v2 category and marketing rules;
- applicant-name agreement under the unchanged v2 normalization and role-preserving evidence hierarchy;
- exact version provenance;
- successful retrieval of the selected XML and required assets.

Apply applicant-name agreement separately against the target and reference products' respective Orange Book applicants. This is an operational name link, not proof of corporate identity or original authorship.

Tier B-only selections remain outside L_A. Do not substitute another SETID or an older version solely because it would qualify for Tier A. If a v2 fallback has never been structurally verified, mark it unavailable. Do not silently implement an unverified role, field or historical binding.

No whole-document application-number regex, presentation-plus-name application inference, fuzzy company matching, parent–subsidiary equivalence or current-API-to-historical-version extrapolation is allowed.

### 3.3 Exact version evidence

A filename match is neither necessary nor sufficient by itself. A target must have an exact match between its XML SETID/version and the frozen metadata SETID/SPL_VERSION, with the applicable frozen date and selection evidence.

For the 2,680 SETID-only cases:

- exact SETID plus version agreement can resolve a filename mismatch;
- SETID agreement alone cannot resolve version identity.

A target absent from the frozen metadata is ineligible. A reference absent from the current metadata may qualify only through the existing v2 archive rule, supported by frozen official history, exact SETID/version, the pre-snapshot date boundary and the predetermined ranking rule. A document's presence in a downloaded container is not sufficient archive provenance.

Current API membership does not establish the identity or applicant of every archived version. Official history documentation establishes that version-history information exists, not that a particular local binding has passed validation [R6, R13].

### 3.4 Complete structural ledger

Keep every corrected U1 product, including failures, in a product-level ledger containing:

- product key, E, F and reference product key;
- selected target/reference SETID, version, product scope and document hash;
- target/reference application tier;
- target/reference applicant-name, category and marketing status;
- exact-version and retrieval status;
- all failure flags and one first-failure reason using a frozen checklist order;
- L_A membership.

Report, separately by E: (1) target success; (2) reference success; (3) both successful; (4) target only; (5) reference only; (6) neither successful. Report product-weighted coverage and distinct-F-family reference coverage separately.

### 3.5 Coverage and structural differences

Let U_e=|U1_e| and N_e=|L_A,e|. Report:

    coverage_e = N_e / U_e
    coverage_difference = coverage_1 − coverage_0

Also retain the component linkage rates. L_A's own denominator must never be used to claim high coverage of U1. Within each E, compare L_A, U1\L_A and the full U1 on: frozen approval-age and route/form categories; competition in F; ingredient and applicant composition and concentration; eligible SETID counts; schema and target/reference publication-age information where observed; missingness of those structural variables; linkage and exclusion reasons. Report category counts/shares and continuous summaries. Use no balance-based exclusions, weighting-model search or significance tests to select the frame.

Unknown schema or label age among failed links remains Unknown. Apparent balance among records with known values is not evidence of balance in the entire U1 frame.

## 4. Category-code dispositions and frame terminology

中文注释：其他批准类别按官方代码解释但不扩大本研究范围，旧 schema 缺字段不等于未批准或缺警示。

The following meanings are verified from the FDA marketing-category table; their occurrence and product scope in local records must still be validated [R14]:

| Code | Meaning | v3 disposition |
|---|---|---|
| C73584 | ANDA | Eligible target category, subject to all other rules |
| C73594 | NDA | Eligible reference category, subject to all other rules |
| C73585 | BLA | Outside this ANDA/NDA comparison |
| C73605 | NDA authorized generic | Not an ANDA target; not substituted for the selected RLD label |
| C73627 | Unapproved drug, other category | Outside the predefined categories |
| C73613 | Unapproved medical gas | Outside the predefined categories |
| C73590 | Export-only category | Outside the predefined categories |

Do not describe all non-C73584/C73594 records as unapproved. Preserve unfamiliar codes as unresolved rather than guessing their meaning. The 601 legacy observations are product nodes, not necessarily 601 U1 products or 601 documents. Legacy records genuinely lacking structured application evidence do not enter the Tier A frame. Record schema-unavailable; do not infer lack of approval, marketing, or safety content.

The v2 U2/U3/U4 analytic-frame terminology is replaced by corrected U1, L_A, the drawn sample, and endpoint-specific domains. Existing field paths and endpoint-state definitions remain unless explicitly amended here. Ingredient and Orange Book Applicant remain structural descriptors and support variables; they are not the sampling units or the primary variance clusters in v3.

## 5. Outcome adjudication and probability sampling

中文注释：先抽产品对、后看警示，全部样本执行同样的两遍复核，禁止按结局补样或按共享文档扩张样本。

The v2 endpoint rubric, P-coded/P-alternative/A-confirmed/U states, content-elsewhere flag and contraindications “None” rule remain unchanged.

### 5.1 Sampling unit, strata and allocation

The sampling unit is one L_A application–product pair with its already selected target and reference. Use exactly two strata: E=0 and E=1. No outcome, suspected omission, warning-presence filter, labeler, date cutoff or document-sharing pattern determines sampling allocation. Let k be the per-stratum resource cap calculated in Section 9. Independently sample n_e = min(N_e, k) by simple random sampling without replacement. Do not transfer unused allocation from a smaller stratum to the other stratum. Do not top up the sample because documents are shared or fewer warnings are found.

### 5.2 Seed and reproducibility

Before drawing, freeze the frame, resource calculation, code and environment. Within each stratum, sort product keys lexicographically while preserving their fixed-width strings. Use:

    master identifier = "M01-v3|20261129"
    seed_e = integer represented by SHA256(UTF8("M01-v3|20261129|E=" + str(e)))

Use NumPy Generator(PCG64(seed_e)) and choice(N_e, size=n_e, replace=False), with exact Python and NumPy versions pinned in the environment lockfile. A census stratum includes all rows. Perform one draw. Save the sorted frame hash, selected keys, seeds, code hash and allocation. No redraw is permitted to improve diversity, coverage, document reuse or eventual precision. A genuine implementation correction requires a deviation record, uniform correction and the same seed rule; it cannot be used to choose among alternative valid samples.

### 5.3 Inclusion probabilities and document ceiling

For product i in stratum e: pi_i = n_e / N_e, w_i = N_e / n_e. For distinct products in the same stratum: pi_ij = n_e(n_e−1) / [N_e(N_e−1)]. Sampling is independent between strata. Let K=n_0+n_1 and D(S) be the union of distinct selected target/reference document versions. Then K ≤ 1,000 and D(S) ≤ 2K ≤ 2,000. Shared documents reduce review operations only; they do not change product weights or authorize inclusion of unselected products sharing those documents.

### 5.4 Uniform two-pass adjudication

Review all selected reference and target role–product scopes for both endpoints. Do not use reference negativity to recruit replacement products. Complete reference classification and lock reference eligibility before calculating target discordance. Each selected role–product scope receives two assessments at least seven days apart, with new review IDs and without displaying the first decision. Hide E, RLD market status, sampling weights and prior judgments. Masking is partial because names and document content may remain recognizable.

The second pass includes present, absent and unknown classifications. Consequently, the v2 sampled present-classification audit and its stratum-expansion trigger are replaced by full two-pass review within the fixed sample. Resolve agreement under the unchanged rubric. An unresolved disagreement is U; no unbudgeted third adjudication pass is required. Deduplicate identical document work where appropriate while retaining product-specific applicability checks. A shared file does not establish identical applicability across all products.

Retain evidence locations, both decisions, review dates, disagreements and actual time. No LLM makes final classifications. If the time ceiling prevents completion, unfinished or insufficiently repeated classifications remain U with a separate incomplete-review reason. Keep the original sample and weights. Do not replace unfinished products.

## 6. Primary model and uncertainty

中文注释：主区间改为有限总体的抽样设计区间，旧双向聚类区间不再与之并用或择优使用。

### 6.1 Estimation

Using all drawn products and the Section 1 domain indicators:

    T_D,e_hat = sum_{i in S_e} w_i D_i
    T_A,e_hat = sum_{i in S_e} w_i A_i
    p_e_hat = T_A,e_hat / T_D,e_hat
    Delta_hat = p_1_hat − p_0_hat

Report actual reviewed counts separately from weighted estimated frame totals. Weights are constant within E and therefore cancel in each primary group proportion; they remain necessary for frame totals and the registered sensitivities. Horvitz–Thompson totals are design-unbiased under the stated sampling design and fixed classifications. Their ratio is not generally exactly unbiased. Describe this as a survey-weighted domain ratio with approximate design-based inference [S2–S3].

### 6.2 Primary variance

For every drawn product in stratum e, including products outside the endpoint domain, calculate:

    z_i = A_i − p_e_hat D_i
    s_z,e^2 = sum_{i in S_e}(z_i − zbar_e)^2 / (n_e−1)
    V_e_hat = N_e^2 (1−n_e/N_e) s_z,e^2 / [n_e T_D,e_hat^2]
    V_Delta_hat = V_0_hat + V_1_hat

Do not discard non-domain sample rows before calculating design uncertainty. Domain analysis retains the original sampling design [S2]. For nonzero variance components, use the prespecified Satterthwaite approximation:

    nu = (V_0_hat + V_1_hat)^2 / sum_e [V_e_hat^2 / (n_e−1)]

A census stratum contributes zero sampling variance and is omitted from that denominator. The primary interval is Delta_hat ± t_(0.975,nu) sqrt(V_Delta_hat); use the same reference for the single two-sided primary p-value. The interval reflects sampling uncertainty within the fixed L_A frame. It does not quantify misclassification, linkage error, selection into L_A or uncertainty about other populations. Products need not have independent outcomes for this finite-frame sampling argument; shared documents and applicants are fixed population features. The randomized mechanism is product sampling. The v2 two-way cluster covariance is replaced, not added; do not choose between the two methods after observing results.

### 6.3 Fixed reporting branches

Retain the v2 endpoint-specific diversity requirements as conservative reporting safeguards: at least 30 represented ingredients and 30 represented target applicants in each group; at least five event-bearing and five nonevent-bearing clusters in each group under each of those two dimensions. These are retained substantive support rules, not mathematical independence requirements of the design variance.

An inferential interval also requires a nonempty observed endpoint domain in both groups, a completed planned audit, valid finite variance calculations with positive variance in each noncensus group, and positive finite total variance and degrees of freedom. Failure yields descriptive estimates where defined, ascertainment diagnostics and bounds; it does not authorize extra sampling, endpoint replacement or study abandonment. If a sampled domain denominator is zero, its estimated proportion and the difference are undefined, not zero. If both groups are censuses of L_A, report the adjudicated finite-frame proportions directly; do not manufacture a zero-width clinical-equivalence interval. Measurement and ascertainment limitations remain.

### 6.4 Interpretation

The v2 directional and five-percentage-point interpretation rules apply only to Delta_L and its valid design interval. A conditional association within L_A cannot establish an association in all U1. High unknownness invokes the Section 8 ascertainment-limited interpretation even when an interval is numerically available. Only one primary inferential contrast is tested; secondary and sensitivity results are descriptive.

## 7. Secondary analyses

中文注释：禁忌症使用同一概率样本，Medicaid 加权分析维持不可用，不因新子集的覆盖数字好看而重新开启。

The contraindications analysis uses the same sample, original sampling weights and endpoint-specific domain indicators. Report weighted descriptive proportions and differences, with actual sample counts and unknown states. It does not replace the primary endpoint and receives no additional confirmatory p-value.

The Medicaid-weighted secondary analysis is sealed as **STRUCTURALLY_UNAVAILABLE**. Preserve the reported 66.22% technical linkage and its denominator/provenance qualifications. Current API binding does not establish historical product-version linkage. Do not re-enable this analysis by restricting its national denominator to L_A, successful links or the reviewed sample. Do not calculate national discordance burdens, suppressed-volume totals or estimated unsafe prescriptions. The corrected v2 SDUD accounting rules remain for documentation and reproducibility, without extending manual review.

## 8. Five prespecified sensitivity analyses

中文注释：五项分析全部服从原抽样设计，并把结局未知、结构失链接和随机未抽中明确分开。

| ID | Fixed analysis |
|---|---|
| S1 | Apply the v2 restriction excluding E1 ingredient–form/route groups with an RX RLD at another strength; retain E0. |
| S2 | Apply the v2 1,826-day target/reference date restriction without changing selected versions. |
| S3 | Use frame-application-normalized weights: w_i,S3 = w_i / M_j, where M_j is the number of products from ANDA application j in the full frozen L_A frame, before endpoint filtering. Each application has total weight one in that pre-endpoint frame; it need not retain total weight one after reference-positive and assessability restrictions. This replaces v2's endpoint-assessable application weighting; do not use the number of sampled products from an application as M_j. |
| S4 | Fit the v2 age/form/competition linear projection using inverse sampling weights (weighted least squares on the endpoint domain). Rank deficiency makes this sensitivity unavailable; it does not authorize a different covariate set. |
| S5 | Report within-L_A ascertainment diagnostics (S5a) and broader-frame conservative envelopes (S5b). |

S1–S4 report prespecified weighted point estimates only, without additional significance tests or alternative primary intervals. Restrictions are domains of the original sample; no new sample is drawn.

### S5a. Ascertainment within L_A

In the drawn sample, distinguish: b_e (reference-positive products with known target outcomes); a_e (confirmed absence among b_e); m_e (reference-positive products with unknown target outcomes); r_e (products with unknown reference eligibility); known reference-negative products. Obtain estimated L_A totals by summing original sampling weights within each category: b_hat, a_hat, m_hat, r_hat.

Estimated ascertainment-bound endpoints:

    Known-reference-positive domain:
      L_R,e_hat = a_e_hat / (b_e_hat + m_e_hat)
      U_R,e_hat = (a_e_hat + m_e_hat) / (b_e_hat + m_e_hat)
    Allowing unknown reference eligibility:
      L_L,e_hat = a_e_hat / (b_e_hat + m_e_hat + r_e_hat)
      U_L,e_hat = (a_e_hat + m_e_hat + r_e_hat) / (b_e_hat + m_e_hat + r_e_hat)

Difference endpoints use [L_1−U_0, U_1−L_0]. These are estimated bound endpoints with sampling error; they are not exact full-frame bounds or 95% confidence intervals. Report weighted target-unknown and reference-unknown rates. Retain the v2 ascertainment-limited flag when q_e_hat = (m_e_hat+r_e_hat)/(b_e_hat+m_e_hat+r_e_hat) exceeds 10% in either group, differs by more than five percentage points between groups, or is undefined.

### S5b. Conservative outer envelope for original U1

Use actual, unweighted adjudicated sample counts for this separate calculation. Define O_e = U_e − n_e = (U_e − N_e) + (N_e − n_e). The two components are structurally excluded products and linked-frame products not selected by the sampling design; report them separately. Treat their unobserved reference eligibility and target states as unrestricted for this envelope:

    L_U1,e = a_e / (b_e + m_e + r_e + O_e)
    U_U1,e = (a_e + m_e + r_e + O_e) / (b_e + m_e + r_e + O_e)
    Delta_U1 outer envelope = [L_U1,1 − U_U1,0, U_U1,1 − L_U1,0]

Conditional on the correctness of completed adjudications, this is a deterministic conservative outer envelope over unobserved states. It is not a sampling confidence interval and need not be sharp, because shared documents can constrain jointly attainable assignments. If no reference-positive product is confirmed in a group, a completion may contain an empty reference-positive domain; report that the parameter may be undefined — a conditional [0,1] range must not conceal that possibility. O_e enters only this deliberately conservative broader-frame envelope; it is not added to routine missingness rates, and unselected products are not labeled linkage failures. Do not use the original structural coverage percentages as if they were coverage within the unknown reference-positive population.

## 9. Controls, reproducibility, and resources

中文注释：文档数有数、工时按两遍复核预算；合成对照扩充到 v3 新增规则。

### 9.1 Review-capacity planning

Freeze a synthetic extraction-and-classification benchmark before drawing. Let tau be the frozen per-role–product-scope assessment time in minutes, measured on synthetic documents, and let B_pair be the largest per-stratum cap such that the following all hold. The factor 4 counts two roles and two passes per product, with both endpoints included in each pass. With K=n_0+n_1:

    K ≤ B_pair
    D(S) ≤ 2K ≤ 2000
    planned minutes = 480 + 4 tau K ≤ 4800

Do not simplify or retime the suite because its resulting allocation is disappointing. Genuine benchmark or implementation defects require documented correction, not selection of the fastest run. This is a forecast; the 80-hour ceiling applies to actual manual time, including administration and repeat review. The 480-minute reserve is not permission to ignore an administrative overrun. If actual resources are exhausted, apply the incomplete-audit branch. Do not convert an unresolved judgment into confirmed absence to meet the forecast.

### 9.2 Synthetic controls

Retain applicable v2 controls and add explicit tests that:

- OTC never receives E=0;
- uniqueness is not manufactured by excluding inconvenient RLD candidates;
- marginal linkage counts do not substitute for joint membership;
- SETID-only agreement fails exact-version validation;
- an unbound archive or current API association cannot rescue a version;
- a selected Tier B label is not replaced solely to enter L_A;
- one fixed seed yields one sample, with correct inclusion probabilities;
- shared documents do not add unsampled products;
- the document and scope-workload upper bounds hold;
- domain variance retains all sampled rows and includes finite-population correction;
- census, empty-domain, sparse, zero-variance and incomplete-review branches behave as specified;
- S3 uses frozen M_j rather than sampled application counts;
- sampled-but-unknown, structurally excluded and not-selected records remain distinct.

All outcome and statistical fixtures remain synthetic before sealing.

## 10. Pre-seal gates, execution order and seal contents

中文注释：旧覆盖闸门不会被伪装成通过，新闸门检验的是窄总体身份、透明覆盖、固定抽样及资源可执行性。

### 10.1 Required gates

| Gate | v3 criterion and disposition |
|---|---|
| G0 — Cohort reconciliation | Every product is accounted for; E is assigned only to RX or DISCN; OTC is excluded; all count identities reconcile. Failure blocks sealing. |
| G1 — Files and versions | All selected L_A documents have exact version and retrieval evidence, full hashes and valid provenance. SETID-only agreement is insufficient. Unresolved records remain outside L_A; an unresolved validation rule blocks sealing. |
| G2 — Schema and identity | Retain corpus XML parse success ≥95%; validate adapters and product scope; preserve legacy-unavailable states; no unsupported identity/category/path is accepted into L_A. |
| G3 — Applicant identity | Retain v2 role-preserving evidence and exact-name normalization. Every L_A target and reference satisfies its stated applicant rule. No alias expansion to improve yield. |
| G4 — Narrow-frame validity and disclosure | Every L_A row satisfies the full membership checklist. Report joint/component coverage against corrected U1, by E and denominator unit, plus structural comparisons and failure reasons. No minimum U1 coverage or maximum between-E gap is imposed for this restricted estimand. |
| G5 — Structural support | L_A contains ≥30 distinct ingredients and ≥30 target applicants in each E, and k≥30. Failure stops this v3 primary audit before outcome access. |
| G6 — Dependence description | Record ingredient/applicant counts, concentration, graph structure and shared-document multiplicities. No connected-component threshold applies. |
| G7 — SDUD accounting | Preserve verified national accounting and provenance; unresolved issues affect only the unavailable secondary analysis. |
| G8 — Weighted secondary | Fixed status STRUCTURALLY_UNAVAILABLE. No re-enabling through denominator restriction. |
| G9 — Suppression/state accounting | Preserve national/suppression diagnostics; no state model or suppressed-total estimator is introduced. |
| G10 — Sampling and resources | Fixed frame, benchmark, allocation and seed; one draw; D(S)≤2,000; planned manual time≤80 hours; role–product applicability included. Failure blocks sealing. |
| G11 — Synthetic execution | All relevant v2 and additional v3 controls pass with frozen code, mappings, environment and output branches. |

G4's requirement that all admitted records satisfy their definition is an internal validity check, not evidence of high population coverage. The former ≥90%/≤5 pp gate remains failed under v2; v3 changes the population and the claim. After the single draw, record the sample's ingredient/applicant support before sealing. If it already cannot meet the retained endpoint-level support floors, lock the inferential status as INFERENCE_STRUCTURALLY_UNAVAILABLE and proceed only with the predetermined descriptive outputs. Do not redraw. Reference-positive and event-bearing support remain unknown until outcome access; their later failure invokes the same fixed descriptive branch.

### 10.2 Execution order

1. Commit the v3 scientific rules and disclose the known v2 structural results.
2. Correct U1; validate identity/version rules; construct and hash L_A.
3. Produce coverage and structural comparison tables.
4. Freeze the synthetic benchmark, tau, allocation formula, code and environment.
5. Draw once; freeze the selected sample, probabilities, weights and review order.
6. Complete all v3 gates and immutable registration/sealing.
7. Access safety content; perform the fixed reference and target review workflow.
8. Freeze adjudications before joining E and weights for group results.
9. Produce all registered results, including unavailable or incomplete branches.

No real safety-section presence count, reference-positive count, rendering, narrative application search or clinical-content query is allowed in steps 1–6.

### 10.3 Seal contents and deviations

In addition to retained v2 provenance, SEAL.json records: the v2 failed report and reconciliation record; v3 protocol hash and actual registration identifier; corrected U1 and L_A hashes; label-selection and exact-version manifests; full coverage and structural comparison outputs; synthetic benchmark specification, timing log, tau and allocation; seed derivation, environment, sample IDs, probabilities and weights; document union and role–scope workload; v3 gate results and pre-seal inferential status; secondary-analysis status and prior-access declaration. Do not hash SEAL.json into itself. A missing field, failed gate or unavailable manifest is not a pass. This text does not itself seal or register the study. After safety-content access, substantive changes require an explicitly labeled amendment; preserve the original sample and registered output where calculable and never reset the outcome-unseen clock.

## 11. Reporting requirements and journal policy

中文注释：报告必须同时展示子集结论和被排除总体，投稿路线不构成改变统计规则的理由。

Report the full sequence by E:

    corrected U1 → selected-label identity/availability → L_A → random sample → reference-positive domain → assessable target domain → primary result or fixed unavailable branch

Give actual reviewed product/document counts, estimated frame totals, coverage, structural differences, unknown-state reasons and review completion. State prominently that sampling weights represent L_A only; do not describe the sample as representative of all U1 or all generic drugs. Disclose the structure-informed redesign, the retained v2 failures, every frame correction, the changed uncertainty framework and the changed S3 weighting. Report all five sensitivities, the contraindications analysis and the Medicaid analysis's prespecified unavailability. Do not suppress reporting because results are null, reversed or sparse.

Retain the v2 journal policy and fee recheck requirement. No journal-fit claim authorizes changing the population, endpoint or interpretation.

## 12. Evidence references

中文注释：附件支持本地结构事实，官方资料支持字段含义和方法，二者不能互相冒充。

### Supplied evidence

- [A1] CONTEXT_6b0bb85c.md, including the complete v2 protocol and prior-access record.
- [A2] STRUCTURE_REPORT_34.md, generated 2026-11-29; the investigator reports a byte-identical local rerun.
- [A3] REVIEW_34.md.

### Retained official references used by this amendment

- [R1] FDA, Orange Book Data Files: https://www.fda.gov/drugs/drug-approvals-and-databases/orange-book-data-files
- [R3] NLM, About DailyMed: https://dailymed.nlm.nih.gov/dailymed/about-dailymed.cfm
- [R6] NLM, SPL version-history API: https://dailymed.nlm.nih.gov/dailymed/webservices-help/v2/spls_setid_history_api.cfm
- [R12] FDA, National Drug Code Database Background Information: https://www.fda.gov/drugs/development-approval-process-drugs/national-drug-code-database-background-information
- [R13] NLM, DailyMed Web Services: https://dailymed.nlm.nih.gov/dailymed/app-support-web-services.cfm

### Added references

- [R14] FDA, Marketing Category: https://www.fda.gov/industry/structured-product-labeling-resources/marketing-category
- [S2] Thomas Lumley, Estimates in subpopulations: https://r-survey.r-forge.r-project.org/survey/doc/domain.pdf
- [S3] survey package, Ratio estimation: https://r-survey.r-forge.r-project.org/pkgdown/docs/reference/svyratio.html

Official documentation was consulted on 2026-11-29. No individual study label or safety outcome was retrieved for this amendment. Source definitions do not establish that an uninspected local field or binding has passed validation.

## 13. Changes from v2

中文注释：所有科学变化逐项留痕，避免把总体收缩、抽样和推断方法更换写成单纯修复程序。

| v2 provision | v3 change | Reason |
|---|---|---|
| Broad coverage required for sealing | Explicit L_A finite-frame estimand; original failure retained | Low coverage cannot support the original breadth of interpretation |
| U1 exposure implementation | Exact RX/DISCN assignment and OTC reconciliation | Reported denominators are inconsistent |
| Tier A/B primary eligibility | Both selected roles must meet Tier A for L_A | Keep one auditable identity standard |
| Applicant matching | Retained; explicitly applied to both roles | Avoid changing label-source semantics to improve yield |
| Corpus-level version summary | Selected-record exact-version validation | Partial filename agreement cannot validate all selected versions |
| Census review | Fixed stratified product sampling | Meet the document and reviewer-time constraints |
| Selective repeat/present audit | Full two-pass review of the fixed sample | Make worst-case review obligations predictable |
| Two-way model covariance | Finite-frame sampling-design variance | Match uncertainty to the new estimand and sampling mechanism |
| S3 endpoint-eligible application weighting | Frozen-frame application normalization | Full-frame endpoint-eligible application counts are unobserved under sampling |
| S5 census counts | Estimated within-frame endpoints plus separate U1 outer envelope | Separate sampling uncertainty from ascertainment and structural exclusion |
| Medicaid weighted analysis | STRUCTURALLY_UNAVAILABLE | Retain the prespecified consequence of failed secondary coverage |
| “Orphan” project wording | Administrative identifier only | No orphan-designation population was defined |

## Re-plan if:

中文注释：封存前不满足这套固定方案就停止主审计，封存后不以稀疏、方向或显著性为理由另找规则。

### Before sealing

Stop the v3 primary audit, retain the structural feasibility findings, and require a separately documented scientific decision if:

- RX/DISCN/OTC accounting or product-key reconciliation cannot be completed.
- Validity would require silently changing presentation normalization or manufacturing RLD uniqueness.
- Exact selected versions cannot be established without current-to-historical extrapolation.
- L_A admission requires whole-text regex, tuple-only application inference, unsupported aliases, another publisher or an alternative version selected to increase yield.
- Either L_A group fails the retained ingredient/applicant support floor, or the resource formula yields k<30.
- The fixed sample or review procedure cannot satisfy the document and planned-hour ceilings.
- The outcome parser, domain estimator, sampling implementation or fixed reporting branches fail synthetic controls.
- Adequate sample size would require changing the benchmark, seed, allocation, age cutoff or identity rule after inspecting the resulting structural yield.
- The substantive aim requires inference to all U1, all generic drugs, FDA orphan-designated drugs, regulatory obligations or patient harm.
- Paid/restricted data or resources outside the retained constraints become necessary.
- Previously undisclosed safety information or outcome-related results were accessed; disclose this and revise the prospective-status claim before any further analysis.

A failed secondary-only gate remains an unavailable secondary analysis and does not automatically stop a valid primary audit.

### After sealing

Do not re-plan the current study because: reference-positive groups are small or empty; events are few; the difference is null, reversed or below five percentage points; the interval is wide or unavailable; ascertainment bounds include both directions. Apply the fixed reporting branch.

If review is incomplete at 80 hours, stop further manual work, retain unfinished records as U, report the audit as incomplete and omit the primary inferential interval. Do not substitute products or use only completed records to claim a completed audit.

A necessary substantive change to identity, versions, population, exposure, endpoint, review rules, sampling or inference requires a labeled amendment and preservation of the original result where calculable.

This v3 does not authorize a sequence of progressively weaker linkage definitions. If its strict frame is not viable, report that structural result and stop the primary outcome audit.
