# Data dictionary – planned variables per module

Variable names and labels were checked against the downloaded files (XPT variable labels and
CSV headers) on 2026-12-05. Variables are a **plan** for Phase 03. Final feature sets are
fixed there and recorded in each experiment config.

**Legend:** ✅ present in all listed cycles · ⚠️ differs across cycles (see notes) ·
🚫 **never a model input** (defines a label → leakage)

> Research prototype — not a clinical diagnosis tool.

---

## Module A – Early Detection (NHANES 2011-2018 train, 2021-2023 held-out test)

**Eligibility:** adults (age cut-off fixed in Phase 03) **without** diagnosed diabetes
(`DIQ010 != 1`, not taking insulin or diabetic pills).
**Label (Phase 03):** elevated-risk vs lower-risk screening category derived from laboratory
glycaemia (HbA1c and, where available, fasting glucose).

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

## External sanity check – Pima Indians (Module A)

`Pregnancies`, `Glucose` (🚫 label-defining, so excluded to match Module A), `BloodPressure`,
`SkinThickness`, `Insulin`, `BMI`, `DiabetesPedigreeFunction`, `Age`, `Outcome` (label).
Zeros in `Glucose`, `BloodPressure`, `SkinThickness`, `Insulin` and `BMI` mean missing. Only the
overlapping features (age, BMI, blood pressure) can be compared with NHANES.
