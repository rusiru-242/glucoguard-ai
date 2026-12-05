# Data dictionary – planned variables per module

Variable names and labels were checked against the downloaded files (XPT variable labels and
CSV headers) on 2026-12-05. The per-module tables below list the **source** variables. The
harmonised and derived variables built in Phase 03, and the final label definitions, are in
[Harmonised and derived variables (Phase 03)](#harmonised-and-derived-variables-phase-03).
The final feature lists live in `configs/module_{a,b,c}.yaml` and in each module's `SPLITS.json`.

**Legend:** ✅ present in all listed cycles · ⚠️ differs across cycles (see notes) ·
🚫 **never a model input** (defines a label → leakage)

> Research prototype — not a clinical diagnosis tool.

---

## Module A – Early Detection (NHANES 2011-2018 train, 2021-2023 held-out test)

**Eligibility:** adults aged 20+, not pregnant, `DIQ010` answered and not "yes", not taking
insulin or diabetic pills, HbA1c measured.
**Primary labels:** HbA1c only (`elevated_risk` HbA1c >= 5.7 %, `undiagnosed_diabetes`
HbA1c >= 6.5 %), the same definition for every participant. The HbA1c-or-FPG versions are
sensitivity labels for the fasting subsample only (see the label table below).

### Identifiers and survey design

| Variable | File | Label | Notes |
|---|---|---|---|
| `SEQN` | all | Respondent sequence number | Join key ✅ |
| `WTINT2YR`, `WTMEC2YR` | DEMO | Interview / MEC exam weights | ✅ For population estimates, not features |
| `WTSAF2YR` | GLU, TRIGLY | Fasting subsample weight | ✅ |
| `SDMVPSU`, `SDMVSTRA` | DEMO | Masked variance pseudo-PSU / stratum | ✅ Design variables, not features |

### Label-defining variables – 🚫 excluded from inputs

| Variable | File | Label |
|---|---|---|
| `LBXGH` | GHB | Glycohemoglobin (%) — **instrument changed mid-cycle in 2021-2023** |
| `LBXGLU` | GLU | Fasting glucose (mg/dL) |
| `LBXSGL` | BIOPRO | Glucose, refrigerated serum (mg/dL) — a glucose measure, so excluded too |
| `DIQ010` | DIQ | Doctor told you have diabetes (eligibility only) |
| `DIQ160` | DIQ | Ever told you have prediabetes |
| `DIQ050`, `DIQ070` | DIQ | Taking insulin now / diabetic pills (eligibility only) |

### Candidate features

| Variable | File | Label | Notes |
|---|---|---|---|
| `RIDAGEYR` | DEMO | Age in years | ✅ |
| `RIAGENDR` | DEMO | Gender | ✅ |
| `RIDRETH3` | DEMO | Race/Hispanic origin w/ NH Asian | ✅ |
| `DMDEDUC2` | DEMO | Education level – adults 20+ | ✅ |
| `INDFMPIR` | DEMO | Ratio of family income to poverty | ✅ |
| `RIDEXPRG` | DEMO | Pregnancy status | ✅ Used for exclusion, not as a feature |
| `BMXBMI`, `BMXWAIST`, `BMXWT`, `BMXHT` | BMX | BMI, waist circumference, weight, height | ✅ |
| `BPXSY1-3`, `BPXDI1-3` | BPX (2011-2016) | Systolic / diastolic BP, auscultatory | ⚠️ Replaced by BPXO in 2017+ |
| `BPXOSY1-3`, `BPXODI1-3` | BPXO (2017-2018, 2021-2023) | Systolic / diastolic BP, oscillometric | ⚠️ Method differs from BPX; harmonise |
| `BPQ020` | BPQ | Ever told you had high blood pressure | ✅ |
| `BPQ050A` → `BPQ150` | BPQ | Taking BP medication | ⚠️ `BPQ050A` 2011-2018; `BPQ150` in 2021-2023 |
| `BPQ080` | BPQ | Doctor told you – high cholesterol | ✅ |
| `BPQ100D` → `BPQ101D` | BPQ | Taking cholesterol medication | ⚠️ `BPQ100D` 2011-2018; `BPQ101D` in 2021-2023 |
| `SMQ020`, `SMQ040` | SMQ | Smoked 100+ cigarettes / now smokes | ✅ |
| `PAQ605/620/635/650/665` | PAQ | Work, transport and recreational activity (yes/no) | ⚠️ 2011-2018 only |
| `PAD790Q/U`, `PAD800`, `PAD810Q/U`, `PAD820` | PAQ | Moderate / vigorous leisure-time PA frequency and minutes | ⚠️ 2021-2023 only (redesigned) |
| `PAD680` | PAQ | Minutes sedentary activity | ✅ |
| `ALQ130` | ALQ | Avg drinks/day, past 12 months | ✅ |
| `ALQ101` → `ALQ111`, `ALQ121` | ALQ | Ever drank / frequency | ⚠️ `ALQ101` 2011-2016; `ALQ111/121` 2017+ |
| `MCQ300C` | MCQ | Close relative had diabetes? | ⚠️ **Not in 2021-2023.** It cannot be a feature if 2021-2023 is the test set |
| `LBXTC` | TCHOL | Total cholesterol | ✅ |
| `LBDHDD` | HDL | Direct HDL cholesterol | ✅ |
| `LBXTR` → `LBXTLG` | TRIGLY | Triglyceride (mg/dL) | ⚠️ Renamed in 2021-2023; fasting subsample only |
| `LBDLDL` | TRIGLY | LDL cholesterol, Friedewald | ✅ Fasting subsample only |
| `LBXSCR`, `LBXSUA` | BIOPRO | Serum creatinine, uric acid | ✅ |

---

## Module B – Complication Intelligence (NHANES 2011-2018 + LMF; 1999-2004 for neuropathy)

**Eligibility:** diagnosed diabetes (`DIQ010 == 1`). Features: the Module A candidate list
(HbA1c **may** be a feature here, because it does not define the complication labels), plus
diabetes-specific variables. The label variables below are never inputs to their own model.

### Diabetes-specific features

| Variable | File | Label | Notes |
|---|---|---|---|
| `LBXGH` | GHB | Glycohemoglobin (%) | ✅ Feature in Module B |
| `DIQ050`, `DIQ070` | DIQ | Insulin / diabetic pills | ✅ |
| `DID040` | DIQ | Age when first told you had diabetes | Gives diabetes duration with `RIDAGEYR` |

### Complication labels (definitions finalised in Phase 03)

| Complication | Variable(s) | File | Label | Notes |
|---|---|---|---|---|
| Kidney | `URDACT` (`URXUMA`, `URXUCR`) | ALB_CR | Albumin-creatinine ratio (mg/g) | Albuminuria; exclude from kidney-model inputs |
| Kidney | `LBXSCR` | BIOPRO | Serum creatinine | eGFR (CKD-EPI) computed in Phase 03; exclude from kidney-model inputs |
| Kidney | `KIQ022` | KIQ_U | Ever told you had weak/failing kidneys | Self-report |
| Cardiovascular (cross-sectional) | `MCQ160B/C/D/E/F` | MCQ | CHF, CHD, angina, heart attack, stroke | Self-report ✅ |
| Cardiovascular (survival) | `MORTSTAT`, `UCOD_LEADING`, `PERMTH_EXM` | LMF | Death, leading cause (1 = heart, 5 = cerebrovascular), follow-up months from exam | Follow-up to 2019; `ELIGSTAT == 1` only |
| Eye | `DIQ080` | DIQ | Diabetes affected eyes / had retinopathy | Self-report; ⚠️ **not in 2021-2023** (Module B uses 2011-2018) |
| Neurological | `LEALPN`, `LEARPN` | LEXPN (1999-2004) | Left / right foot – number of insensate areas (monofilament) | Optional set; per-site results `LEXLMH*`/`LEXRMH*`; amputation `LEALAMP`/`LEARAMP` |

Neuropathy set covariates (1999-2004): `DEMO`, `DIQ` (`DIQ010`, `DIQ050`, `DIQ070`, `DIQ080`),
`BMX`, `BPX` and `LBXGH` (from LAB10 / L10_B / L10_C).

---

## Module C – Hospital Outcome (UCI Diabetes 130-US)

**Unit:** hospital encounter; split **by `patient_nbr`**.
**Label:** `readmitted == "<30"` → 1, otherwise (`">30"`, `"NO"`) → 0.
**Exclusions (Phase 03):** encounters with discharge to death or hospice — `IDS_mapping.csv`
lists `discharge_disposition_id` 11 (Expired), 13/14 (Hospice), 19/20/21 (Expired, hospice) —
because these patients cannot be readmitted.

| Variable | Description | Notes |
|---|---|---|
| `encounter_id`, `patient_nbr` | Encounter / patient IDs | 🚫 Not features; `patient_nbr` used for grouping |
| `race`, `gender`, `age` | Demographics (`age` is a 10-year band) | `?` = missing |
| `weight`, `payer_code`, `medical_specialty` | | Mostly missing; candidate drops |
| `admission_type_id`, `discharge_disposition_id`, `admission_source_id` | Coded IDs | Decode with `IDS_mapping.csv` |
| `time_in_hospital` | Length of stay (days) | |
| `num_lab_procedures`, `num_procedures`, `num_medications`, `number_diagnoses` | Utilisation in encounter | |
| `number_outpatient`, `number_emergency`, `number_inpatient` | Visits in the preceding year | |
| `diag_1`, `diag_2`, `diag_3` | ICD-9 diagnoses | Group into categories in Phase 03 |
| `max_glu_serum`, `A1Cresult` | Lab result categories | |
| 23 medication columns (`metformin` … `metformin-pioglitazone`) | Dose change: `No/Steady/Up/Down` | |
| `change`, `diabetesMed` | Any medication change / any diabetes medication | |
| `readmitted` | `<30`, `>30`, `NO` | 🚫 Label source |

---

## Harmonised and derived variables (Phase 03)

Built by `shared/data_processing/nhanes.py` from `configs/nhanes_harmonisation.yaml`, and by
`modules/hospital_outcome/preprocessing/build.py` from `configs/module_c.yaml`. The stored
tables contain **no** imputation, scaling or encoding; that happens in the training-split-fitted
pipelines (`shared/data_processing/pipelines.py`).

### NHANES cleaning applied to every cycle

| Step | Rule |
|---|---|
| Near-zero floats | Values below 1e-30 (XPT reader artefact for exact 0) → 0 |
| Refused / don't know | Per-variable codes → missing: 7/9 (yes/no items), 77/99 (`ALQ121`), 777/999 (`DID040`, `ALQ120Q`, `ALQ130`), 7777/9999 (`PAD680`, `PAD790Q`, `PAD810Q`), -1 (`LEALPN`, `LEARPN`) |
| `DID040` = 666 | "Less than 1 year old" → 0 |
| Age at diagnosis 1999-2004 | Built from unit + quantity (`DIQ040G/Q` 1999-2000, `DID040G/Q` 2001-2004) into `DID040` |
| `LBXTR` → `LBXTLG` | Triglyceride name harmonised to the 2021-2023 name |
| Categorical codes | `RIAGENDR`, `RIDRETH1`, `RIDRETH3`, `DMDEDUC2` stored as readable strings |

### Harmonised NHANES variables

| Variable | Definition | Sources / notes |
|---|---|---|
| `sbp_mean`, `dbp_mean` | Mean of available systolic / diastolic readings (0 = missing) | `BPXSY1-4`/`BPXDI1-4` (auscultatory) or `BPXOSY1-3`/`BPXODI1-3` (oscillometric) ⚠️ |
| `bp_method` | `auscultatory` or `oscillometric` | Audit only, for sensitivity analyses; the methods are not interchangeable |
| `told_high_bp`, `told_high_chol` | 1/0 | `BPQ020`, `BPQ080` |
| `on_bp_meds` | Currently taking prescribed BP medication (1/0); never told → 0 | `BPQ040A`+`BPQ050A` (2011-2018), `BPQ150` (2021-2023) |
| `on_chol_meds` | Currently taking cholesterol medication (1/0); never told → 0 | `BPQ090D`+`BPQ100D` (2011-2018), `BPQ101D` (2021-2023) ⚠️ universe changed; **not a Module A feature** |
| `ltpa_weekly` | Any moderate or vigorous leisure-time activity in a typical week (1/0) | `PAQ650`/`PAQ665` (2011-2018); `PAD790Q/U`, `PAD810Q/U` weekly-equivalent >= 1 (2021-2023) ⚠️ jumps at the redesign; **not a Module A feature** |
| `alcohol_past_year` | Any alcohol in the past 12 months (1/0) | `ALQ120Q`, `ALQ101`, `ALQ110` (2011-2016); `ALQ121`, `ALQ111` (2017+) |
| `drinks_per_day` | `ALQ130` for past-year drinkers, 0 for non-drinkers | |
| `smoking_status` | `never` / `former` / `current` | `SMQ020`, `SMQ040` |

### Derived NHANES variables

| Variable | Definition | Use |
|---|---|---|
| `bmi_category` | `BMXBMI` bins [0, 18.5), [18.5, 25), [25, 30), [30, ∞) → underweight / normal / overweight / obese | Feature |
| `age_group` | `RIDAGEYR` bins 20-39 / 40-59 / 60+ | Feature |
| `waist_height_ratio` | `BMXWAIST / BMXHT` | Feature |
| `non_hdl` | `LBXTC - LBDHDD` | Feature |
| `hypertension` | 1 if mean SBP >= 130 or DBP >= 80, told high BP, or on BP medication; 0 if measured normal and never told; else missing | Feature |
| `egfr_ckd_epi_2021` | Race-free CKD-EPI 2021 creatinine equation from `LBXSCR`, age, sex | 🚫 Module B kidney label only, never a feature |
| `diabetes_duration` | `RIDAGEYR - DID040` (floored at 0), diagnosed participants only | Module B feature |
| `diabetes_treatment` | `none` / `pills_only` / `insulin_only` / `insulin_and_pills` from `DIQ050`, `DIQ070`; diagnosed only | Module B feature |
| `cvd_history` | Module B `cvd_any` rule applied at the exam | Feature in the CV-survival dataset only |

### Final label definitions

A label is 1 if any criterion is met, 0 if none is met and every required measure is present,
otherwise missing. A `<label>_criterion` column records which criteria fired (audit only, 🚫 never
an input).

| Module | Label | Definition | Notes |
|---|---|---|---|
| A | `elevated_risk` (primary) | HbA1c (`LBXGH`) >= 5.7 % | Every participant; stratifies the train/val split |
| A | `undiagnosed_diabetes` | HbA1c >= 6.5 % | Every participant |
| A | `elevated_risk_fpg` | HbA1c >= 5.7 % or FPG (`LBXGLU`) >= 100 mg/dL | Fasting subsample only (missing elsewhere); sensitivity analysis only |
| A | `undiagnosed_diabetes_fpg` | HbA1c >= 6.5 % or FPG >= 126 mg/dL | Fasting subsample only; sensitivity analysis only |
| B | `kidney_disease` | ACR (`URDACT`) >= 30 mg/g or `egfr_ckd_epi_2021` < 60 | Negative only when both are measured |
| B | `cvd_any` | Any of `MCQ160B-F` = yes | Negative only when all five are answered |
| B | `cv_death` + `followup_months` | LMF `MORTSTAT` = 1 and `UCOD_LEADING` in {1, 5}; time = `PERMTH_EXM` | `ELIGSTAT` = 1; other deaths censored; **exploratory only** |
| B | `retinopathy` | `DIQ080` = yes | Self-report |
| B | `peripheral_neuropathy` | `LEALPN` or `LEARPN` >= 1 insensate site | 1999-2004; negative only when both feet are tested |
| C | `readmit_30d` | `readmitted` == `<30` | Death / hospice discharges excluded |

### Module C engineered variables

| Variable | Definition |
|---|---|
| `age_ordinal` | Decade index of the `age` band (`[70-80)` → 7) |
| `admission_type`, `discharge_disposition`, `admission_source` | ID columns decoded with `IDS_mapping.csv` |
| `diag_1_group`, `diag_2_group`, `diag_3_group` | ICD-9 clinical groups (diabetes 250.x, circulatory, respiratory, digestive, injury, musculoskeletal, genitourinary, neoplasms, other) |
| `total_prior_visits` | `number_outpatient + number_emergency + number_inpatient` |
| `n_meds_used`, `n_meds_changed`, `n_meds_up`, `n_meds_down` | Counts across the 23 medication columns (not `No` / `Up` or `Down` / `Up` / `Down`) |
| `payer_code`, `medical_specialty`, `race` | Missing (`?`) kept as the category `Missing` |

---

## External sanity check – Pima Indians (Module A)

`Pregnancies`, `Glucose` (🚫 label-defining, so excluded to match Module A), `BloodPressure`,
`SkinThickness`, `Insulin`, `BMI`, `DiabetesPedigreeFunction`, `Age`, `Outcome` (label).
Zeros in `Glucose`, `BloodPressure`, `SkinThickness`, `Insulin` and `BMI` mean missing. Only the
overlapping features (age, BMI, blood pressure) can be compared with NHANES.
