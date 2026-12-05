# Dataset card – NHANES Public-use Linked Mortality Files (LMF)

| | |
|---|---|
| **Publisher** | CDC / NCHS, Data Linkage Program |
| **Source** | `https://ftp.cdc.gov/pub/health_statistics/NCHs/datalinkage/linked_mortality/NHANES_{Y1}_{Y2}_MORT_2019_PUBLIC.dat` |
| **Read-in program** | `R_ReadInProgramAllSurveys.R` (same folder) |
| **Data dictionary** | <https://www.cdc.gov/nchs/data/datalinkage/public-use-linked-mortality-files-data-dictionary.pdf> |
| **Format** | Fixed-width ASCII, one row per NHANES participant, joined to NHANES on `SEQN` |
| **Local path** | `datasets/complications/raw/linked_mortality/` |
| **Used by** | Module B – cardiovascular mortality (survival analysis) |
| **Download** | `python scripts/download_linked_mortality.py` |
| **Parser** | `shared.utilities.lmf.read_lmf` |

## Terms of use

Public-use files from NCHS, subject to the same NCHS data use restrictions as NHANES
(<https://www.cdc.gov/nchs/data_access/restrictions.htm>). Restricted-use versions with exact
dates and full cause-of-death detail are available only through the NCHS Research Data Center
and are **not** used here.

## Coverage

- Survey cycles 2011-2012, 2013-2014, 2015-2016 and 2017-2018 (required);
  1999-2000, 2001-2002 and 2003-2004 (optional, for the neuropathy set).
- Mortality follow-up **through 31 December 2019**.

## Variables used

`SEQN`, `ELIGSTAT`, `MORTSTAT`, `UCOD_LEADING`, `DIABETES`, `HYPERTEN`, `PERMTH_INT`,
`PERMTH_EXM`. Column positions are **not hard-coded**: they are parsed from the NHANES section
of the official R read-in program, which is downloaded with the data.

| Variable | Meaning (from the R read-in program) |
|---|---|
| `ELIGSTAT` | 1 eligible; 2 under 18, not released; 3 ineligible |
| `MORTSTAT` | 0 assumed alive; 1 assumed deceased; blank = ineligible or under 18 |
| `UCOD_LEADING` | Underlying cause of death recode; 1 = diseases of heart, 5 = cerebrovascular diseases, ... |
| `DIABETES`, `HYPERTEN` | Condition listed as a multiple cause of death (0/1) |
| `PERMTH_INT`, `PERMTH_EXM` | Person-months of follow-up from interview / from MEC exam |

## Known limitations

- **Follow-up only to 2019.** Later cycles have short follow-up (2017-2018 participants have
  at most about two years), so few events occur in those cycles.
- **Perturbed / synthetic values.** To protect confidentiality, the public-use files contain
  perturbed or synthetic values for some records in selected variables (e.g. follow-up time
  and cause of death for some decedents). Estimates can therefore differ slightly from
  restricted-use results.
- **Adults only.** Participants under 18 are not released in the public-use LMF
  (`ELIGSTAT == 2`).
- **Mortality only.** Non-fatal cardiovascular events are not captured. The outcome is
  cardiovascular *death*, not cardiovascular disease incidence.
- **Cause-of-death coding.** Only a leading-cause recode is public; detailed ICD-10 codes are
  restricted.

## Citation

National Center for Health Statistics. Office of Analysis and Epidemiology. *Public-use Linked
Mortality File, 2019.* Hyattsville, Maryland.
<https://www.cdc.gov/nchs/data-linkage/mortality-public.htm>
