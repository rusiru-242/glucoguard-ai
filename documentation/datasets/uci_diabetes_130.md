# Dataset card – UCI Diabetes 130-US Hospitals for Years 1999-2008

| | |
|---|---|
| **Publisher** | UCI Machine Learning Repository (dataset id 296) |
| **Source** | Full zip linked from <https://archive.ics.uci.edu/dataset/296> (`diabetic_data.csv`, `IDS_mapping.csv`) |
| **Fallbacks** | `https://archive.ics.uci.edu/static/public/296/data.csv`, then `ucimlrepo.fetch_ucirepo(id=296)` |
| **Format** | CSV |
| **Local path** | `datasets/readmission/raw/uci_130/` |
| **Used by** | Module C – 30-day readmission |
| **Download** | `python scripts/download_uci_readmission.py` |
| **Validation** | 101,766 rows (the size stated by the source); columns include `encounter_id`, `patient_nbr`, `readmitted` |

## Terms of use

Licensed under Creative Commons Attribution 4.0 International (CC BY 4.0) by the UCI Machine
Learning Repository. Attribution is required.

## Population

Hospital encounters of patients with diabetes in 130 U.S. hospitals and integrated delivery
networks, 1999-2008. Encounters were included if they were inpatient stays of 1-14 days in which
diabetes was entered as a diagnosis and laboratory tests and medications were administered.

## Key variables

`encounter_id`, `patient_nbr`, demographics (`race`, `gender`, `age` band), admission and
discharge identifiers (decoded with `IDS_mapping.csv`), length of stay, utilisation counts,
diagnoses (ICD-9 `diag_1..3`), lab results (`max_glu_serum`, `A1Cresult`), medication
indicators and `readmitted` (`<30`, `>30`, `NO`). Module C target: `readmitted == "<30"`.

## Known limitations

- **Old data (1999-2008).** Care practices, coding (ICD-9) and medications have changed since.
- **Encounter-level.** There are multiple rows per patient. Splits must be **grouped by
  `patient_nbr`** to avoid leakage between train and test.
- **Missing values** are coded as `?` in the original `diabetic_data.csv`. The `data.csv`
  fallback codes them as `NaN`; the manifest records which source was used.
- **Discharge dispositions** include death and hospice. Those encounters cannot be readmitted
  and must be handled explicitly when defining the label (Phase 03).
- `weight`, `payer_code` and `medical_specialty` are largely missing.
- U.S.-only and de-identified. Hospital identifiers are not provided, so site effects cannot be
  modelled.

## Citation

Clore, J., Cios, K., DeShazo, J., & Strack, B. (2014). *Diabetes 130-US Hospitals for Years
1999-2008* [Dataset]. UCI Machine Learning Repository. <https://doi.org/10.24432/C5230J>

Strack, B., DeShazo, J. P., Gennings, C., Olmo, J. L., Ventura, S., Cios, K. J., & Clore, J. N.
(2014). Impact of HbA1c measurement on hospital readmission rates: analysis of 70,000 clinical
database patient records. *BioMed Research International*, 2014, 781670.
