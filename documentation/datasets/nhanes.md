# Dataset card – NHANES (National Health and Nutrition Examination Survey)

| | |
|---|---|
| **Publisher** | CDC / National Center for Health Statistics (NCHS) |
| **Source** | `https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/{START_YEAR}/DataFiles/{FILE}.xpt` (documentation: same path, `.htm`) |
| **Format** | SAS transport (XPT), one file per component per cycle, joined on `SEQN` |
| **Local path** | `datasets/early_detection/raw/nhanes/{cycle}/` and `datasets/complications/raw/nhanes_1999_2004/{cycle}/` |
| **Used by** | Module A (screening), Module B (complication indicators) |
| **Download** | `python scripts/download_nhanes.py` (part of `download_all.py`) |

## Terms of use

NHANES public-use files are freely available. Users must follow the NCHS data use
restrictions (<https://www.cdc.gov/nchs/data_access/restrictions.htm>): use the data only for
statistical analysis and reporting, make no attempt to identify any participant, and do not
link the data with other sources in order to identify individuals.

## Cycles

| Cycle | Suffix | Role in GlucoGuard AI |
|---|---|---|
| 2011-2012 | `_G` | Module A train/validation |
| 2013-2014 | `_H` | Module A train/validation |
| 2015-2016 | `_I` | Module A train/validation |
| 2017-2018 | `_J` | Module A train/validation |
| 2021-2023 | `_L` | **Independent held-out test** (never used for training, tuning or feature selection) |
| 1999-2000, 2001-2002, 2003-2004 | none, `_B`, `_C` | Module B peripheral-neuropathy set (optional) |

Components downloaded for 2011-2023: DEMO, DIQ, GHB, GLU, BMX, BPQ, SMQ, PAQ, ALQ, MCQ, TCHOL,
HDL, TRIGLY, BIOPRO, ALB_CR, KIQ_U, plus blood pressure — BPX for 2011-2016 and the
oscillometric BPXO for 2017-2018 and 2021-2023 (BPX_L does not exist).

The 1999-2004 set uses older file names, looked up on the NHANES data pages: DEMO, DIQ, BMX,
BPX, LEXPN (lower-extremity disease – peripheral neuropathy) and glycohemoglobin
(LAB10 / L10_B / L10_C). Module B reuses the 2011-2018 files from the Module A folder; they
are not downloaded twice.

## Population

Civilian, non-institutionalised U.S. population, selected with a complex, multistage
probability sample. Interview and examination (MEC) components; some laboratory measures
(e.g. fasting glucose) are collected only in a morning fasting subsample with its own weight.

## Key variables

See [data_dictionary.md](data_dictionary.md). Examples: `SEQN` (respondent ID), demographics,
body measures, blood pressure, lipids, kidney markers, self-reported diagnoses, HbA1c
(`LBXGH`) and fasting plasma glucose (`LBXGLU`).

## Known limitations

- **Cross-sectional.** NHANES measures each participant once. It can support screening-style
  classification of *current* status, but **cannot validate future risk**; results must not be
  described as diagnostic accuracy.
- **Survey design.** Unweighted analyses describe the sample, not the U.S. population. Weights
  (`WTINT2YR`, `WTMEC2YR`, fasting-subsample weights) and design variables (`SDMVPSU`,
  `SDMVSTRA`) are needed for population estimates.
- **2021-2023 cycle differs from earlier cycles.** It used an updated sample design and
  modified field procedures, so some variables, weights and question wordings are not
  directly comparable with 2011-2018. In addition, the **HbA1c instrument changed during the
  cycle (Tosoh G8 → Bio-Rad D-100)**. Because HbA1c contributes to the Module A label, label
  consistency across the change must be checked before the cycle is used as the held-out test
  set (Phase 03).
- **Blood pressure method change.** BPX (auscultatory) vs BPXO (oscillometric) readings are not
  interchangeable without harmonisation.
- **Questionnaire changes.** Physical activity, alcohol and some medical-condition questions
  changed wording or structure across cycles; harmonisation is planned for Phase 03.
- **Leakage risk.** Variables that define the Module A label (HbA1c, fasting glucose, diabetes
  diagnosis and treatment questions) must never be model inputs.
- **1999-2004 neuropathy set** is older than the other cycles, and monofilament testing was done
  only in adults aged 40 and over.

## Citation

Centers for Disease Control and Prevention (CDC), National Center for Health Statistics (NCHS).
*National Health and Nutrition Examination Survey Data.* Hyattsville, MD: U.S. Department of
Health and Human Services, Centers for Disease Control and Prevention. Cycles 1999-2004,
2011-2018 and 2021-2023. <https://wwwn.cdc.gov/nchs/nhanes/>
